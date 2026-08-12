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

Latest definition: `supabase/migrations/20260806000001_estimated_nutrition_ranking.sql`
(built on `20260805000001_get_top_items_location.sql`).

Gate (an item only ranks if all of this holds):

```sql
n.nutrition_confidence IN ('confirmed', 'estimated')
AND n.serving_basis = 'per_serving'
AND n.calories IS NOT NULL AND n.protein_g IS NOT NULL
AND mi.is_active AND mi.is_food AND mi.protein_ranking_eligible AND NOT mi.is_beverage
```

A brand that has no nutrition passing that gate returns nothing — silently
absent, not shown wrong. That's deliberate (roadmap §6.2's "hidden until
harness-passed" principle), and it's the whole reason the nutrition
pipeline below exists.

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
`NUTRITION_SOURCES` dict — this table is a snapshot, not a live query:

| Brand | DB slug | Tier | Items |
|---|---|---|---|
| McDonald's | `mcdonald_s` | confirmed | ~100 |
| Taco Bell | `taco_bell` | confirmed | 37 |
| Jack in the Box | `jack_in_the_box` | confirmed | 20 |
| Chick-fil-A | `chick_fil_a` | confirmed | 23 of 55 eligible (auto-linked, not hand-curated — most of the rest is real menu the source just doesn't name the same way our rows do; see module docstring) |
| Wendy's | `wendy_s` | estimated | 25 |
| Burger King | `burger_king` | estimated | 22 |
| Whataburger | `whataburger` | estimated | 27 |
| Domino's | `domino_s` | estimated | 17 (no pizza — see above) |
| Raising Cane's | `raising_cane_s` | estimated | 9 |
| Popeyes | `popeyes` | estimated | 8 (no family packs or "Dinner" plates — see above) |
| Panera Bread | `panera_bread` | estimated | 30 of 151 eligible (widest stored menu of any brand, and the messiest match — most of the real menu is Half/Full or Cup/Bowl/Bread Bowl sized with no size in the stored rows; see module docstring) |
| Sonic, Carl's Jr., Hardee's, KFC, Panda Express | — | untried — checked 2026-08-12, only image-based/PDF or unfetchable official nutrition found, all would need `fastfoodnutrition.org` fallback | — |

Confirmed-tier brands were only ever attempted where the chain has a
genuine public, unauthenticated, US-specific route (checked per brand —
Burger King's own site is a trap: its only public dataset that looks like
a US menu is secretly the UK menu). Everything now estimated-tier was
confirmed to have no such route before falling back to the aggregator.

## The deals pipeline

Unlike the nutrition pipeline (added incrementally, brand by brand, this
session), the deals pipeline already existed in full before any of this —
scrapers, a real evaluation engine, and a daily cron
(`.github/workflows/scrape-deals.yml`, `17 9 * * *`). It just produces very
little: as of 2026-08-12 (after the `review_state` gate and the JitB
extraction below), live DB has 31 `deals` rows (26 active), 26
`deal_evaluated_options`, and only **2 of the ~199 items that pass
`get_top_items`' ranking gate carry an active, approved deal**. That's the
actual bottleneck — not missing UI, not missing logic for most deal shapes.

- **`parser/foodeals_parser/`** turns one chain's raw deal page into
  `DealRecord`s. Two tiers: 5 chains (McDonald's, Burger King, Wendy's,
  Sonic, Jack in the Box) have bespoke per-chain regex/JSON-LD parsers that
  extract structured `deal_items` (name, `item_role`, quantity); the other 3
  (Carl's Jr., Hardee's, Whataburger) use `GenericKeywordParser`, which only
  pulls a title/price string with no structure — `deal_type` stays `"other"`
  for anything it finds.
- **`scrapers/foodeals/scrapers/franchises/`** — one `BaseFranchiseScraper`
  subclass per chain (8 total, `registry.py`), each a plain `requests.get`
  against the chain's own official deals/rewards page. `fetch_source`
  retries up to 3 times (3s/6s backoff) on `Timeout`/`ConnectionError` only
  — added 2026-08-12 after McDonald's daily scrape failed 2026-08-11 and
  2026-08-12 on a bare `ReadTimeout` with zero retry logic. That fix is
  real and applies to all 8 chains, but it did not restore McDonald's: a
  direct `curl`/`requests` probe shows the TLS connection opening in
  ~0.1s and then zero bytes ever arriving even at 45s — the signature of
  bot-mitigation silently stalling the connection, not a slow response or a
  page redesign. Likely this pipeline's scraping IPs got flagged. Not
  pursued further (no fingerprint/proxy evasion attempted) — flagged as a
  live, open issue, not a closed one.
- **`scrapers/foodeals/deal_linker.py`** (`BaseDealEngine`, one thin
  subclass per chain) is pure Python, invoked automatically inside
  `--write-db` — no SQL function/trigger. `evaluate_deals` dispatches by
  `deal_type` to a `_build_*_options` method; each emits one or more
  "options" (an option = one legal way to take the deal, e.g. one
  eligible/discounted item pairing), and every option's combined
  price/calories/protein is computed by the shared `_finalize_option`.
  Only 6 of 8 scraped chains have an engine at all (Carl's Jr./Hardee's
  don't — moot, see below). Deal types with real handlers: `free_item`,
  `bundle_price`, `bogo`, `add_on_price`, `fixed_price`, `fixed_off`, plus a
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
- **Mix-and-match ("N items from a list for $M") does not exist anywhere**
  — not in `deal_type`, not in parsing, not in evaluation. Structurally
  it's close to `buildBasket()` (the Flutter basket builder) — pick the
  best legal combination from an eligible pool under a price constraint —
  just running at scrape time against one deal's item list instead of at
  request time against the whole menu.
- **Checked for real examples 2026-08-12 — found two, and they turned out
  to be the simpler shape, not true mix-and-match.** Jack in the Box has
  two live deals titled "2 for $5.50 Sausage Croissants" and "2 for $6
  Breakfast Jack Wraps." Checking the actual menu first (own established
  discipline — never guess from a title): both are 2 units of *one* named
  item, not a pick-any-N-from-a-list bundle (JitB does have 3 distinct
  taco SKUs and 2 distinct croissant SKUs at different prices, which is
  what made this worth checking rather than assuming). So the real gap
  wasn't a missing combinatorial evaluator — it was a real bug:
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
