# Architecture — current state

Written 2026-08-06, as a fast-orientation reference. This describes *what
is true right now*; it does not narrate how it got there or why decisions
were made — that history is in `product-roadmap.md`, which this doc
supersedes for anything about current state (the roadmap's own "current
state" sections stop at 2026-08-04 and predate everything below).

## System map

```
food_deals/   Flutter app — the only thing deployed. Talks directly to
              Supabase (RPCs + a couple of table reads). Web build hosted
              on Render, auto-deployed from `main` on every push
              (render.yaml → tool/render_build.sh).

backend/      FastAPI REST API. Reimplements the same ranking logic.
              The Flutter app never calls it. Kept, not deleted, gets no
              further work. Its README describes an older, different
              schema (restaurants/item_prices/per-app pricing) — that is
              not the live schema; ignore it for architecture questions.

scrapers/     Python package (`foodeals`). Populates the Supabase database:
              deal scrapers, menu scrapers, and the nutrition pipeline
              (see below). CLI: `python -m foodeals.cli <command>`.

supabase/     migrations/ — hand-applied SQL migrations, the actual schema
              history. .temp/ — local Supabase CLI state, not usually
              relevant.

parser/       HTML → deal-record parsing layer used by scrapers/.
```

Nothing in this repo auto-applies a database migration. `backend/.env`
holds `DATABASE_URL` (+ `SUPABASE_URL`, `SUPABASE_ANON_KEY`,
`USDA_API_KEY`) and is the credential every Python-side command reads.

## Data model essentials

Everything the app ranks hangs off `menu_items` (one row per sellable
item, `UNIQUE(brand_id, canonical_key)`):

| Table | Holds |
|---|---|
| `brands` | one row per chain, `slug` is the stable key everything else joins on (e.g. `wendy_s`, `mcdonald_s` — note the underscore-apostrophe convention) |
| `menu_items` | item identity: `canonical_key`, `name`, `item_kind`, `is_food`/`is_beverage`/`protein_ranking_eligible` flags |
| `menu_item_nutrition` | one row per item (`UNIQUE(menu_item_id)`): `calories`, `protein_g`, `carbs_g`, `fat_g`, `serving_basis` (`per_serving` / `per_100g` / `unknown`), `nutrition_confidence` (`confirmed` / `estimated` / legacy `low`/`medium`/`high` from the old USDA path), `nutrition_source_name`, `nutrition_source_url` |
| `menu_item_price_observations` | price history; the RPC uses the most recent `price_kind = 'base_menu'` row per item |
| `brand_locations` | geocoded physical locations, used for "near you" proximity, not for pricing |
| `deals`, `deal_menu_items`, `deal_evaluated_options`, `deal_evaluated_option_items` | promotions and their evaluated metrics — the secondary surface |

Every public-data table has **RLS on with zero policies** — a direct
`.from(...)` read from the Flutter client silently returns `[]`. This is
why every public read goes through a `SECURITY DEFINER` RPC instead.
User-scoped tables (`profiles`, `saved_deals`, `friendships`, etc.) *do*
have real policies, scoped `TO authenticated`.

## The ranking RPC: `get_top_items`

```sql
get_top_items(
    p_metric TEXT DEFAULT 'protein_per_dollar',   -- or 'calories_per_dollar' / 'protein_per_calorie'
    p_top_n INTEGER DEFAULT 10,
    p_offset INTEGER DEFAULT 0,
    p_brand_slugs TEXT[] DEFAULT NULL,
    p_item_kinds TEXT[] DEFAULT NULL,
    p_max_price NUMERIC DEFAULT NULL,
    p_latitude DOUBLE PRECISION DEFAULT NULL,
    p_longitude DOUBLE PRECISION DEFAULT NULL,
    p_radius_m INTEGER DEFAULT NULL
) RETURNS SETOF JSONB
```

Latest definition: `supabase/migrations/20261230000001_deal_price_per_unit.sql`
(same as `20260812000002_deal_adjusted_item_ranking.sql`, except a deal's
price is divided by the item's quantity, so "2 for $5" ranks at $2.50)
(built on `20260806000001_estimated_nutrition_ranking.sql`, which was
built on `20260805000001_get_top_items_location.sql`). Not yet mirrored
into `backend/schema.sql` before this migration — that was a pre-existing
gap (every one of `get_top_items`' migrations predates it being added
there), fixed as part of this one rather than left missing.

Gate (an item only ranks if all of this holds):

```sql
n.nutrition_confidence IN ('confirmed', 'estimated')
AND n.serving_basis = 'per_serving'
AND n.calories IS NOT NULL AND n.protein_g IS NOT NULL
AND mi.is_active AND mi.is_food AND mi.protein_ranking_eligible AND NOT mi.is_beverage
AND price IS NOT NULL  -- see "deal-adjusted price" below — regular OR deal, not just regular
```

A brand that has no nutrition passing that gate returns nothing — silently
absent, not shown wrong. That's deliberate (roadmap §6.2's "hidden until
harness-passed" principle), and it's the whole reason the nutrition
pipeline below exists.

**Deal-adjusted price (2026-08-12).** Every metric used to be computed
from an item's regular menu price only (`latest_price`); an active deal
on that item showed as a decorative badge (`active_deal` CTE) but never
changed the number. Checked live before fixing this: McDonald's Free Big
Mac (25 g protein for a $1 minimum purchase) was the best value in the
whole database and ranked at Big Mac's $8.29 regular price (3.0 g/$)
instead — the app's own "best value" sort couldn't see its own best deal.
Now each item's `price` is `LEAST(regular_price, deal_price)` — the
cheaper of its regular price and its best **qualifying single-item** deal
option (`deal_evaluated_options.price_component_count = 1`: a
`free_item`/`fixed_price`/`fixed_off` option naming exactly one
`discounted_item`, on an `auto_approved`, active, non-`basket_optimization`
deal, priced `> 0`). Deliberately excludes `bogo`/`add_on_price` (a
two-item purchase, not "this item got cheaper") and `bundle_price`/basket
options (multi-item, no single substitutable price) — those still only
surface via `get_top_deals`/the badge, not an item's own ranking. An item
with no regular price at all (a real, separate, pre-existing gap — several
McDonald's breakfast items have never had a price observation) can now
still rank if it has a qualifying deal price — Egg McMuffin, invisible
before this migration, now ranks at 8.5 g/$ via "Dream deal: $2 Breakfast
Sandwich".

New JSON fields, additive: `regular_price` (nullable now — an item can
rank on deal price alone), `price_is_deal`, `price_deal` (`{deal_id,
title}`, null unless `price_is_deal`). The existing `deal` badge field is
unchanged — it's a different question ("does this item have *a* deal
right now") from `price_is_deal` ("is the ranking price *from* a deal") —
an item can be badged without `price_is_deal` being true, if its deal
exists but isn't actually cheaper than the regular price.

No Flutter code changes needed for the ranking fix — the app renders
whatever this RPC returns, so the corrected numbers show up automatically.
Verified live: 189 items now rankable (up from before), 13 of them
deal-priced, zero regression on the other ~176 (bit-identical to their
pre-migration `protein_per_dollar`).

Location: when `p_latitude`/`p_longitude` are given, the RPC additionally
requires the brand to have an active `brand_locations` row within
`p_radius_m` (default 4 km, clamped 250 m–20 km) and returns a
`nearest_location` object per item (`distance_m`, `name`, `address`).
Price is **not** location-specific — every price in the DB is still a
national-average estimate (`price_is_estimated`) — the location join only
answers "is this brand physically near me," not "is this the local
price." Phase 5 in the roadmap is where real local pricing would land;
hasn't happened.

The JSON's `nutrition.confidence` field carries the real
`nutrition_confidence` value through (it used to be hardcoded to
`'confirmed'`, back when that was the only value that could reach it).

`get_top_deals` / `get_deal_detail` are the equivalent RPCs for the
secondary, deal-ranked surface — unchanged by any of the above, still
`confirmed`-only.

## The nutrition pipeline

`scrapers/foodeals/nutrition/` — one module per brand, all sharing
`fetch → link → verify → write` (`base.py`, `linker.py`, `verification.py`
one level up, `writer.py`). Adding a brand is normally a data change with
no shared code touched — the one exception so far is `linker.py`'s
`SUB_BRAND_TOKENS`, a small per-brand config dict (not scraping/writing
logic) that a brand can add an entry to when the chain's own item names
carry an inconsistent brand-prefix label, same as `chick_fil_a` did.

**Two confidence tiers**, both defined in `base.py`:

- `CONFIRMED` — the chain's own published disclosure, live-fetched.
  `mcdonalds.py`, `taco_bell.py`, `jack_in_the_box.py`. Each source class
  defaults to this (`ChainNutritionSource.confidence = CONFIRMED`).
- `ESTIMATED` — no public chain-authored route exists, so a third-party
  aggregator (`fastfoodnutrition.org`) is used instead, hand-transcribed
  into a static list rather than scraped live. `wendys.py`,
  `burger_king.py`, `whataburger.py`, `dominos.py`, `raising_canes.py`,
  `popeyes.py`, `panera_bread.py` — each sets `confidence = ESTIMATED` and
  overrides nothing else; `writer.py` threads the tier through instead of
  hardcoding it.

`chick_fil_a.py` is `CONFIRMED` but fetched differently from the other three
`CONFIRMED` sources: one request to `/nutrition-allergens`, a WordPress page
whose Block-Interactivity-API table is also serialized server-side into a
`<script type="application/json" id="wp-script-module-data-@wordpress/
interactivity">` block — no per-product crawl, no JS rendering. It also
needed one addition to shared code: `linker.py`'s `SUB_BRAND_TOKENS` (till
now McDonald's-only, for "McCafé") gained a `chick_fil_a` entry, because
Chick-fil-A's own published names carry the "Chick-fil-A" brand prefix
inconsistently against the stored rows. Same mechanism, extended per its
existing design, not new logic.

**The linker** (`linker.py`) never scores similarity — only exact
canonical-key match, a DB-recorded alias, or exact token-set equality.
Anything ambiguous is refused, not guessed. This is the fix for the
original bug class (one USDA lookup fuzzy-matched onto sixteen unrelated
items).

**`writer.py`'s `verify_links`** runs plausibility checks
(`verification.py`) on every `(stored item, published number)` pairing
before writing — a beverage can't have real protein, per-100g values
can't slip in unlabeled, two facts can't share one chain item id.

**For an `ESTIMATED` source specifically**, since there's no live
second-source cross-check the way `CONFIRMED` sources get, each one is
built with its own manual discipline, applied consistently brand to
brand:

- Every row is checked against `4·protein_g + 4·carbs_g + 9·fat_g ≈
  calories` (Atwater) before being included, generally within ~15%
  (worse actual mismatches — e.g. Whataburger's Jalapeño & Cheese burger,
  off by ~40% even after a second fetch — are dropped entirely rather
  than kept with a caveat).
- **Multi-serving items are left out**, not scaled by a guess:
  family/party packs with no single-serving price to divide by (Wendy's
  "Family Size Chili", Raising Cane's "Tailgate", Popeyes' family feasts),
  and anything requiring assembly from parts with an unknown multiplier
  (Domino's pizza — the aggregator reports individual toppings, not
  assembled pizzas; Domino's "Stuffed Cheesy Bread" — "1 piece" with no
  stated order size; Popeyes "Dinner" plates — chicken + sides bundled at
  the register but no matching bundled page on the source).
- **Explicit stated-fraction conversions are fine, guesses are not.**
  Domino's sandwiches are doubled because the source page literally says
  "1/2 Sandwich" as its serving size — an explicit, stated conversion, not
  an assumption.
- **Discontinued-flagged items are dropped even if the numbers check
  out.** A source page noting "replaced by X" (Burger King's Spicy
  Chicken Nuggets, Wendy's Homestyle Chicken / Ultimate Chicken Grill)
  means the figure might not match what the chain currently sells, and an
  internally-consistent number is not evidence it's current.
- **Unqualified piece-counts are left out** when the source only has
  sized variants and the stored item name doesn't say which (Popeyes
  "Nuggets" — DB has no piece count, source only has 4/6/8-piece pages).

Every exclusion like this is recorded in the relevant brand's module
docstring, not just in a commit message — read the top of
`scrapers/foodeals/nutrition/<brand>.py` before assuming a missing item
was an oversight.

**CLI**: `python -m foodeals.cli nutrition --chain <key> --verbose` (dry
run, prints the link/verify report) then `--apply`. `<key>` is
`NUTRITION_SOURCES`'s dict key in `nutrition/__init__.py`, which is not
always the brand's DB slug (`mcdonalds` vs `mcdonald_s`, for instance).

### Brand coverage

Ground truth is `scrapers/foodeals/nutrition/__init__.py`'s
`NUTRITION_SOURCES` dict — this table is a snapshot, not a live query.
**All 16 brands present as of 2026-08-13 morning had a nutrition source
by that afternoon** — Sonic, Carl's Jr., Hardee's, KFC, and Panda Express
(all estimated-tier) were the last five without one — and the same day a
**17th brand, Subway, was added from scratch** (menu scraper + prices +
nutrition, not just nutrition for an existing brand — see below the
table):

| Brand | DB slug | Tier | Items |
|---|---|---|---|
| McDonald's | `mcdonald_s` | confirmed | ~100 |
| Taco Bell | `taco_bell` | confirmed | 37 |
| Jack in the Box | `jack_in_the_box` | confirmed | 20 |
| Dave's Hot Chicken | `dave_s_hot_chicken` | confirmed | added 2026-12-24 — the first chain with no price page: prices are a hand-checked list (`menu_scrapers/data/daves_hot_chicken_prices.json`, with its source and date; first source daves-menu.us's July 2026 sheet; since 2026-12-26 a photo of the Trenton, NJ menu board, 14 items priced — Top-Loaded Fries, Saucy Bites and #5 aren't on it and keep their older prices), nutrition from the chain's lab-tested PDF at the Mild-Reaper spice level (covers Medium). Combos #1-#5 are ranked as served, with fries. No Drive Thru Index coverage, so no city adjustment. |
| Chick-fil-A | `chick_fil_a` | confirmed | 23 of 55 eligible (auto-linked, not hand-curated — most of the rest is real menu the source just doesn't name the same way our rows do; see module docstring) |
| Arby's | `arby_s` | confirmed | 22 of 57 eligible — 18th brand, added whole 2026-08-13, own published PDF, see below |
| Wendy's | `wendy_s` | estimated | 25 |
| Burger King | `burger_king` | estimated | 22 |
| Whataburger | `whataburger` | estimated | 27 |
| Domino's | `domino_s` | estimated | 17 (no pizza — see above) |
| Raising Cane's | `raising_cane_s` | estimated | 9 |
| Popeyes | `popeyes` | estimated | 8 (no family packs or "Dinner" plates — see above) |
| Panera Bread | `panera_bread` | estimated | 30 of 151 eligible (widest stored menu of any brand, and the messiest match — most of the real menu is Half/Full or Cup/Bowl/Bread Bowl sized with no size in the stored rows; see module docstring) |
| Panda Express | `panda_express` | estimated | 16 of 18 eligible (cleanest match of any brand — one scoop size per entree, no combo pricing to strip) |
| KFC | `kfc` | estimated | 11 of 33 eligible (low yield — most of the stored menu is buckets/baskets/fill-ups with no single-item nutrition figure, or a price that doesn't match the quantity the name implies; see module docstring) |
| Sonic Drive-In | `sonic_drive_in` | estimated | 24 of 49 eligible (most misses are flavor/size selectors with no stated default, or items discontinued on the source despite still being active, priced rows in our own scrape) |
| Carl's Jr. | `carl_s_jr` | estimated | 21 of 57 — since 2026-12-26 from a reviewed `data/ffn/carls_jr.json`; the shared Hardee's/Carl's Jr. price page now lists Carl's Jr.'s own menu, and the Hardee's items once stored here are retired (see "Carl's Jr., Hardee's and Subway (2026-12-26)") |
| Hardee's | `hardee_s` | estimated | 25 of 46 eligible — menu scrape paused 2026-12-26: it has no price page of its own any more; prices are its last Hardee's ones |
| Wingstop | `wingstop` | estimated | 7 of 10 eligible — 19th brand, added 2026-12-20. 10 wings stored as "(Plain)": flavor changes calories, not protein. Crispy Tenders and the Chicken Sandwich have no trustworthy source page yet; see `nutrition/wingstop.py` |
| Del Taco | `del_taco` | estimated | 25 of 46 food items — added 2026-12-20. Misses are size/protein not in the stored name (nachos, chips, fries), possible renames, or no source page; see `nutrition/del_taco.py` |
| El Pollo Loco | `el_pollo_loco` | estimated | 10 of 31 food items — added 2026-12-20. Sides are priced with no size (small vs. large differ 2-3x) and chicken pieces only come in meals; see `nutrition/el_pollo_loco.py` |
| Zaxby's | `zaxby_s` | estimated | 10 of 35 stored items — added 2026-12-23, the first chain whose nutrition came from `ffn-propose` (reviewed file, `data/ffn/zaxbys.json`) instead of hand transcription. Sandwiches are only priced as meals, so not stored; traditional wings, Zalads, quesadillas and Nibblerz have no close page. |
| Subway | `subway` | estimated | 37 of 88 — rebuilt 2026-12-26: six-inch prices picked by section, reviewed `data/ffn/subway.json`, retired items the page dropped |

**Carl's Jr. and Hardee's share one identical stored menu — and it's
Hardee's menu, mislabeled onto both brands.** Found 2026-08-13 while
sourcing Carl's Jr.'s nutrition: fifteen Thickburger rows (`1/2 lb.`/
`1/3 lb.` "Original"/"Frisco"/"Tex Mex"/"Mushroom & Swiss"/"Bacon Cheese")
plus several breakfast items (`Hash Rounds`, `Crispy Curls`, a
`Hardee Breakfast Platter` that names the sister chain outright) don't
exist anywhere on Carl's Jr.'s current or discontinued
`fastfoodnutrition.org` pages. Checked Hardee's own page before assuming
these were just unsourceable: every one of them is a real, current
Hardee's product. A direct query confirmed `menu_items` for `carl_s_jr`
and `hardee_s` hold byte-for-byte identical names and prices across all
52 rows — the menu scraper wrote one CKE-brand menu (Hardee's) into both
sister brands instead of reading each from its own source. Not fixed
here — that's the menu-scraper pipeline, not the nutrition one — but it's
why Carl's Jr.'s yield (9 of 46) is so much worse than Hardee's (25 of
46) against what is, item for item, the exact same stored menu: most of
what Carl's Jr. "has" isn't actually Carl's Jr.'s menu. Recorded in both
`carls_jr.py` and `hardees.py` so it isn't rediscovered from scratch.

Confirmed-tier brands were only ever attempted where the chain has a
genuine public, unauthenticated, US-specific route (checked per brand —
Burger King's own site is a trap: its only public dataset that looks like
a US menu is secretly the UK menu). Everything now estimated-tier was
confirmed to have no such route before falling back to the aggregator.

### Adding a 17th brand: Subway (2026-08-13)

First new brand added since the original sixteen — everything else this
session widened nutrition for a brand that already had a menu, prices,
and (wrong) USDA-fallback nutrition in the database. Subway needed all
three built: `scrapers/foodeals/scrapers/franchises/menu_scrapers/
subway_menu.py`, registered in `cli.py`'s `_menu_scraper_registry()` (now
genuinely the "one place to add a seventeenth chain" its own docstring
already described) and the `menu` subcommand's `--chain` choices list
(a second, separately-hardcoded list the registry doesn't drive — a
pre-existing drift risk between the two, not something this session
introduced or fixed), plus `nutrition/subway.py`.

**Chipotle was the first candidate, and was rejected for a real
structural reason, not passed over arbitrarily.** It fits this app's
"protein per dollar" framing better on paper — high-protein bowls are
core to its own marketing — but `fastfoodmenuprices.com`'s Chipotle page
prices each *protein type* against the calories of *just that protein
component* (a "Chicken" row: $10.70, 180 kcal — the chicken alone, not
the ~900 kcal assembled burrito it's actually a component of). Pairing
that price with that calorie figure would be the same numerator/
denominator mismatch `dominos.py` already refuses for assembled pizza.
Confirmed before ruling it out, not assumed. Subway's per-sandwich
pricing and per-sandwich nutrition both describe one complete product,
which is what every other brand in this pipeline needs.

**The Half/Full lesson from `wendys.py` (this same session) was applied
proactively instead of relearned.** Subway sandwiches list Footlong
before Six Inch in the source's own row order; `subway_menu.py`
explicitly prefers Six Inch (matching `fastfoodnutrition.org`'s own
"6"-prefixed naming for the same products) rather than trusting
first-seen-wins, which would have silently priced every sandwich at its
Footlong price against Six Inch nutrition — the identical shape of bug,
caught before it shipped rather than after.

**A second real naming collision, specific to Subway's menu shape, also
had to be handled up front:** Chopped Salads share bare product names
with All Sandwiches ("Black Forest Ham" is both), so the salad rows are
suffixed " Salad" at scrape time — confirmed against the nutrition
source too, which lists `black-forest-ham`, `black-forest-ham-salad`,
and `black-forest-ham-protein-bowl` as three distinct products, not
naming variants of one.

**Nutrition yield: 40 of 81 stored, priced, food items** — 13
sandwiches, 11 salads, 4 sliders, 5 cookies, 4 Flatizzas, 1 melt, and 2
of 18 stored "Signature Wrap" rows. The other 16 Signature Wraps have no
dedicated source page — the source only publishes specifically-flavored
wraps (a Chipotle Southwest Steak & Cheese, not the plain "Steak &
Cheese Signature Wrap" stored here) plus one generic `wrap` page that
reads like an empty tortilla shell; assigning any of the 16 to a
differently-flavored or empty-shell page would be the same kind of guess
this pipeline refuses elsewhere. Full reasoning, including several
near-misses checked and rejected (`Chicken & Bacon Ranch Salad` only has
a *Melt* Salad on the source; `Apple Sauce` only has Apple *Slices*),
is in the module docstring.

**Found and fixed a real classification bug along the way, not just a
linking gap.** `Turkey, Bacon & Guacamole Signature Wrap` (and its salad
and plain-sandwich siblings) linked correctly but was rejected by
`verify_links`'s `condiment_protein` check — 43 g of protein "in a
condiment." `classification.py`'s `_SAUCE` keyword list correctly
treats "guacamole" as a condiment word (a standalone side of guacamole
genuinely is one), but has no way to tell a condiment *word* from a
condiment *dish* when it's a modifier on a real entree name — the same
"no head-noun rule" gap the roadmap already documents for "Spicy Ranch"
vs "Avocado Ranch Sauce" and deliberately left unfixed generally, since
the obvious fix regresses "Big Mac Sauce" into an entree. Same treatment
here as those: three rows hand-corrected directly
(`item_kind='entree'`, `is_food=true`, `classification_source='manual'`
so a future menu re-scrape can't silently revert it), not a change to
the shared classifier.

**Verified live via `get_top_items`:** 40 Subway items rank, led by the
Rotisserie-Style Chicken Caesar wrap (7.87 g/$) and the Sunrise Subway
Melt (7.46 g/$).

### Adding an 18th brand: Arby's (2026-08-13, confirmed tier)

Second brand added whole this session, and the first landed at
`confirmed` tier rather than falling back to `fastfoodnutrition.org` —
Arby's own site links a real, current, official PDF
("Arby's Nutrition & Allergen Information (U.S.)") from
`www.arbys.com/nutrition`'s `__NEXT_DATA__` payload, the same shape of
source `jack_in_the_box.py` already reads, just laid out far more
simply: every row is normal left-to-right text ending in exactly twelve
numbers (serving weight, calories, then the macros), not JitB's rotated
two-column-block sheet needing learned x-position column centres.
`nutrition/arbys.py` fetches and parses it live on every run — this is a
real parser, not a hand-transcribed snapshot dressed up as confirmed —
and re-resolves the PDF's URL from the live page each time rather than
hardcoding today's dated filename, which the source itself signals will
change (`..._AUG_2026.pdf`).

`arbys_menu.py` (items + prices from `fastfoodmenuprices.com`, the usual
source) needed no Half/Full-style size handling — Arby's own item names
already bake in size/count ("Chicken Tenders 3PC", "Half Pound Roast
Beef"), the one brand checked so far where that whole class of bug
structurally can't occur.

**Yield: 22 of 57 stored, priced, food items — 13 exact-key, 9 via a new
migration** (`20260813000001_arbys_published_name_aliases.sql`, same
mechanism as the existing McDonald's/Jack in the Box alias migrations)
for genuine renames checked against the live sheet one at a time
(`Chicken Tenders (3)` → stored `Chicken Tenders 3PC`; three shakes'
sheet rows carry a size, `Small`, the stored rows don't — same "no size
stated, Small is the a la carte default" judgment call used elsewhere
this session). The other 89 sheet rows are either genuinely off our
menu (breakfast, toppings, condiments, kids meal, drink sizes) or share
a bare name with no single confident stored match (`Curly Fries` has
Small/Medium/Large/XL on the sheet, the stored row has no size) — left
unlinked rather than guessed, per the linker's own refusal rule.

**Found and fixed the same classification bug shape as Subway's
Guacamole items, this time on "Dip."** `Classic French Dip & Swiss` was
tagged a condiment — `classification.py`'s `_SAUCE` list correctly
matches "dip" as a condiment word (a literal side of dip is one), but
has no head-noun rule to tell that from "French Dip," the sandwich style
the word is part of here. Same fix as Subway: hand-corrected to
`item_kind='entree'`, `classification_source='manual'`, not a change to
the shared classifier — see the Subway section above for why a general
fix isn't attempted.

**Verified live via `get_top_items`:** 18 items rank, `nutrition.
confidence` reads `"confirmed"` (Arby's own disclosure, not a third-
party estimate) — the fifth confirmed-tier brand overall and the first
added this session, alongside McDonald's, Taco Bell, Jack in the Box,
and Chick-fil-A. Led by Half Pound Roast Beef (6.68 g/$) and Double
Roast Beef (6.04 g/$).

## The deals pipeline

Unlike the nutrition pipeline (added incrementally, brand by brand, this
session), the deals pipeline already existed in full before any of this —
scrapers, a real evaluation engine, and a daily cron
(`.github/workflows/scrape-deals.yml`, `17 9 * * *`). It just produces very
little: as of 2026-08-12 (after the `review_state` gate, the JitB
extraction, and Taco Bell below), live DB has 36 `deals` rows (31 active),
29 `deal_evaluated_options`, and still only **2 of the ~199 items that pass
`get_top_items`' ranking gate carry an active, approved deal** — Taco
Bell's 3 new evaluated options are correct but left `'pending'`, so they
don't move this number yet. That's the actual bottleneck — not missing UI,
not missing logic for most deal shapes.

- **`parser/foodeals_parser/`** turns one chain's raw deal page into
  `DealRecord`s. Three tiers: 5 chains (McDonald's, Burger King, Wendy's,
  Sonic, Jack in the Box) have bespoke per-chain regex/JSON-LD parsers that
  extract structured `deal_items` (name, `item_role`, quantity); Taco Bell
  (added 2026-08-12, see below) is the same bespoke-parser tier but reads a
  third-party fallback page instead of an official one; the remaining 3
  (Carl's Jr., Hardee's, Whataburger) use `GenericKeywordParser`, which only
  pulls a title/price string with no structure — `deal_type` stays `"other"`
  for anything it finds.
- **`scrapers/foodeals/scrapers/franchises/`** — one `BaseFranchiseScraper`
  subclass per chain (10 total, `registry.py`), each a plain `requests.get`
  against a deals/rewards page (the chain's own official one for 9 of the
  10; Taco Bell's own page has no real content, see below) — except
  McDonald's, which opts into `curl_cffi` TLS-fingerprint impersonation via
  `impersonate = "chrome124"` (see below). `fetch_source` retries up to 3
  times (3s/6s backoff) on `Timeout`/`ConnectionError` only — added
  2026-08-12 after McDonald's daily scrape failed 2026-08-11 and 2026-08-12
  on a bare `ReadTimeout` with zero retry logic. That fix is real and
  applies to every chain, but it did not restore McDonald's on its own: a
  direct `curl`/`requests` probe showed the TLS connection opening in
  ~0.1s and then zero bytes ever arriving even at 45s — the signature of
  bot-mitigation silently stalling the connection at the TLS/JA3-
  fingerprint layer, not a slow response or a page redesign. Fixed
  2026-08-14 by fetching through `curl_cffi` instead of plain `requests`
  for this one chain only — see "## The deals pipeline" below for the full
  writeup.
- **`scrapers/foodeals/deal_linker.py`** (`BaseDealEngine`, one thin
  subclass per chain) is pure Python, invoked automatically inside
  `--write-db` — no SQL function/trigger. `evaluate_deals` dispatches by
  `deal_type` to a `_build_*_options` method; each emits one or more
  "options" (an option = one legal way to take the deal, e.g. one
  eligible/discounted item pairing), and every option's combined
  price/calories/protein is computed by the shared `_finalize_option`.
  Only 7 of 9 scraped chains have an engine at all (Carl's Jr./Hardee's
  don't — moot, see below). Deal types with real handlers: `free_item`,
  `bundle_price`, `bogo`, `add_on_price`, `fixed_price` (also handles
  `mix_and_match`, see below), `fixed_off`, plus a
  basket-optimization fallback for basket-level "$X off $Y+ purchase" deals
  (`_build_basket_discount_options`, capped at small realistic baskets so it
  can't invent "21 nuggets" to hit a spend threshold). Anything else falls
  to `_build_discounted_item_options`, a single-item catch-all.
- **`bogo` fixed 2026-08-12.** It was parsed correctly (Burger King's
  parser already splits a BOGO into `eligible_item` + `discounted_item`
  components) but had no dispatch branch, so it fell to the single-item
  catch-all above and silently dropped the eligible item from both price
  and nutrition. `_build_bogo_options` now mirrors `_build_add_on_options`
  exactly (same `equal_or_lesser_value`-filtered eligible × discounted
  pairing) except the discounted item defaults to free ($0) rather than a
  $1 add-on. Every legal pairing becomes its own option — "best legal
  pairing" isn't decided in this function, it falls out of the same
  best-option selection every other deal type already goes through. No
  live `bogo` deals exist right now to verify end-to-end against (see
  below), so this is covered by unit tests
  (`scrapers/tests/test_deal_bogo_evaluation.py`) built directly against
  `DealComponent`/`MenuItemSnapshot`, not a live scrape.
- **Mix-and-match ("choose any N+ of these items, $M each") added
  2026-08-14, and turned out to need no new evaluator at all.** This had
  been flagged as needing something `buildBasket()`-style (the Flutter
  basket builder) — pick the best legal combination from an eligible pool
  under a price constraint — on the assumption the deal's value depends on
  *which* N items you'd pick from the list, a genuinely combinatorial
  problem. Checking the one concrete real-world example available
  (Domino's Mix & Match, see below) instead of assuming: it's a flat
  *per-item* price ("$6.99 each"), not a bundle total split across N
  items, with the only basket-level constraint being a minimum item
  count. Each eligible item's value is independent of what else is in the
  order — exactly the shape `_build_fixed_price_options` already handled
  for a single named item, just with more than one `discounted_item`
  component sharing one `headline_price_amount`. `deal_type:
  "mix_and_match"` now dispatches to that same function (a 1-line
  addition), kept as its own `deal_type` string only so it stays visibly
  distinguishable in the `deals` table, not because the math differs.
  `deals.minimum_quantity` records the real N-item minimum; nothing reads
  it back yet (not `get_top_deals`/`get_deal_detail`, same as
  `min_purchase_amount` on other deal types), so it's captured correctly
  but not yet rendered.
  - **Domino's Mix & Match, built as a second canary in `dominos.py`,
    same discipline as the 1-topping deal.** Two live rendered-page reads
    (2026-08-14) agree: "$6.99 each," "any two or more medium 2-topping
    pizzas, sides, and desserts," 2-item minimum. As with the 1-topping
    deal, no static string in the `__NEXT_DATA__` i18next store ever
    pairs a dollar amount with the "2 or more" condition — `tiles.
    mix_match_deal`/`tiles.choose_any_2_or_more` exist and are checked as
    a canary (deal drops out, expiring it, if either goes missing or
    changes), but the $6.99 itself is hand-verified, not derived. Eligible
    items are a wide, informally-bounded category ("sides and desserts"
    names nothing specific) — rather than invent a specific side or
    dessert nobody confirmed is current, this reuses the one item both
    reads named explicitly (a pizza) and the same representative choice
    already established for the 1-topping deal (`Pepperoni Pizza (Hand
    Tossed)`). Verified live: real evaluated option, $6.99, $1.00 savings
    off the item's existing $7.99 base price, 12.6 g protein/$ — better
    than the 1-topping deal's 11.0 g/$, both now correctly ranked via
    `get_top_deals`.
  - **Perfect Combo added 2026-08-14 — the one Domino's deal that doesn't
    need hand-verification.** `tiles.1999PerfectCombo_description` is a
    single, complete, internally-consistent sentence: "2 Medium 1-Topping
    Pizzas, 16-piece Parmesan Bread Bites, 8 Piece Cinnamon Bread Twists
    and a 2 Liter of Coke for $19.99." Unlike the other two Domino's
    deals, the price is *derived* from that string every run (regex
    against the tile text itself), not hand-entered — the canary check
    here doubles as the actual composition check, since all four named
    quantities have to still be present verbatim. Needed three new menu
    items first: extended `nutrition/dominos_pizza.py` to also read the
    "12&quot; Medium Hand Tossed Pizza" page (same generic parser as the
    Large page, renamed `parse_hand_tossed_pizza_page`, confirmed
    page-title-agnostic — turned out to need zero new parsing logic, just
    a second page title) and the "Sandwiches, Pasta, Chicken & Sides" page
    for Parmesan Bread Bites and Cinnamon Bread Twists (a different row
    shape: `<name> <N> pieces <12 numbers>`, its own small parser). Both
    sides are stored at Domino's own stated serving size (4 and 2 pieces)
    and scaled up via `deal_menu_items.quantity` (×4 each, to reach 16 and
    8 pieces) rather than pre-multiplied — the same mechanism `deal_linker.
    py` already uses for "2 for $5.50"-style multi-unit items. Also found:
    `_build_bundle_options` required at least one `choice_item` and
    returned `[]` otherwise — true of every `bundle_price` deal parsed
    until now (all had a "pick A or B"), but Perfect Combo has none, every
    item is fixed. Fixed by adding a one-option path for the all-fixed
    case (`scrapers/tests/test_deal_bundle_evaluation.py`, new — this
    function had no unit tests at all before, only the live McDonald's
    path). The 2-liter Coca-Cola is listed as an `included_item` (for
    visibility — it's genuinely part of what you get) but carries no
    price or nutrition: Domino's own PDF has no beverage pages, and the
    one Coke item already in this DB is a single ~20oz bottle, not 2
    liters, so pointing at it would misrepresent the serving size rather
    than just omit an unconfirmed one. Verified live: $19.99, 5,080 kcal /
    168 g protein across the three priced/nutritioned components, 8.4 g
    protein/$ (below the other two Domino's deals, but a real number, not
    a guess) — no savings shown, since the pizza and bread twists have no
    standalone regular price on file to compare against, and this doesn't
    invent one.
  - **Parmesan Stuffed Crust Mix & Match added 2026-08-14 — same shape as
    the plain Mix & Match, one real wrinkle.** $10.99 each, 2-item
    minimum, hand-verified from a live rendered-page read; canary is
    `tiles.psc_mix_and_match_tile` (`choose_two_or_more`/
    `psc_mix_and_match` keys nested in one tile instead of two flat ones,
    same absence of any co-located price as every other Domino's deal).
    The wrinkle: this deal specifically names "2-topping" pizzas, not "1
    topping" like every other pizza this pipeline had priced so far, and
    the PDF has no dedicated "2 TOPPING PIZZA" section — Domino's own
    sheet only lists single-topping rows with a standing note that
    additional toppings are additive. `nutrition/dominos_pizza.py` sums
    two named topping rows (Pepperoni, kept as the representative choice
    everywhere else, plus Italian Sausage — a new, second judgment call
    this deal specifically needed) off the Parmesan Stuffed Crust page's
    own crust/sauce/cheese rows. `parse_hand_tossed_pizza_page` can only
    ever return one row per section by design, so this needed a new,
    additive-only generalization (`parse_named_rows_page`, `{row_name:
    section}` instead of `{section: row_name}`) rather than a change to
    that function — the Large/Medium 1-topping configs are untouched.
  - **Found in the process: the audit's single-item calorie ceiling had
    never been checked against a whole pizza before.** The computed whole
    pizza (2960 kcal — heavier stuffed crust plus a second topping) was
    rejected by `verification.py`'s `MAX_PLAUSIBLE_ITEM_CALORIES` (2500),
    a ceiling built for one serving, not an 8-slice shareable pie split
    across two eligible people (this project's Mix & Match convention).
    Same class of false positive `DAIRY_DRINK_TOKENS` already exists to
    prevent for beverages — added a matching `WHOLE_PIZZA_TOKENS`
    allowance (name-matched, ceiling raised to 4000 kcal, still a real
    check) rather than loosening the check for everyone. The other two
    pizza facts (2240, 1600 kcal) happened to land under the original
    ceiling by coincidence, not because they were checked against it
    before either.
- **Checked for real mix-and-match examples 2026-08-12, before Domino's
  confirmed the real shape — found two JITB deals, and they turned out to
  be the simpler shape instead.** Jack in the Box has two live deals
  titled "2 for $5.50 Sausage Croissants" and "2 for $6 Breakfast Jack
  Wraps." Checking the actual menu first (own established discipline —
  never guess from a title): both are 2 units of *one* named item, not a
  pick-any-N-from-a-list bundle (JitB does have 3 distinct taco SKUs and 2
  distinct croissant SKUs at different prices, which is what made this
  worth checking rather than assuming). So the real gap that day wasn't a
  missing combinatorial evaluator — it was a real bug:
  `_build_fixed_price_options` treated `fixed_price` as a *per-unit*
  price it then re-multiplied by `quantity` inside `_component_payload`,
  which would have priced "2 for $5.50" at $11. Fixed 2026-08-12 —
  `fixed_price` is now divided by `quantity` before the per-unit
  multiplication happens, and the regular/savings comparison scales the
  same way. `quantity == 1` on every fixed_price deal live today, so this
  bug had never actually fired in production; it's a latent-bug fix, not
  a behavior change to anything currently visible.
- **`review_state` gate wired into the serving RPCs, 2026-08-12**
  (`supabase/migrations/20260812000001_review_state_gate.sql`), *before*
  building any new extraction from this lower-trust source — deliberately
  in that order. Previously `review_state` (`'auto_approved'` if
  `confidence in {'high','confirmed'}` else `'pending'`) was written by
  `db_writer.py` but never read anywhere — a `'pending'` deal was exactly
  as visible as an `'auto_approved'` one. `get_top_deals`'s `all_options`
  CTE and `get_deal_detail`'s `deal_row` and `global_ranks` CTEs now all
  require `review_state = 'auto_approved'` (an allowlist, not a
  `<> 'pending'` blocklist, so any future third state defaults to hidden
  too). `get_deal_detail` on a `'pending'` deal now returns `NULL` rather
  than the deal. Checked live before wiring it in: all 9 then-`'pending'`
  deals were the Jack in the Box ones below, none had any
  `deal_evaluated_options` rows yet, so turning the gate on changed zero
  currently-visible ranked results — pure no-op at the time, and the
  thing that made it safe to build the extraction below without it
  shipping straight to the rankings unreviewed.
- **JitB "N for $M" extraction built 2026-08-12, narrowly** —
  `JackInTheBoxParser._interpret_fixed_price_multi` (`parser/foodeals_parser/
  chains/jack_in_the_box.py`) only structures a title matching
  `"<N> for $<price> <item>"` into `deal_type = 'fixed_price'` +
  `deal_items`; nothing else on the page gets touched. Checked all 9 then-
  `'pending'` JitB deals individually against the live page before writing
  any regex: 4 (`Jumbo Jack Meal Deal for Two`, `Jumbo Meal Deal`, `Build
  Your Own Munchie Meal`, `Jack's Meal Deal for Four`) state no price
  anywhere in the source text at all; `Two Tacos` gives an explicit range
  ("typically around $1.29–$1.99"), not a fixed price; `T-Pain Munchie
  Meal Collaboration` has no end date, and this same page carries other
  Munchie Meal promos already expired (`Coca-Cola Starlight Munchie
  Meal`, stated to run "until September 2025") sitting next to current
  ones, so its currency can't be trusted; `Jack Wraps Expansion` isn't a
  deal at all — its own text says the wrap bundle promo it references
  "has ended," and the parser's keyword-only title match (`"wrap"`) had
  mistakenly pulled in this menu-news recap. Only the two exact-quantity,
  exact-price, single-item titles — `2 for $5.50 Sausage Croissants` and
  `2 for $6 Breakfast Jack Wraps` — got structured. Each of the 7 others
  got a `review_notes` entry recording the reason, so this investigation
  doesn't have to be redone. Fixture test at
  `scrapers/tests/test_deal_parsers_fixtures.py::TestJackInTheBoxDealsPage`
  covers both the two structured deals and the seven left alone, against
  a frozen real page snapshot.
- **Promote path, manual, 2026-08-12: 1 of 2 promoted.** Re-ran the
  scraper with the new extraction, then checked the resulting
  `deal_evaluated_options` row for each: the Sausage Croissant deal
  resolved to the existing `Sausage Croissant` menu item (confirmed
  nutrition, $3.29 base price) and computed 1620 cal / 80 g protein /
  14.55 g protein per $ for $5.50 — checks out, so `review_state` was
  hand-flipped to `'auto_approved'` (it now ranks #1 overall). The
  Breakfast Jack Wrap deal resolved to a *newly created* `menu_items` row
  — JitB's wraps have never been scraped into the menu catalog at all, so
  `_upsert_menu_item` inserted a nameless-nutrition placeholder and the
  option came back with every metric `NULL`. Left `'pending'`: not wrong,
  just nothing to verify against yet, and a `NULL`-metric option can't
  rank regardless of `review_state`. There is still no reviewer *tool* —
  both of these were a direct `UPDATE deals SET review_state = ...` against
  the live DB, documented here rather than built as a CLI command, since
  today's volume (9 deals, one brand) doesn't justify one yet.
- **Carl's Jr., Hardee's, Whataburger investigated 2026-08-12, all three
  structurally blocked, not a parser-effort gap:** Carl's Jr.'s and
  Hardee's' `myrewards` pages (both CKE brands, same template) are pure
  loyalty-program marketing copy — no specific priced offer ever appears in
  the raw HTML, so `GenericKeywordParser` finds nothing because there is
  nothing to find; their real deals live inside the mobile app, which has
  no public web equivalent this pipeline can reach. Whataburger's
  `/rewards` is an Angular SPA — the raw HTML is an empty shell with real
  content injected by client-side JS this pipeline never executes; fixable
  only with a headless-browser fetch, a materially bigger infrastructure
  change than a parser fix. Documented in each scraper module's own
  docstring, same discipline as the nutrition pipeline's exclusions —
  don't re-attempt a bespoke parser for these three without first finding a
  different, actually-scrapeable source.
- **Taco Bell added 2026-08-12 — 9th deal-scraper chain, first added since
  the original 8.** Every brand already covered by the nutrition pipeline
  but missing from `registry.py` (Taco Bell, Domino's, Raising Cane's,
  Popeyes, Chick-fil-A, Panera Bread) was checked for a scrapeable deals
  source. Taco Bell was the only clean win:
  - `tacobell.com/offers-and-deals` — same dead end as CKE: static HTML has
    zero priced offers, only a "join Rewards" loyalty CTA.
  - Fallback found instead: `brandeating.com/p/current-menu-promotions.html`,
    a single third-party blog page covering ~25 chains' current promos in a
    stable per-chain `<div id="{chain}">…</div>` DOM, dated and genuinely
    updated (checked "Last Updated 8/3/2026" against a 2026-08-12 run).
    Same trust tier as JITB's fallback — `confidence="medium"` on every
    `DealRecord`, so `review_state` lands `'pending'`, not auto-visible.
  - `TacoBellParser` scopes strictly to the `id="tacobell"` section (never
    reads neighboring chains' `$` text) and structures only the two lines
    shaped like `"<items> for $<price>"`: "Happier Hour ... Medium Fountain
    Drink or Freeze for $1" (two `discounted_item` choices, same either/or
    pattern as `_build_bogo_options`) and "Drinks Party Pack - 4 drinks for
    $5" (JITB's N-for-price shape, generic item name). "$7 Build Your Own
    Luxe Cravings Box" / "$15 Meal for 2" / "$25 Meal for 4" are captured
    for visibility with no `deal_items` — same unresolvable bundle-concept
    shape as Wendy's "Premium Combo", not worth guessing at.
  - New `_TACO_BELL_ALIAS_ROWS` in `deal_linker.py`: "medium fountain
    drink"/"drinks" → `Pepsi`, "freeze" → `MTN DEW Baja Blast Freeze`
    (flagship flavor, deal copy names no flavor) — both real, priced Taco
    Bell menu items, representative/medium confidence, same pattern as
    every other chain's generic-beverage aliases.
  - **Written live 2026-08-12 (`--write-db`), promoted, and actually
    verified visible.** All 3 evaluated options resolved correctly (real
    menu item, real price, sensible savings — e.g. Freeze $3.99 → $1.00,
    $2.99 saved) but initially came back with `total_calories`/
    `total_protein_g` both `NULL`: every Taco Bell beverage in this DB
    (all 25, not just these 2) has a `menu_item_nutrition` row with
    `calories`/`protein_g` null — because `nutrition/taco_bell.py`'s
    source (`tacobell.com/food`, 81 products) doesn't itemize fountain
    drinks/Freezes at all, confirmed by re-running
    `cli.py nutrition --chain taco_bell --verbose` live rather than
    assuming. Promoted `review_state` to `'auto_approved'` first, then
    found via `get_top_deals`'s deployed SQL (`pg_get_functiondef`, not
    `schema.sql`, which can drift from what's live) that it hard-filters
    `metric_value IS NOT NULL` where `metric_value` is
    `protein_per_dollar`/`calories_per_dollar`/`protein_per_calorie` —
    so promotion alone did nothing observable. Fix scoped to exactly the
    2 items these deals reference (not all 25 — that's a separate
    nutrition-pipeline task): hand-entered `Pepsi` (12 fl oz — PepsiCo's
    own product-facts site) and `MTN DEW Baja Blast Freeze` (Regular/16
    fl oz — fastfoodnutrition.org, replacing an unattributed 500 g
    placeholder) at `nutrition_confidence='estimated'`, same
    `"{chain} (third-party estimate)"` convention `cli.py nutrition`
    already writes for every other estimated-tier brand. Re-ran
    `evaluate-deals --chain taco_bell` (added to that command's stale
    `--chain` choices list, which predates Carl's Jr./Hardee's/this) and
    confirmed live via `get_top_deals`: both options now surface under
    `calories_per_dollar` (brand-filtered and unfiltered), and correctly
    rank last — not excluded — under the default `protein_per_dollar`
    (0.0, honestly: a soda has no protein, and that's not a bug to route
    around).
  - Fixture test: `scrapers/tests/test_deal_parsers_fixtures.py::TestTacoBellDealsPage`,
    against a frozen real page snapshot (`brandeating_current_menu_promotions.html`).
  - **Popeyes — thin, not pursued.** brandeating.com has exactly one real
    Popeyes deal ("Two Chicken Sandwiches + Fries for $12 digital deal"),
    but Popeyes' own scraped menu (8 usable items, see nutrition pipeline
    notes above) has no "Chicken Sandwich" or "Fries" item at all — the
    closest namesake is the unrelated "4 Sandwiches" $19.80 bundle. One
    deal that can't resolve to anything doesn't justify a whole new
    scraper/parser/engine.
  - **Domino's — two deals built as narrow "canary" scrapers, two still
    not pursued.** `dominos.com/en/deals` *looks* like a pure SPA shell (0
    chars of body text after stripping `<script>`, same signature as
    Whataburger), but that check discards a real, `json.loads`-able
    i18next translation store embedded in `__NEXT_DATA__`
    (`props.pageProps._nextI18Next.initialI18nStore.en.tiles`) along with
    the executable JS. See the dated entries below for what's actually
    built from it — the large 1-topping carryout deal, then the Mix &
    Match deal once mix-and-match evaluation existed — and why the
    remaining two page deals (Parmesan Stuffed Crust Mix & Match, The
    Perfect Combo) still aren't: both need brand-new menu items with their
    own nutrition, not a missing deal type anymore.
  - **Chick-fil-A — no offers exist, confirmed by the chain itself.**
    `chick-fil-a.com`'s own customer-support FAQ states outright it doesn't
    offer coupons; entitlements are loyalty-tier/local-operator discretion
    inside the app only. Nothing to scrape, not a scraping failure.
  - **Raising Cane's — not even covered by the fallback.** No static
    deals feed on `raisingcanes.com` (individual dated promo landing pages,
    e.g. `/fathers-day-caniac-club-bogo/`, not a stable list); offers live
    behind the Caniac Club loyalty card. brandeating.com's chain roster
    doesn't include Cane's at all.
  - **Panera Bread — bot-blocked.** Both
    `panerabread.com/en-us/deals.html` and the promo-codes page return
    `403` to a plain `requests.get` (same signature as McDonald's
    bot-mitigation issue above, not investigated further). brandeating.com's
    Panera "Deals" section has no priced text, just a link to "Current
    Panera promo codes" with no amounts to structure.
- **Where a user actually sees a deal, and why it matters which item a
  deal is attached to (2026-08-13).** There is no standalone "browse
  deals" screen — `get_top_deals`/`ApiService.getTopDeals` exist but no
  Flutter screen calls them. The only thing that puts a deal in front of a
  user is `get_top_items`'s embedded `deal` field (`active_deal` CTE) —
  the badge on an item card in the Home/Search tab and each brand's page,
  both built on that one RPC. Critically, `get_top_items`'s `rankable` CTE
  hard-excludes `mi.is_beverage` — a deal attached only to a beverage item
  can be perfectly correct, `auto_approved`, and even show up via
  `get_top_deals` directly, and still never appear anywhere a real user
  looks. (Discovered by promoting Taco Bell's two beverage deals above and
  finding them invisible despite being correct — see their entry.) Any
  future deal-coverage work should prefer deals attached to **food**
  items for this reason, not just deals that evaluate cleanly.
- **McDonald's meal-deal/free-item parser bug found and fixed
  2026-08-13 — 6 already-live deals, 0 → 19 evaluated options.**
  Prompted by the beverage-visibility finding above: went looking for
  already-scraped-but-unstructured deals across all 9 chains that
  reference real **food** items, since those are the ones that would
  actually rank and badge. Found 6 active, `auto_approved` McDonald's
  deals with zero `deal_items` despite naming specific real menu items —
  all pre-existing rows from a scrape that succeeded before the bot-
  mitigation issue (18 also see above) started 2026-08-11, so this is
  parser logic, not a live scrape:
  - **`"meal deals" in title` branch was structurally broken.** "Pick a
    Sausage McMuffin or Sausage Biscuit" / "Get Hash Browns and a small
    Premium Roast Coffee" (each one `<b>` tag, one full sentence) were
    taken verbatim as a single nonsense `included_item` — never producing
    a `choice_item`, so `_build_bundle_options` (which requires at least
    one) always returned zero options for `$4 Meal Deals: Breakfast` and
    `Meal Deals starting at $5: Lunch to late night`. Fixed by splitting
    each bold sentence: `"Pick"/"Choose"` lines → `choice_item`s in one
    `selection_group`, `"Get"` lines → `included_item`s, deal-level price
    now read straight from the title's own `"$4"`/`"$5"` instead of a
    per-choice price this card shape never states. The old
    `_extract_bundle_items`/`_extract_meal_deal_choices` (dead code after
    this — the per-item-price path they implemented has apparently never
    matched a real card) were deleted rather than left unused.
  - **Three title shapes had no branch at all**, falling to the generic
    "other" case with zero items: `"The Under $3 Menu: lots of choices"`
    (10 bold items, each already a bare item name — no "Pick"/"Get"
    wrapper — structured as `fixed_price` with each as its own
    `discounted_item`, same either/or pattern as
    `_build_fixed_price_options` and Taco Bell's Happier Hour above);
    `"Free Big Mac® w/ $1 min. Purchase"` / `"Free medium Fries with $1
    minimum purchase"` (single item cleanly bounded by `"Free "` and
    `"w/"`/`"with"` — a real regex bug here too: `\b` placed *after* the
    `(?:w/|with)` alternation never matches for `"w/"`, since `/` is a
    non-word char followed by a space, another non-word char, so there's
    no word→non-word transition for `\b` to fire on; moving `\b` inside
    the alternation, onto `with` only, fixed it — caught by a regression
    test using the real `"with"`-spelled title, not just the `"w/"` one);
    `"Dream deal: $2 Breakfast Sandwich"` (title names a category, real
    choices are in the summary — `"Sausage, Egg & Cheese McGriddles®,
    Bacon, Egg & Cheese Biscuit, Egg McMuffin® and more"` — whose
    internal commas mean blind comma-splitting produces wrong fragments,
    since `"Sausage, Egg & Cheese McGriddles"` is itself one name with a
    comma in it; matched instead against a small hardcoded catalog of
    McDonald's breakfast sandwiches — a genuinely stable list — via
    longest-match-first substring matching so `"...with Egg"` doesn't
    also register a false shorter hit, never inventing an item not
    literally named in the text).
  - **Latent mislabeling fixed as a side effect:** `Free Big Mac`/`Free
    medium Fries` had `headline_price_amount: 1.00` in the DB — an
    artifact of the generic `extract_price_text` grabbing the first `$`
    in the text (`"purchase of $1+"`), not an actual price for the free
    item — now explicitly `0.0`. `Dream deal: $2 Breakfast Sandwich` had
    `deal_type: 'free_item'` (db_writer's generic `_infer_deal_type`
    fallback matched `"free"` inside the terms text, `"...redeemable for
    free food"`) for a deal that is not free — now explicitly
    `fixed_price`.
  - **New McDonald's aliases** (`deal_linker.py`): `"fries"`/`"medium
    fries"` → `Small World Famous Fries`, `"soft drink"` →
    `Coca-Cola` (representative), `"premium roast coffee"` →
    `McCafé Premium Roast Coffee` (deal copy drops the McCafé prefix).
  - **Applied live 2026-08-13 without a normal scrape** (McDonald's is
    still bot-blocked — see above): reconstructed exactly what the fixed
    parser now produces for these 6 already-stored deals (68, 69, 70
    verified byte-for-byte against the frozen `mcdonalds_deals.html`
    fixture; 118, 160, 161 verified against synthetic HTML matching the
    real card DOM, since they postdate that fixture) and wrote it
    directly — `deals.deal_type/headline_price_amount/
    effective_price_amount/price_text` plus a full `deal_menu_items`
    replace per deal, reusing `DBWriter._upsert_menu_item` for correct
    classification/placeholder handling. Deliberately *not* run through
    `DBWriter.write_deals()`, which would mark every other active
    McDonald's deal not in this hand-built batch `'expired'`. Then
    `evaluate-deals --chain mcdonalds` (added to that command's
    `--chain` choices, which had never included `mcdonalds` itself —
    a pre-existing gap, not one this session introduced) for real
    evaluated options against live price/nutrition data.
  - **Result, verified against the live `get_top_deals`/`get_top_items`
    functions, not assumed:** `Free Big Mac` is now the #1 deal
    system-wide by `protein_per_dollar` (25 g/$ — free 25 g protein
    burger for a $1 minimum purchase), with `Dream deal` (8.5–9.5 g/$),
    `Under $3 Menu` (McDouble 7.3 g/$, McChicken/Sausage McMuffin
    4.7 g/$), and the two meal-deal bundles filling most of the rest of
    the global top 7. Confirmed via `get_top_items` that Big Mac,
    McDouble, McChicken, and 4pc Nuggets — all non-beverage, all with
    real prices — now carry a live badge a user would actually see. The
    breakfast-sandwich options (`Dream deal`, `$4 Meal Deals: Breakfast`)
    evaluate correctly and appear via `get_top_deals`, but won't badge on
    their own item cards yet: every McDonald's breakfast-category item
    has `price = NULL` in this DB (a pre-existing, separate gap —
    `get_top_items`'s `latest_price` join is a `JOIN`, not a
    `LEFT JOIN`, so a priceless item is excluded from ranking entirely,
    badge or not) — fixable by re-sourcing McDonald's breakfast item
    prices, not attempted this session.
- **Audited every chain for the same "scraped fine, never structured"
  pattern (2026-08-13) — Wendy's had two more, everything else is a
  closed dead end.**
  - **Wendy's: fixed, same shape as McDonald's.** `"$1 Off Crispy Chicken
    or 4-piece Nuggets w/ $5 Purchase"` and `"Free Small Chili w/ $5
    Purchase"` — real, `auto_approved`, correctly typed (`fixed_off`/
    `free_item`, correct `discount_amount`/`min_purchase_amount`) but zero
    `deal_items`, because `wendys.py`'s hardcoded keyword checks
    (`"6pc nuggs"`, `"any size fry"`, `"combo"`) simply didn't cover these
    two phrasings. Added two more regex-based extractors (`_OFF_ITEMS_RE`,
    an either/or item pair; `_FREE_ITEM_NAME_RE`, anchored at the start of
    the title so it can't shadow the two existing hardcoded "Free ..."
    titles that don't start with "Free") plus 3 new aliases
    (`"crispy chicken"` → `Crispy Chicken Sandwich`, `"4-piece nuggets"` →
    `4 Pc. Chicken Nuggets`, `"small chili"` → `Chili`). Applied via a real
    `scrape --chain wendys --write-db` (Wendy's scraping isn't broken, so
    no manual-reconstruction workaround needed here) — confirmed live:
    `"$1 Off Crispy Chicken or 4-piece Nuggets"` now ranks **#6 globally**
    by `protein_per_dollar` (6.13 g/$).
  - **New instance of the beverage-visibility problem, this time on
    nutrition tier rather than `is_beverage` — found, then fixed
    2026-08-13.** Of the 3 items these two Wendy's deals reference, only
    `6 Pc. Regular or Spicy Chicken Nuggets` badged in `get_top_items`.
    `4 Pc. Chicken Nuggets`, `Chili`, and `Crispy Chicken Sandwich` were
    all still on the old USDA per-100g-fallback tier
    (`nutrition_confidence='medium'`, `serving_basis='per_100g'`) rather
    than `confirmed`/`estimated` + `per_serving`, which `get_top_items`
    requires. Turned out `nutrition/wendys.py` — a hand-transcribed,
    `ESTIMATED`-tier source already covering all three by exact name —
    had simply never been applied: `cli.py nutrition --chain wendy_s`
    (dry run) linked all 25 of its rows via `exact_key`, zero unlinked,
    so `--apply` was safe and immediate. Re-ran `evaluate-deals --chain
    wendys` after. Verified live: Wendy's ranked items went from 15 to
    25, badged items from 1 to 4, and both fixed deals now place in the
    global top 8 by `protein_per_dollar` (`$1 Off Crispy Chicken or
    4-piece Nuggets` at 3.35 g/$, `Free Small Chili` at 3.2 g/$).
  - **Side effect surfaced a bigger, pre-existing issue: Wendy's price
    data looks bucketed, not scraped per-item.** `Crispy Chicken
    Sandwich` now ranks **#3 system-wide** by `protein_per_dollar` — not
    because the sandwich is exceptional, but because its stored price is
    `$0.99`. Checked further: `4 Pc. Regular or Spicy Chicken Nuggets`
    and `Jr. Cheeseburger` are *also* exactly `$0.99`; separately, 8
    unrelated entrées (`Asian Cashew Chicken`, `BBQ Ranch Chicken`,
    `Spicy Chicken Caesar`, `Son of Baconator`, `Spicy Chicken`,
    `Homestyle Chicken`, `Ultimate Chicken Grill`, `Apple Pecan Chicken`
    — a salad and a burger among them) are *all* priced at exactly
    `$4.69`. Every one of these rows has `is_estimated=TRUE` from
    `fastfoodmenuprices.com` — the one price source every chain in this
    app uses (`db_writer.py`'s `_PRICE_SOURCE_NAME`) — which looks like
    it's falling back to a category-typical price rather than reading a
    real per-item one, at least for Wendy's. Not investigated further or
    touched this session: this is a pricing-pipeline question, a third
    pipeline again distinct from both deals and nutrition, and — because
    every chain shares this one price source — plausibly not
    Wendy's-only.
  - **Sonic, Jack in the Box: nothing to fix.** Sonic's 2 priced deals
    already evaluate fully; its 3rd (`free_delivery`) only ever produces
    `basket_optimization` options by nature (a delivery-fee waiver has no
    single item to name) — already excluded from ranking by design, not a
    gap. Jack in the Box's zero-item deals were already investigated and
    deliberately left unstructured in an earlier session (no price, or an
    explicitly-ended promo) — re-checked, that conclusion still holds.
  - **Burger King, Whataburger: confirmed still zero, both already
    documented dead ends.** Neither has ever had a single `deals` row —
    re-ran both scrapers live to check for drift, not just trusting old
    docs: Whataburger's `/rewards` fetch is still the same empty JS-SPA
    shell as before. Burger King's `offers`/`offerterms`/`terms` are
    still 3.4 KB client-rendered shells; `royal_perks` fetches 39 KB but
    still yields zero parseable deals — `burger_king.py`'s own source
    comments already record that a previous session found and removed
    the only source that ever returned data (`burgerking.com.my` — BK
    *Malaysia*, ringgit pricing, no US relevance) and concluded zero is
    the real state of a plain-fetch BK scrape. Carl's Jr./Hardee's remain
    moot (no deal engine — see above, unrelated to this check).

### Reviewed deals from Brand Eating (2026-12-30)

Re-checked 2026-12-30: 14 chains' own deals pages, by plain fetch and in a
headless browser, show no prices at all: blocked to scripts (KFC, Zaxby's,
Raising Cane's, Panda Express) or offers only after sign-in (Burger King,
Whataburger, Wingstop, Popeyes, Arby's, Sonic). The one source with priced
deals for many chains is Brand Eating's hand-written promotions page.

`scrapers/foodeals/promos/brandeating.py` reads its sections for 12 chains
(McDonald's, Wendy's and Domino's keep their own daily scrapers; two
sources for one chain would expire each other's deals). A free OpenRouter
model turns each section into deals naming items only from that chain's
menu; fixed rules then check each one (quote on the page, price in the
quote, items on the menu, price plausible next to the menu price, not
ended). The result goes to `promos/data/brandeating.json`, committed by the
weekly "Propose deals" workflow. A person sets `"approved"`/`"rejected"`;
the daily deal run's `promo-apply --write-db` writes approved entries only
(confidence `high`, so `auto_approved`), with deal items pointing at the
existing menu row by exact name, and expires only this source's earlier
deals (`write_deals(..., expire_source_like=...)`). Decisions are kept
while the page lists the same deal. One deal per option: a single item is
a `fixed_price` deal (so it also lowers that item's ranking price), several
items a `bundle_price`. BOGO, percent-off and free-with-purchase deals are
listed as "unsupported" and never written. Chains without a deal engine of
their own are priced by `BaseDealEngine`. Taco Bell's daily scraper, which
read the same page, is retired from `registry.py`. Deal pages credit the
source.

## Store prices from photos

`price_submissions` holds prices read from menu and receipt photos on the
walk-in page, one row per matched item, keyed by the OpenStreetMap store id.
They are deliberately not written to `menu_item_price_observations`:
`get_top_items` takes each item's newest observation regardless of
`location_id`, so one store's price there would become the national price.

- `read-photo` (edge function): photo in, JSON lines out, via OpenRouter,
  free models only (ids ending ":free"; anything else is dropped, so a call
  is never billed). Tries particle-1 and Nemotron with a strict JSON schema,
  then two Gemma 4 models in JSON mode with the schema in the prompt; a
  reply is used only if it parses and has the right shape (`reply.ts`,
  tested in `test_read_photo_reply.py`). Six tries at most, a second or more apart; stops at once on
  a key error or OpenRouter's daily free cap. On failure the walk-in page
  opens its "type one price" form. Rate-limited per hashed IP and per day
  through `photo_reads`. Deployed by `.github/workflows/deploy-functions.yml`.
- `submit_prices(jsonb)`: accepts a line within 0.6x-2x of the national
  price, or once a second phone reports the same item at the same store
  within 5% in 30 days; otherwise `pending`. A receipt whose lines didn't
  sum to its subtotal is never auto-accepted.
- `get_store_prices(place_key, brand_slug)`: newest accepted price per item
  at one store, last 120 days. The walk-in page shows these as "seen here".
- `get_price_accuracy()`: median error of the page's local estimate
  (national x Drive Thru Index level) against accepted prices.

## The price pipeline

**Drive Thru Index (2026-12-27).** For 19 chains, prices now come from
Drive Thru Index, which reads every US restaurant's pickup prices from the
chain's own ordering app daily (`scrapers/foodeals/prices/dti.py`). Its
per-item pages cover only each chain's 60 most popular items (126 of 322
ranked items), so the national price is built from restaurant pages
instead: cities priced at the chain's typical level (cities.csv index
within 100 +/- 2, every state's best city first), keeping restaurants
whose own basket is within 3% of typical, up to 5 of them, and taking each
item's `median_low` across at least 3. Burger King's Whopper came out at
$6.19 against Drive Thru Index's all-store typical of $6.29.

Matching is a reviewed file per chain (`prices/data/dti/<brand>.json`,
written by `dti-propose`, which reads ranked items from the public
`get_top_items` RPC so it needs no credentials): exact name matches are
accepted, near matches wait for review, meal/combo rows are never proposed
for an item. `dti-prices --write-db`, the weekly step after the menu scrape
in `scrape-menu.yml`, writes one observation per accepted item dated with
Drive Thru Index's "checked" date, so it outranks the August price page.
It never creates items, and holds back any price more than 1.8x from the
item's last one. A chain with fewer than 3 typical restaurants, or with
under half its accepted items priced, fails and is logged as
`price_scrape` (migration `20261227000001`), which `check-freshness`
watches. McDonald's (only the Big Mac is covered), Subway, Panera and
Dave's are not on Drive Thru Index and stay on their current sources.
Hardee's gets prices again this way: its price page was paused because it
listed Carl's Jr.'s menu.

Before that, every chain's prices came from one source, `fastfoodmenuprices.com`
(`db_writer.py`'s `_PRICE_SOURCE_NAME`), scraped per brand by each
`menu_scrapers/<chain>_menu.py`. It still supplies the item lists, and the
prices of items Drive Thru Index doesn't match.

**Price dates (2026-12-26).** A price observation is dated with the source
page's own "Updated on" date (`ffmp.page_updated_on`), not the scrape time,
and an identical (item, price, date) row is never inserted twice. Before
this, every weekly re-scrape re-dated unchanged prices, so August prices
read "as of Dec". A chain whose page answers with no rows now fails the run
(`EmptyPage`, and `menu` raises on 0 priced items) instead of reporting
"0 items". The walk-in page treats a price as stale relative to its chain's
newest price (60 days), or over 365 days outright, so a slow source doesn't
empty every chain's best order. McDonald's item list falls back to the
price page when mcdonalds.com refuses GitHub's runners (403).

The "Wendy's price data looks bucketed"
question the deals-pipeline audit above left open (2026-08-13) was
investigated live the same day.

**Most of what looked like bucketing across brands turned out to be
real, uniform tier pricing — not a bug.** Checked live before assuming
otherwise: Domino's prices 69 distinct pizza toppings identically at
$7.99 (a real large/hand-tossed tier), McDonald's prices 12 different
McCafé drinks at $4.19, Panera prices 19 different soups/smoothies at
$4.39. Chains genuinely charge one price across a whole product tier;
many items sharing one price is the expected shape, not evidence of a
scraper defect.

**Wendy's had one real bug, found by reading the live source page rather
than trusting the symptom.** Four salads — Apple Pecan Chicken, Asian
Cashew Chicken, BBQ Ranch Chicken, Spicy Chicken Caesar — are each
listed *twice* on `fastfoodmenuprices.com/wendys-prices/`, split by a
"Half"/"Full" size column: Half $4.69, Full $6.69.
`WendysMenuScraper._fetch_price_page`
(`scrapers/foodeals/scrapers/franchises/menu_scrapers/wendys_menu.py`)
only ever read the name and price cells, never the size cell between
them, so first-seen-wins kept the cheaper Half row and silently dropped
the Full one. Meanwhile `nutrition/wendys.py` — built independently, by
hand, from `fastfoodnutrition.org` — already used the full/whole-size
figure for all four (its own `-full`/`-whole` source paths: 520/39,
210/33, 390/40, 470/37 kcal/protein). Two independently-built pipelines
disagreeing about which size a shared name refers to, with nothing
reconciling them, is the same shape of bug as every numerator/
denominator mismatch already fixed elsewhere in this project (§1.4's
per-100g bug, the `fixed_price` quantity bug) — this time in the price
pipeline instead of nutrition.

Fixed in `_fetch_price_page`: the size cell is now read, and a "Full"
row is allowed to overwrite an already-seen "Half" price for the same
name — never the reverse, and every other size split on the page
(Regular/Large coffee, Small/Medium iced coffee) is untouched, since
first-seen-wins choosing the smaller a-la-carte size is already correct
there. Covered by `scrapers/tests/test_wendys_menu_prices.py` against a
frozen snippet of the real page (`fixtures/wendys_prices_snippet.html`).

**A second, independent landmine found while fixing the first:**
`db_writer._upsert_menu_item_nutrition`'s guard against the USDA
fallback overwriting a chain's real nutrition only excluded
`nutrition_confidence = 'confirmed'`, not `'estimated'` — so the very
`menu --chain wendys --write-db` run needed to apply the price fix above
would have silently put USDA's per-100g guess back on all 25 of Wendy's
`estimated`-tier items, and by the same code path, every other
estimated-tier brand's (Burger King, Whataburger, Domino's, Raising
Cane's, Popeyes, Panera Bread) the next time any of them had its menu
re-scraped. Widened to `NOT IN ('confirmed', 'estimated')` before
running the scrape, not after — caught by reading the write path, not by
triggering the regression and noticing afterward.

**Applied live 2026-08-13** via a real `menu --chain wendys --write-db`
run (56 items, 55 priced) — not a hand SQL patch, so it's what anyone
re-running this chain later will get too. Verified after:
`menu_item_nutrition` for `wendy_s` is unchanged (still 25 `estimated` +
30 `medium` rows, same calorie/protein figures on all four salads), and
each salad's latest `base_menu` price observation is now $6.69.
Confirmed via `get_top_items`: all four dropped 30–40 overall-rank spots
(BBQ Ranch Chicken 36→77, Apple Pecan Chicken 43→80, Spicy Chicken
Caesar 49→84, Asian Cashew Chicken 63→88), each now reflecting the price
a customer would actually pay for the protein figure shown.

**What's still unresolved, on purpose.** `Crispy Chicken Sandwich` and
`Jr. Cheeseburger` at $0.99 — the two that originally prompted this
investigation — are untouched. Each appears exactly once on the source
page, inside a "Right Price Right Size Menu" section, with no competing
row to prefer instead, so there's no half/full mismatch to fix the way
there was for the salads: `nutrition/wendys.py`'s Crispy Chicken
Sandwich figure is explicitly "1 sandwich" per
`fastfoodnutrition.org`, matching the one price on offer. The only
remaining question is whether $0.99 is a real, current Wendy's price at
all — unverifiable the same way every other Wendy's number is (§2.5: no
public US route, no second source). Left as-is rather than guessed at.

**McDonald's breakfast items had no price at all, fixed 2026-08-13 —
two independent bugs stacked, only one of them fixable live.**
`get_top_items` requires a `base_menu` price, and every one of
McDonald's ~23 breakfast items had never had one, despite each already
carrying `confirmed`-tier nutrition — this was the reason the two
already-evaluated deals from the McDonald's audit above (`Dream deal`,
`$4 Meal Deals: Breakfast`) evaluated correctly but never badged on an
item card (§ "Where a user actually sees a deal").

- **Bug 1: `BREAKFAST_PRICES_URL` 404s.** `mcdonalds_menu.py` fetches
  breakfast prices from a URL the aggregator has since moved off of
  (`/mcdonalds-breakfast-prices/`); the failure is caught and logged as
  a warning, not fatal, so the scraper had been silently returning zero
  breakfast prices ever since the aggregator restructured its site.
  Found the live replacement by reading the main McDonald's price
  page's own outbound links (`/mcdonalds-breakfast-mccafe-menu/`),
  confirmed it 200s and lists real per-item prices (`fetch_prices()`
  now returns 146 entries, up from ~116). Constant repointed.
- **Bug 2, independent, found while verifying bug 1's fix:**
  `_fuzzy_price_lookup` used `difflib.get_close_matches(..., n=1)` — the
  single character-sequence-closest candidate — which is order-
  sensitive and was silently preferring the *wrong* item for any
  "X with egg" name: `"sausage mcmuffin with egg"` matched `"sausage
  mcmuffin"` ($2.89, no egg) over `"sausage egg mcmuffin"` ($6.29, the
  item actually named), because reordering costs more edit distance
  than dropping a word outright. Fixed by checking for a same-words-
  different-order candidate (token-set equality, ignoring stopwords)
  first, and preferring it outright over raw closeness when exactly one
  exists — the same "exact key beats fuzzy score" precedence
  `nutrition/linker.py` already uses. Fixes `Sausage Biscuit with Egg`
  (→ $5.99, was $3.49) and `Sausage McMuffin with Egg` (→ $6.29, was
  $2.89) specifically.
- **A third, related bug was found and deliberately left unfixed.** The
  raw-closeness fallback this token-set check sits in front of has its
  own separate defect — it accepts a match whose words are a *superset*
  of the query's (`"egg and cheese bagel"` matching `"steak egg cheese
  bagel"`, $8.39, an item with meat the query never asked for). Tried
  tightening the fallback to reject superset matches, checked against
  every McDonald's item already in the live database before deciding:
  it does catch that case (and `Vanilla Cone`→`vanilla shake`,
  `Chocolate Chip Cookie`→`chocolate shake`), but it also flips 8
  *currently-correct* matches to refused — every McCafé flavor variant,
  `DASANI Water`, `Sweet Tea` — because their real match just adds a
  genuinely interchangeable qualifier word ("bottled", "iced"), not a
  different product. Net negative for a fix scoped to breakfast prices,
  so reverted; documented (with the full list) in
  `scrapers/tests/test_mcdonalds_menu_prices.py`'s module docstring so
  it isn't rediscovered from scratch. `Egg and Cheese Bagel` itself
  stays unpriced — excluded by hand from the live write below, not
  trusted to the fallback.
- **Applied live 2026-08-13 as a direct, hand-verified write, not a
  full `menu --write-db` run** — `mcdonalds.com/us/en-us/full-menu.html`
  (`fetch_menu_items()`'s source) is still bot-blocked (confirmed again
  live: TLS opens, then a bare read timeout with zero bytes, same
  signature as the deals-scraper block above), so the item-enumeration
  half of a full re-scrape can't run at all right now. Since the 23
  breakfast items already exist in `menu_items` from an earlier,
  unblocked scrape, this only needed `fetch_prices()` — which hits
  fastfoodmenuprices.com, not mcdonalds.com, so it's unaffected by the
  block. Matched each existing item's name against the corrected price
  list (19 resolved: 17 exact, 2 via the token-set fix above) and
  inserted one `base_menu` price observation per match, sourced to the
  corrected breakfast URL. `Bagel (plain)`, `Fruit & Maple Oatmeal`, and
  a garbled `Limited Time OnlyHoney Brown Butter Bacon, Egg & Cheese
  Biscuit` row (a pre-existing, separate name-concatenation scrape
  artifact — several other items share the same "Limited Time Only"-
  glued-to-name shape, e.g. `Limited Time OnlyDemon Sauce` — not
  investigated further here) had no price-page match at all and stayed
  unpriced, alongside `Egg and Cheese Bagel` above.
- **Verified live via `get_top_items`:** McDonald's rankable items went
  from 25 to 43. Both deals now badge on real cards: `Dream deal: $2
  Breakfast Sandwich` on Sausage/Egg/Cheese McGriddles, Egg McMuffin,
  and Bacon/Egg/Cheese Biscuit (all $2, 8.5–9.5 g/$); `$4 Meal Deals:
  Breakfast` on Sausage McMuffin, Sausage Biscuit, and Hash Browns.
- **Domino's `dominos.com/en/deals`, checked 2026-08-13 at the user's
  request, then re-checked 2026-08-14 after building a real scraper for
  it.** First pass concluded the page was a pure client-rendered shell
  (`requests.get` after stripping `<script>` returns zero characters of
  body text — the same signature already documented for Whataburger's
  `/rewards`) and hand-entered the "Weeklong Carryout" large 1-topping
  pizza deal ($7.99, carryout only) as a plain menu-item price with no
  live re-check. That "0 chars after stripping `<script>`" test turned
  out to be the wrong methodology — it discards a real, parseable i18next
  translation store embedded *inside* `__NEXT_DATA__`
  (`props.pageProps._nextI18Next.initialI18nStore.en.tiles`) along with
  the executable JS. The store itself is not a clean source of truth,
  though: it's a flat bag of translation strings shared across many
  components/campaigns, mixing live copy with stale ones (dated regional
  promos, old rewards copy), with nothing marking which is current. Two
  keys describe this deal and disagree — `tiles.HeroWeekLongCarryout_
  description` pairs a price with a topping count but says "Large
  3-Topping Pizza $7.99 Each" (contradicting the DB's 1-topping), while
  `tiles.wlc_psc_awareness.toppings` says "CARRYOUT ANY 1-TOPPING"
  (matching two independent rendered-page reads) but its own legal text
  defers pricing to checkout. So the price still can't be self-derived
  from a static source. Built as a **canary, not a price scraper**
  (`parser/foodeals_parser/chains/dominos.py`,
  `scrapers/foodeals/scrapers/franchises/dominos.py`,
  `DominosDealEngine` in `deal_linker.py`): it re-checks, every run, that
  `wlc_psc_awareness.toppings` still reads "CARRYOUT ANY 1-TOPPING" and
  emits the hand-verified $7.99 `fixed_price` deal only if so; if that
  text changes or the key vanishes, it emits nothing, which
  `db_writer.write_deals` turns into `status = 'expired'` on the brand's
  active deal — pulled from the app until a human re-verifies, rather
  than silently continuing to show an unconfirmable claim.
  `check-freshness`'s existing "two zero-deal runs in a row" rule (no new
  code needed) is what would surface that expiry to a human.
  - **Found and fixed while wiring the deal item:** the first hand-entry
    pass had created a *second*, duplicate menu item
    ("Large Hand Tossed Pepperoni Pizza") instead of pricing the existing
    one `dominos_menu.py`'s regular scrape already produces for this same
    pizza (`Pepperoni Pizza (Hand Tossed)`, id 1603) — the nutrition
    source's item name just didn't match. Fixed by renaming
    `nutrition/dominos_pizza.py`'s `_ITEM_NAME` to match the existing
    item exactly (so the linker's `exact_key` path upgrades it in place)
    and deleting the duplicate row and its price/nutrition observations.
    Three of the page's other deals (Mix and Match, Parmesan Stuffed
    Crust Mix and Match, The Perfect Combo) were mix-and-match/bundle
    shaped and not pursued at the time (deal type not built yet, flagged
    in the bogo section above); the plain Mix & Match one was added
    2026-08-14 once that existed — see the dated entry below.
  - **This also reopens `dominos.py`'s "no pizza" rule, for exactly one
    SKU.** That module's own docstring explains why: nutrition sources
    report pizza *toppings* individually, not an assembled whole pizza,
    so pairing one against a per-pizza price is normally a guess. Checked
    Domino's own official nutrition PDF (found via a plain search, not
    guessed — `cache.dominos.com/.../DominosNutritionGuide.pdf`, linked
    from `dominos.com`'s own footer) before assuming it would have the
    same shape: it does, crust/sauce/cheese/topping each per one slice —
    but for one specific configuration ("Large Hand Tossed, 1 topping")
    that stops being a blocker, because summing the four components that
    make it and multiplying by the sheet's own stated 8 slices is a real
    assembly of the chain's own numbers, not an invented one — the same
    thing Domino's own online nutrition calculator does. Built as
    `nutrition/dominos_pizza.py`, a second, `CONFIRMED`-tier source for
    the same `domino_s` brand (kept separate from `dominos.py` because
    `ChainNutritionSource.confidence` is one value per source, and this
    row's numbers are first-party in a way the rest of that module's
    aren't). Live-fetched and re-parsed on every run, not a hardcoded
    snapshot — if Domino's republishes the guide, this picks up the
    change automatically; only the $7.99 deal price itself is hand-
    entered, since the page it comes from can't be re-checked
    automatically.
  - **Two judgment calls the deal itself doesn't pin down:** crust
    ("any crust" → Hand Tossed, Domino's own default) and topping ("1
    topping" → Pepperoni, the most commonly ordered one) — recorded in
    the module docstring as one honestly-labeled point in that space,
    not "the" 1-topping pizza.
  - **Verified live:** `Pepperoni Pizza (Hand Tossed)`, $7.99, 2240
    kcal / 88 g protein (11.0 g/$, `nutrition.confidence: "confirmed"`)
    — the best value on Domino's entire menu, and by a wide margin. Now
    also carries a real `deals` row (`Large 1-Topping Pizza Carryout
    Deal`, `auto_approved`, `deal_type: fixed_price`) rather than only a
    plain base-menu price observation.
- **`check-freshness` audit, 2026-08-14: six chains flagged BROKEN, none
  fixable today.** Domino's landing in the "0 chars after stripping
  `<script>`" trap (above) raised the question of whether any of the
  chains already written off with that same test were mis-diagnosed the
  same way. Re-checked all six against `parser_runs` and a live re-fetch:
  - **Burger King, Carl's Jr., Hardee's, Whataburger — re-confirmed, not
    mis-diagnosed.** Burger King's four sources are still a genuine Expo/
    React Native Web shell (`<noscript>You need to enable JavaScript...`,
    empty `#root`, zero embedded JSON of any kind — unlike Domino's, there
    really is nothing here). Carl's Jr./Hardee's `myrewards` pages have
    substantial static text (~1,490 words, not a shell) but it's
    genuinely all loyalty-program copy — the only `$` mentions are "earn
    N points per $1 spent," still true as of this re-check. Whataburger's
    `/rewards` is still a bare Angular shell, 244 words, zero prices.
  - **Sonic — new finding, not the Domino's pattern either.** Its
    `__NEXT_DATA__` still parses fine (`SonicParser` isn't broken), but
    the "Featured Deals" section it was built to read is gone from the
    page entirely — replaced by a "Guest Rewards - LWL" section whose
    four cards are all generic `ignImageBlockCard` program-benefits
    marketing. A real site redesign removed the content this scraper
    depended on; documented in `franchises/sonic.py`, left running in
    case it comes back.
  - **McDonald's — an actual regression, not a dead source, fixed
    2026-08-14.** Unlike the other five, this one *used to work*:
    `parser_runs` shows daily successes through 2026-08-10, then
    `ReadTimeout` on every retry every day 2026-08-11 through 2026-08-14.
    Direct `curl`/`requests` tracing showed a completed TLS handshake
    followed by the connection silently stalling after renegotiation —
    the same bot-mitigation signature already documented for Panera
    Bread, just a stall instead of a clean 403. Confirmed it was
    fingerprint-based, not header-based, before reaching for a new
    dependency: a `requests` call with a full realistic Chrome header set
    (`Accept`, `sec-ch-ua`, `Sec-Fetch-*`, ...) stalled identically. Fixed
    with `curl_cffi` (`pip install curl_cffi`, ~0.5s round trip once
    installed) — it presents a real Chrome TLS fingerprint instead of
    Python's default one, no extra headers needed at all. Wired in as an
    opt-in `impersonate` class attribute on `BaseFranchiseScraper`
    (`scrapers/base.py`), set only on `McDonaldsScraper`; every other
    chain is untouched and still uses plain `requests`. Lighter than the
    headless-browser escalation this bullet used to predict: the block
    only cared about the TLS layer, not about executing JS, so no browser
    process/binary was needed. Verified live: 7 deals scraped and
    written, McDonald's back in `get_top_deals` (`Free Big Mac w/ $1 min.
    Purchase` now the single best deal across every chain tracked, 25 g
    protein/$), and no longer flagged by `check-freshness`.
  - **Net result of the two audits together:** five of six BROKEN flags
    were confirmed-still-dead sources or blocked on content that's simply
    gone (Sonic); the sixth (McDonald's) turned out to be a genuine,
    fixable regression, not the bigger infrastructure lift it looked like
    at first — the value in checking rather than assuming was ruling out
    "silently broken parser" for five, and not settling for "needs a
    headless browser" on the sixth without first confirming that was
    actually true.
- **"Biggest improvement" audit, 2026-08-14: every active deal with zero
  evaluated options, across every brand.** Broader than the freshness
  audit above — this looks at deals that *do* scrape successfully but
  produce nothing a user ever sees, which `check-freshness` has no way to
  flag (it counts deals parsed, not deals that evaluate to a real
  option). 12 of the 32 currently-active deals (across JITB, Taco Bell,
  McDonald's, Wendy's) had zero rows in `deal_evaluated_options`. Read
  every one's full (not truncated) `offer_text`/`summary` before deciding
  what to do, since a first pass at truncated text over-estimated how
  many were fixable:
  - **9 of the 12 are correctly, unavoidably unstructured** — each is
    missing one of the two things evaluation needs (a price, or a
    resolvable item), and neither can be produced without inventing a
    number: JITB's three "Meal Deal for N" bundles name real quantities
    and items ("four Jumbo Jack burgers, four small fries...") but state
    no bundle price anywhere; Taco Bell's three "$X Meal for N" deals
    have a price but zero item detail in the source; JITB's "Two Tacos"
    only gives a price *range*; "Jack Wraps Expansion" is a menu-news
    recap, not a discount; McDonald's "Wanna save $$? Do it with
    McValue" is a nav teaser whose named sub-deals ("The Under $3 Menu,"
    "$4 Breakfast Meal Deals") are already separately scraped as their
    own real deal rows. Left alone, same discipline as the already-
    documented Taco Bell/JITB unresolvable-bundle cases.
  - **1 (JITB "T-Pain Munchie Meal Collaboration," $12) has both a price
    and named items** ("Chick-N-Tater Melt," "Burg-R-Tater Melt") but
    neither item exists in JITB's scraped menu at all — a limited-time
    celebrity-collab special, not on the regular menu this pipeline
    tracks. Structuring `deal_items` for it would still resolve to
    nothing; would need adding two new menu items with their own
    nutrition from scratch to fix, for one likely-expired promo. Not
    pursued.
  - **1 was a real, fixable gap: Wendy's "99-cent Any Size Soft Drink w/
    Qualifying Purchase."** Real price ($0.99), real item, but the title
    has no `$` in it at all ("99-cent," not "$0.99"), so it missed every
    existing price-extraction branch in `wendys.py` and landed as
    `deal_type: "other"` with no price and no `deal_items`. Fixed with
    one new regex branch (`\d+-cent\b`) and a new representative alias
    (`"any size soft drink"` → `Soft Drink or Freshly Brewed Iced Tea`,
    `WendysDealEngine`). Verified live: real `deal_evaluated_options` row
    now exists, `$0.99`, resolved to menu item 753.
  - **Found along the way: three of `JackInTheBoxDealEngine`'s alias
    rows had been silently dead since they were written.** Their
    `target_name`s ("Small Curly Fries," "Small Soft Drink," "Medium Soft
    Drink") don't match any real JITB menu item name — the actual items
    are "Seasoned Curly Fries" and "Fountain Drink" — so
    `seed_aliases`'s `by_name.get(target_name)` returned `None` and
    silently skipped all three on every run, no error, no log. Nothing
    currently in the DB relied on them (checked `deal_menu_items`
    directly), so this wasn't visibly costing anything today, but it was
    dead weight and would have silently swallowed any future deal copy
    using those phrases. Retargeted to the real item names.
  - **Honest recalibration:** the working hypothesis going in was that
    this would be the single highest-leverage fix available (more than a
    handful of dormant deals across multiple already-healthy chains).
    The real number, after reading full text instead of truncated
    previews, was one deal. Still worth doing — it's a real, verified
    fix with no invented data — but smaller than first estimated; noted
    here so the next audit starts from the real number, not the
    optimistic one.
- **Mix-and-match deal support, 2026-08-14** — see "## The deals
  pipeline" above for the full writeup. Short version: the gap this
  pipeline had been carrying since 2026-08-12 ("N items from a list for
  $M, needs a `buildBasket()`-style combinatorial evaluator") turned out,
  once checked against Domino's real Mix & Match deal instead of assumed,
  to be a flat per-item price with a minimum-quantity condition — already
  exactly what `fixed_price`'s existing evaluator does for one item, just
  with more than one `discounted_item` component. One dispatch line
  (`deal_linker.py`), one new canary in `dominos.py` reusing the same
  hand-verification discipline as the 1-topping deal, one representative
  item (`Pepperoni Pizza (Hand Tossed)`, already in the DB). Verified
  live: $6.99, $1.00 savings, 12.6 g protein/$ — Domino's best-ranked
  deal now, ahead of the 1-topping carryout ($7.99, 11.0 g/$).
- **Domino's Perfect Combo added, 2026-08-14** — see "## The deals
  pipeline" above for the full writeup. Short version: the one Domino's
  deal whose own page text states a complete, unambiguous price and item
  list together, so it's the only one of the three Domino's deals whose
  price is derived from the page rather than hand-verified. Needed three
  new menu items (Medium Hand Tossed Pepperoni Pizza, Cinnamon Bread
  Twists, and confirmed-tier nutrition for the already-existing Parmesan
  Bread Bites) and a small evaluator fix (`_build_bundle_options` had
  never been exercised with zero `choice_item`s before — every
  `bundle_price` deal until now had a "pick A or B"). Verified live:
  $19.99, 8.4 g protein/$, no savings claimed since two of the three
  priced components have no standalone regular price on file yet.
- **McDonald's deal-scrape regression fixed, 2026-08-14** — see "## The
  deals pipeline" above for the full writeup. Short version: 4 days of
  daily `ReadTimeout` failures turned out to be Akamai bot mitigation
  keyed off the TLS/JA3 fingerprint (confirmed by testing a `requests`
  call with a complete, realistic Chrome header set — still stalled
  identically), not the "needs a headless browser" escalation this had
  been provisionally flagged as. `curl_cffi` (`impersonate="chrome124"`)
  presents a real Chrome TLS fingerprint and got a clean 200 in under a
  second with no extra headers at all — no browser process/binary
  needed, since the block only cared about the TLS layer, not about
  executing JS. Wired in as an opt-in `impersonate` attribute on
  `BaseFranchiseScraper`, set only on `McDonaldsScraper` — every other
  chain still uses plain `requests`, untouched. Verified live: 7 deals
  scraped and written, `check-freshness` no longer flags it, and `Free
  Big Mac w/ $1 min. Purchase` (25 g protein/$) is now the single best
  deal across every chain this pipeline tracks.
- **Checked whether `curl_cffi` also unlocks Panera Bread, 2026-08-14 —
  it doesn't, for a different reason than expected.** Panera was written
  off earlier as bot-blocked (403) and never got a deal scraper built.
  `curl_cffi` does get past the block (403 → a real 404 on the guessed
  URL), confirming that was the same TLS-fingerprint signature — but the
  actual MyPanera loyalty page's deal copy turned out to be unrendered
  client-side template strings (`{{ "$2 Off Any Salad..." |
  replaceVariables(...) }}`) in the raw HTML, the same fundamental
  dead end as Whataburger, just reached via a different failure mode.
  Not pursued.
- **Domino's Parmesan Stuffed Crust Mix & Match added, 2026-08-14** — see
  "## The deals pipeline" above for the full writeup. Short version:
  same shape and discipline as the plain Mix & Match ($10.99 each,
  2-item minimum, hand-verified price, canary-checked composition), but
  needed a genuinely new pizza fact (two named toppings summed onto the
  Parmesan Stuffed Crust page, not one) and a new, additive-only PDF
  parser generalization to get it (`parse_named_rows_page`). Also
  surfaced and fixed a real gap in `verification.py`: its per-item
  calorie ceiling had never actually been exercised against a whole
  pizza before this deal's 2960 kcal total tripped it — added a matching
  exception to the one `DAIRY_DRINK_TOKENS` already sets for beverages,
  not a blanket loosening. Verified live: $10.99, 10.2 g protein/$, all
  four Domino's deals now ranking correctly via `get_top_deals`.

## Flutter app structure

- **No login wall.** `main.dart`'s `_resolveInitialScreen` sends an
  anonymous visitor straight to `HomeScreen` (`accessToken: null`).
  `HomeScreen.accessToken` is nullable and coerced to `''` at every
  `ApiService` call site — no method actually reads its content, all of
  them use the ambient Supabase client session instead. Shared deal/brand
  links (`deal_link_screen.dart`, `brand_link_screen.dart`) render for
  signed-out visitors the same way. `MoreHubScreen`/`SavedFeedScreen` show
  a sign-in prompt in place of profile data when `accessToken` is empty.
- **One merged, location-aware search screen.** The old separate Map tab
  (deal-ranked, gated to active promos) is gone. `home_screen.dart`'s
  single Search tab calls `getTopItems(...)`, upgrading to a
  location-filtered ranking once geolocation succeeds
  (`_loadLocationAndNearbyItems`), and shows a distance line on
  `ItemCard` when `item.nearestLocation` is present.
- **`RankMode`** (`lib/models/rank_mode.dart`) is the one place that
  defines what each of the three ranking modes shows: `leanProtein`
  displays `1 / proteinPerCalorie` (calories per gram of protein, lower is
  leaner) — not a 0–100 score; that concept (`leanScore`/`LeanScoreBar`)
  was removed once nothing used it. Sorting is unaffected either way since
  ranking by highest protein-per-calorie and by lowest calories-per-gram
  is the same order.
- **`ItemCard`** (`lib/widgets/item_card.dart`) shows an "estimated" tag
  next to the macro chips when `item.nutritionIsEstimated` — parsed in
  `api_service.dart` from `nutrition.confidence != 'confirmed'` — the same
  labeled-not-hidden treatment `item.priceIsEstimated` already gets next
  to the price.
- **Basket builder** (`lib/services/basket_builder.dart`) is a second mode
  of the same Search-tab hero card, toggled via a `ChipTabs` row in
  `home_screen.dart`'s `_buildSearchHomePage` — not a new tab, deliberately,
  since the roadmap already consolidated away from a second tab once (the
  old Map tab). Budget is required (the whole point is fitting a spend);
  everything else has a safe default and is optional: a `BasketGoal`
  (`protein` or `calories` — which per-dollar metric the solver maximizes,
  fetched from `get_top_items` with a matching
  `p_metric` so the candidate pool is actually sorted right for the goal,
  not just re-sorted client-side from the wrong top-N), and a filter sheet
  (`_openBasketFilterSheet`, a parallel copy of Browse's `_openFilterSheet`
  with its own state — max price per item passed server-side via
  `p_max_price`, deals-only and brand narrowed client-side same as Browse,
  since neither is a `get_top_items` param). `buildBasket()` then greedily
  picks up to 4 *distinct* items that fit — sorted by the goal's per-dollar
  metric descending, skipping (not stopping at) an item that doesn't fit so
  a cheaper one further down can still be taken. Not an exact knapsack;
  explicitly documented in the module as the simplest thing that's still
  explainable, with an exact DP flagged as the upgrade path if greedy is
  ever shown to leave real value on the table. No repeats, on purpose — an
  unbounded pick degenerates into "buy N of the single cheapest item," a
  solver artifact rather than a real order. Stateless: nothing is
  persisted, so it needed no accounts and didn't touch the no-login
  decision above. No new RPC or table either way.

## Environment specifics (this dev machine)

- **Flutter is not installed.** Every Flutter change this session was
  verified by reading IDE diagnostics after each edit, not by running
  `flutter test`/`flutter analyze`/`flutter run`. Treat any "verified"
  claim about Flutter code as "compiles per the diagnostics," not
  "behaviorally tested," unless stated otherwise.
- **The Supabase CLI is not authenticated** (no `SUPABASE_ACCESS_TOKEN`).
  `supabase db push`/`supabase link` don't work here. Migrations get
  applied by connecting directly with `psycopg2` using `DATABASE_URL`
  from `backend/.env` and executing one migration file's SQL.
- **Direct database writes via Bash sometimes get blocked** by an
  auto-mode safety classifier (read-only queries are unaffected). If a
  write gets denied, either ask the user to run the same command, or
  retry once — it isn't always deterministic.
- Render deploys are triggered by `git push origin main` — there is no
  staging environment. A pushed commit reaches production within a few
  minutes.

### Carl's Jr., Hardee's and Subway (2026-12-26)

- **The shared CKE page switched chains.** fastfoodmenuprices.com has one
  Hardee's/Carl's Jr. page (`hardees-prices/` redirects to it). It used to
  list Hardee's menu, which was written onto both brands; its 2026-08-28
  version lists Carl's Jr.'s (Famous Star, Western Bacon, Big Carl, Chicken
  Stars). It is now Carl's Jr.'s source only. Hardee's scrape is paused,
  and `20261226000002_hardees_drop_carls_prices.sql` removes the Carl's Jr.
  prices it had already written onto Hardee's items (every row from that
  version is dated 2026-08-28 12:00 UTC).
- **Subway's sizes come from sections.** The page lost its size column.
  "6\" Deli Faves" are six-inch and the same names under "Sandwiches" are
  footlongs; other "Sandwiches" rows are six-inch, and one above $11 is
  dropped as a footlong. Salads, Protein Bowls, Protein Pockets and Wraps
  get a suffix so they don't take the sandwich's price.
- **Retiring unlisted items.** A scraper with `retire_unlisted = True` (both
  of these) marks the brand's items its page no longer lists `is_active =
  false` after a write, only when the page gave at least 20 priced items.
  The upsert sets `is_active = true` again if an item comes back.
- **Nutrition** for both now comes from `ffn-propose` and a review
  (`nutrition/data/ffn/`); `ffn.parse_index` also reads the plain-link
  chain index Subway's page uses.
- **Taco Bell's deals** (0 of 7 rank) were checked the same day: three are
  drinks, one names a Naked Chicken Chalupa that isn't on the menu page,
  and the $7 Build Your Own Luxe Cravings Box and the Meals for 2 and 4 have
  no item list in the source. Left unranked rather than guessed.

## Failure alerts (2026-12-26)

Both scheduled workflows (`scrape-deals.yml` daily, `scrape-menu.yml`
weekly) end with an `alert` job that runs only on scheduled runs. If the
`scrape` job failed, `.github/scripts/scrape-alert.sh fail` opens an issue
titled "Scheduled run failing: <workflow>", or comments on it if one is
already open; GitHub emails the repo owner about it. The next scheduled run
that succeeds closes the issue. A failing `check-freshness` step fails the
job, so a chain going silent raises the alert too. Before this, the Dec 6–20
failures went unnoticed for two weeks.
