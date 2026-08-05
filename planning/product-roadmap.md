# Eatry — Product and Data Roadmap

Written 2026-08-03, after the redesign landed. Companion to
`design-implementation-plan.md`, which covered how the app looks. This one is
about whether it works.

Everything in §1 is measured, not estimated — read-only queries against the live
Supabase database on 2026-08-03, plus the checked-in scraper output.

**Status 2026-08-04 (fifth pass).** Phase 0 is **applied in full**. Phase
1.1 is done for **three brands, end to end** — McDonald's (100 items), Taco
Bell (37) and Jack in the Box (20), all per serving, all passing
`foodeals.cli audit`. **Phase 2.1 is applied**: `get_top_items` ranks 69 real
items and refuses to serve any brand that has not passed the harness. §1.4
has been revised twice: implementing the fix proved the nutrition problem was
worse than this document first described, and applying it proved parts of the
description were themselves out of date. Progress is marked per step in §4.

**The bottleneck has moved from nutrition to price.** With a real ranking on
screen it is obvious that the numerator is now sound and the denominator is
not: the top ten by protein per dollar are all one brand, on four-month-old
third-party prices that carry no provenance in the database at all. §1.5 is
escalated and **step 1.4 is the next piece of work**, ahead of adding brands.

**The five-brand scope in §6.2 did not survive contact.** §2.2 assumed chain
nutrition is public because the FDA requires chains to publish it. It does not
follow. Having now probed all five: three are done, **Wendy's publishes
nothing to the open web, and Burger King's only public data is the UK menu
under a dataset named for the US** (§2.5). Phase 1.1 closes at three brands,
and §6.2 is restated against what exists rather than what was assumed.

Wendy's is **skipped**, decided 2026-08-04: hidden and blocked until either a
route appears or someone transcribes it from the chain's own disclosure.

Direction was settled on 2026-08-04 — see §6, which now records the answers
rather than the questions.

---

## 1. Where the project actually is

### 1.1 The site is online, and nearly empty

| | |
| --- | --- |
| Deployed | `eatry-web.onrender.com`, serving, title "Eatry" |
| Deals in the database | **24** (21 active), across 4 brands |
| Deals that can actually be ranked | **7** |
| Deals last written | **2026-04-30** — three months ago |
| Scheduled jobs anywhere in the repo | **none** |
| Registered profiles / saves / claims | 6 / 2 / 1 |

The app's entire "Best Deals Today" list is seven rows, and they were last
refreshed in April. There is no cron, no GitHub Actions workflow, no Render
worker: the scrapers run when someone types a command on one laptop. The local
`scrapers/data/normalized/` files are dated 2026-07-08 and were never written to
the database, which is the failure mode in miniature.

### 1.2 The deals that are there are not deals

These are the current top results by protein-per-dollar — what a visitor sees
first:

```
sonic_drive_in  "ORDER DELIVERY TODAY!"   3x Jr. Double Cheeseburger + 1x Chicken Strip Sandwich + 2x Mozzarella Sticks   $10.04
sonic_drive_in  "ORDER DELIVERY TODAY!"   3x Jr. Double Cheeseburger + 2x Chicken Strip Sandwich + 2x Mozzarella Sticks   $11.53
wendy_s         "$3 Off $20+ Purchase"    3x Double Stack + 2x Cheeseburger + 2x Grilled Chicken Wrap                     $18.23
```

Five of the top eight are the same Sonic delivery promo with different invented
baskets. `deal_linker.py` is generating combinations of menu items that satisfy
a promo's terms and calling each one a "deal". Nobody is ordering three Jr.
Double Cheeseburgers and two orders of mozzarella sticks. The ranking is real
arithmetic over a fabricated premise.

The underlying reason is a shape mismatch. The ranking needs `(item, price,
protein)`. Chain promos are mostly `$3 off $20+`, `free item with purchase`,
`$4 Meal Deals: Breakfast` — a discount on an unspecified basket. Of the five
McDonald's deals scraped, one is "Wanna save $$? Do it with McValue".

### 1.3 One scraper has been pulling the wrong country for months

`scrapers/data/normalized/burger_king/latest.json` holds 37 deals. Every one is
from **burgerking.com.my** — Burger King Malaysia — and every one is a bare
coupon code:

```
title: "Coupon UD38"   deal_type: coupon_image   price: none   items: none
```

No item, no price, no nutrition, wrong country. It is the largest single deal
file in the repo and contributes nothing. Nothing caught this because nothing
checks.

### 1.4 The menu data is 116× bigger — and currently wrong

| | |
| --- | --- |
| Brands with menu data | **16** |
| Menu items | **1,124** |
| Items with nutrition | **863** |
| Items with **both** nutrition and a price | **815** |
| Brand locations (all geocoded) | 1,024 |

815 priced, nutritionally-described items versus 7 rankable deals. The asset
this project has been building is the menu, not the deals — and the app has
never shown it.

But it cannot be shown yet, because it is not correct. Ranking the menu items
that exist today by protein per dollar returns:

```
mcdonald_s   Creamy Ranch Sauce      $0.30   11.5g protein   38.3 g/$
mcdonald_s   Mayonnaise Packet       $0.30   11.1g protein   37.0 g/$
wendy_s      Hot Coffee              $0.99   16.5g protein   16.7 g/$
burger_king  Smooth Roast Coffee     $1.00   14.6g protein   14.6 g/$
```

Three bugs, not two. The third was found on 2026-08-04 while fixing the first
two, and it is the one that matters.

**All three are now fixed for McDonald's** — the same list, re-run after
Phase 1.1 landed:

```
mcdonald_s   Double Cheeseburger     $4.39   25g protein    5.7 g/$
mcdonald_s   McDouble                $3.89   22g protein    5.7 g/$
mcdonald_s   Double Quarter Pounder  $9.79   48g protein    4.9 g/$
mcdonald_s   Cheeseburger            $3.69   15g protein    4.1 g/$
```

Note the scale: the old figures were 38 g/$, the new ones 5.7. Both the
numerator and the item are different now. Nothing about the old list was
salvageable. Fifteen brands still read like the first list.

**1. `item_kind` is wrong at scale.** "Country-Fried Steak Biscuit", "Philly
Steak Pizza", "Steak, Egg & Cheese Bagel" and "Steak & Egg Burrito" are all
classified `beverage`. Sonic's "Ocean Water" is `unknown` and flagged
`protein_ranking_eligible = true`.

The cause is substring matching with no word boundary. `"tea" in "country-fried
steak biscuit"` is true, because *steak* contains *tea*. Every misclassified
beverage in the database contains the word steak. The same bug had `"bar"`
matching *barbecue*, `"egg"` matching *veggie*, `"meal"` matching *oatmeal* and
`"pie"` matching *pieces*. Fixed in `scrapers/foodeals/classification.py`;
running the corrected classifier over the live data changes 462 of 1,124 items.

**2. Nutrition is fanned out across unrelated items.** Sixteen McDonald's items
share the exact tuple `(13.49g protein, 270 cal)` — including Ketchup Packet,
Creamy Ranch Sauce, and McCafé Premium Roast Coffee. Eleven Domino's items share
`(12.30, 298)`, Coke Zero among them. Ten Wendy's items share `(16.50, 326)`.
One USDA lookup result is being applied to many items.

**3. Every nutrition value is per 100 g, while every price is per item.**

    Big Mac,     stored  257 kcal  11.8 g   published  580 kcal  25.0 g
    Whopper,     stored  226 kcal  11.3 g   published  657 kcal  31.0 g
    Quarter Pdr, stored  258 kcal  14.6 g   published  520 kcal  30.0 g

The stored figures are the per-100 g ones. Only 5 of 863 items exceed 700 kcal;
a real fast-food menu is full of them. 11 of the 16 brands fail this check.

This is worse than bugs 1 and 2 because it is not a subset — it is every row,
and it cannot be repaired in place: 522 of 863 rows carry no serving weight, so
there is nothing to multiply by. **Every protein-per-dollar number the product
has ever shown, deals included, divides a per-100 g numerator by a per-item
denominator.** It failed silently for months because per-100 g values look
perfectly reasonable in isolation.

The root cause of 2 and 3 is the enrichment strategy: chain menu items are
fuzzy-matched against **USDA FoodData Central**, a database of generic foods
reported per 100 g. It is being asked to tell us the protein in a Big Mac, and
it answers with whatever generic entry scores highest, in the wrong unit. That
was never going to work, and it is not necessary — see §2.2.

### 1.5 Prices are national averages, three months old

All 3,234 price observations are `price_kind = 'base_menu'`,
`is_estimated = true`, scraped from **fastfoodmenuprices.com**, observed between
2026-04-13 and 2026-04-30. There is not one location-specific price in the
database.

The README's pitch is "the best deals in your local area". The map screen shows
restaurants near you. The price driving every ranking is a national average from
a third-party aggregator, four months stale. That gap is a promise the product
is not currently keeping.

**Escalated 2026-08-04, once Phase 2.1 made the ranking real.** Nutrition is
now the trustworthy half and price is the weak one, and price decides the home
screen. Ranked by protein per dollar, the top **ten of ten** items are Jack in
the Box:

```
 1. Jack in the Box  Sausage Croissant         $3.29   12.2 g/$
 2. Jack in the Box  Jr. Bacon Cheeseburger    $1.49   12.1 g/$
 3. Jack in the Box  Chicken Sandwich          $1.29   11.6 g/$
...
14. McDonald's       McDouble                  $3.89    5.7 g/$
```

The protein figures are right — they came off Jack in the Box's own PDF and
reconcile against Atwater. What creates the gap is the denominator: the
aggregator's Jack in the Box page reads like a value-menu list ($1.29 for a
chicken sandwich, $0.99 for two tacos, average item $3.31) while its
McDonald's page reads like full menu pricing (average item $5.94). Nothing in
SQL can distinguish "genuinely cheaper" from "cheaper page", and inventing a
per-brand correction would be the basket optimiser's mistake in a new place.

Two consequences, both now blocking rather than theoretical:

- **Step 1.4 is the next real piece of work**, ahead of more nutrition brands.
  Price observations carry `source_document_id IS NULL` — the aggregator is
  named in this document and nowhere in the data — so nothing can be traced,
  re-fetched, or aged out by machine.
- **Ranking by lean score is the honest default for now.** It divides protein
  by calories, so the stale denominator drops out entirely, and it returns a
  mix of brands (5 Jack in the Box, 5 McDonald's in the top ten) instead of
  one brand's price list.

### 1.6 Two systems nobody uses

**The FastAPI backend.** `backend/api.py`, `apiv2.py` and `social.py` are ~90KB
of application code with a test suite. The Flutter app calls Supabase RPCs and
one edge function directly — it never touches FastAPI. It is a parallel
implementation of the same product, kept compiling and never run.

**The social layer.** `friendships`, `feed_events`, `claimed_deals`, the friends
management screens, the activity feed: 6 profiles, 2 saved deals, 1 claim. On a
web app with no install prompt and no push notifications, a friend graph has no
mechanism to bootstrap.

### 1.7 The site is invisible to anything that isn't a browser

Fetching `eatry-web.onrender.com` as a crawler returns a title and an empty
body. Flutter web renders into a canvas: there is no text in the HTML. Every
shared link is a blank preview, and no search engine can index a single deal.
For an app whose main growth channel is a shared URL, this is a structural
problem, not a polish item.

---

## 2. Are scrapers the right approach?

**Yes — but you are scraping the wrong thing, in the wrong order, with no
verification.** Three changes, not an abandonment.

### 2.1 Rank the menu. Treat deals as a modifier.

Today the product is "here are the promos, ranked". That corpus is 7 items,
three months stale, structurally hard to keep fresh, and legally grey to
collect.

The product should be **"here is what to order for the most protein per dollar
at every chain near you"** — 815 items today, ~1,100 once nutrition is filled
in. That question is answerable with data already in the database, it does not
expire weekly, and it is the question the README actually asks.

A deal then becomes what it should always have been: a *modifier* on a known
item. "The McChicken is 10.2 g/$ — and it's $1 this week, making it 20.4 g/$."
That only works if the item ranking exists underneath it, which is why this
comes first.

This also fixes search. `rerankDealsForSearch` is a reasonable scoring function
run over a corpus of seven rows, which is why nothing matches "whopper". A
thousand items is a corpus worth searching. (`search_aliases` has 0 rows — the
table was created and never populated.)

### 2.2 Get nutrition from the chains, not from USDA

US chains with 20+ locations are **required by the FDA menu labeling rule** to
publish calories and full nutrition for standard menu items. That makes chain
nutrition:

- authoritative — it is the operator's own number for their own product;
- ~~public — no login, no app;~~ **overstated — see below;**
- stable — legally mandated, so it does not disappear in a redesign;
- exactly aligned to menu item identity — no fuzzy matching, ever.

**Correction, 2026-08-04.** "Public" was wishful. The rule (21 CFR 101.11)
requires calories on the menu board and full nutrition *available on request
in the restaurant*. It says nothing about a scrapable web route. That it was
true for McDonald's does not make it a property of the rule, and building the
five-brand plan on it was building on an assumption nobody had tested. It
holds for two of the five so far and fails for one — §2.5.

USDA FoodData Central is the wrong tool. It is a generic-foods database, and
using it forces a name-matching step that is the direct cause of §1.4. Replacing
the enrichment source removes the entire class of bug rather than patching it.

Keep `usda_client.py` only as a labelled fallback for items a chain does not
publish, and mark those rows `is_estimated`.

**Confirmed in practice, 2026-08-04.** McDonald's route is public and
unauthenticated: `full-menu.html` lists product pages, each page carries
`data-product-id`, and `/dnaapp/itemDetails` returns the item. The payload
settles §1.4's third bug in one line, because it labels both bases itself:

```json
{"nutrient_name_id": "protein", "value": "25",
 "hundred_g_per_product": "11.5", "uom": "g"}
```

The database stored `11.5`. The correct answer was sitting next to it the whole
time. Built as `scrapers/foodeals/nutrition/`, where `NutritionFact.basis` makes
the unit explicit and only `per_serving` is rankable; `to_per_serving()` refuses
to convert without a serving weight rather than guessing, since a wrong weight
is how this bug returns.

Live over six items: Big Mac 580/25, Egg McMuffin 310/17, McNuggets 4pc 170/9,
and Iced Coffee 150 kcal / **1 g** protein — against the 13.49 g the old
pipeline had on coffee.

One thing that was nearly missed: `full-menu.html` lists 71 products, and the
fourteen category pages it links to bring the union to **115**. The 44 it
omits are almost entirely drinks and McCafé — which is exactly where the old
data was worst, since those are the rows carrying 13.49 g of protein on a
black coffee. Reading the full-menu page alone would have re-sourced the
burgers, left the coffee wrong, and looked like it had worked.

### 2.3 Add the missing layer: verification

There is no point in the pipeline where anything asks "is this plausible?" Add
it, and it catches all three of §1.2, §1.3 and §1.4 automatically:

- a beverage cannot have 16 g of protein;
- 16 items cannot share one nutrition tuple;
- a US chain's deals cannot come from a `.com.my` domain;
- a scrape returning 0 deals for a chain that had 9 last week is a failure, not
  an empty result.

**It earned its keep on the second brand, 2026-08-04.** Taco Bell's own
product pages link four unrelated products — Fajita Veggies, Crispy Chicken
Strips 4pk, an avocado ranch burrito and an avocado ranch soft taco — to the
*same* nutrition label:

```
Soft Taco                               page 183.1 kcal   label 183.1  "Soft Taco - Beef"
Avocado Ranch Crispy Chicken Burrito    page   0.0 kcal   label 183.1  "Soft Taco - Beef"
Crispy Chicken Strips 4pk               page   0.0 kcal   label 183.1  "Soft Taco - Beef"
Fajita Veggies                          page   0.0 kcal   label 183.1  "Soft Taco - Beef"
```

That is §1.4's bug #2 — one nutrition record sprayed across everything —
arriving from a completely different source than the one that caused it, and
this time it is the chain's own site doing it. Eleven items were refused in
all. Without the check they would have been written, and they would have
looked entirely reasonable: 183 kcal and 9 g of protein is a perfectly
plausible thing for a taco to be.

The check that caught it is not a plausibility rule. It is a **second
opinion**: the label is fetched from a vendor by id, so it is compared
against the calorie figure Taco Bell prints on the same page for the same
product. One source cannot check itself. That is the general lesson — USDA
was never contradicted by anything either.

### 2.4 Alternatives considered

| Option | Verdict |
| --- | --- |
| **Official chain APIs** | Do not exist publicly. Deals live behind app auth. Not available at this scale. |
| **Delivery platform APIs** (DoorDash, Uber Eats) | Merchant-gated. You would need to be a restaurant. Not available. |
| **Licensed coupon feeds** | Cost money, and carry the same defect: offer text with no item, price or nutrition. Buys the weak half of the data. |
| **LLM extraction instead of per-chain parsers** | **Worth adopting.** `parser/` is ~60KB of hand-written CSS selectors across 6 chains, and `menu_scrapers/` another ~180KB across 16. Selectors break silently on redesign. Fetch the page, extract against a fixed schema, validate the result. Fewer files, survives redesigns, and the validator in §2.3 is what makes it safe. |
| **Crowdsourced prices** | **Worth adopting later, for prices only.** Price is the one datum that is genuinely local and genuinely stale, and a web app can collect a correction in one tap with no install. Needs users first — Phase 5. |
| **Manual curation of the top of the ranking** | **Worth adopting now.** You do not need 1,124 correct items. You need the ~30 highest-ranked items per brand to be right, because that is all anyone sees. That is ~500 rows: one focused day of work, and the product becomes trustworthy immediately. |

### 2.5 Not every chain publishes on the open web

Each of the five brands needs its own source, and they are not equally
available. What the probing found on 2026-08-04:

| Brand | Route | Verdict |
| --- | --- | --- |
| **McDonald's** | `/dnaapp/itemDetails`, public JSON, both bases labelled | ✅ done — 100 items |
| **Taco Bell** | `__NEXT_DATA__` on every product page → a linked Nutritionix label | ✅ done — 37 items |
| **Wendy's** | none | ⛔ **blocked** |
| **Burger King** | RBI Sanity datasets exist and are public — but none is a US menu | ⛔ **blocked** |
| **Jack in the Box** | its own API serves the nutrition sheet as a **PDF** | ✅ done — 20 items |

**So three of five are done and two are blocked, for good.** Phase 1.1's
scope is three brands: McDonald's, Taco Bell, Jack in the Box.

**Jack in the Box** is the most literal reading of "the chain publishes
this" in the whole project — it serves the table as a PDF from its own API,
titled *2026 NUTRITION FACTS*, with no credential:

```
GET api.jackintheboxdigital.com/digital-account/menu-experience-api/v1/pdf/nutrition
```

The one header it wants, `x-jitb-platform: web`, is what the website itself
sends — a client label, not a key. The sibling menu endpoint needs a
restaurant id and the store locator that would supply one is not reachable
publicly, so the PDF is both the easier route and the better one: it is the
document the FDA rule is actually about, it covers the menu at once, and it
does not vary by store.

Reading it is the work. One sheet, two column blocks, headers rotated 90°.
Text extraction returns numbers with no idea which column they came from,
and a row with one blank cell shifts every value after it — so "the last
number" is a burger's sugars as often as its protein. Numbers are placed by
**x position**, and the thirteen column centres are *learned* from the rows
that happen to be complete rather than hardcoded, so a redesign moves the
centres instead of corrupting the values.

**This is the only source that can check itself.** Calories and the macros
are separate columns of the same row, so 4·protein + 4·carbs + 9·fat
reconciles them; if a column snap lands one place out, the arithmetic stops
working. It rejected five rows on the live sheet, including a *Crispy
Chicken Strips (3 pc.)* reading 70 kcal against 33 g of protein. A row
missing its calorie cell is refused too — without calories there is nothing
to check the protein against.

**Its linkage is poor, and that is the honest answer.** 146 items read, 20
written. Our menu stores one row per *product*; the sheet has one per
*size*:

```
stored                   published
french_fries        <-   French Fries (Kid's | Small | Medium | Large)
chicken_nuggets     <-   Chicken Nuggets (4 pc. | 8 pc.)
crispy_chicken_strips <- Crispy Chicken Strips (2 | 3 | 5 pc.)
```

Twelve stored items are claimed by several published rows, and the linker
refuses all of them, because choosing one means deciding which size the
April price was for. Migration `20260804000003` adds the five aliases where
the sheet has exactly one candidate. **Two more were dropped after checking
the sheet rather than the name**: `2_tacos` has both "Tacos, Regular (2
Tacos)" at 340 kcal and "Two Tacos" at 350 on it, and `french_fries` would
have been aliased to "Value French Fries" purely because that row happens
not to carry a size word.

**Burger King: a false positive, caught by reading the data.** `bk.com` is a
React Native Web shell that renders client-side and returns the same 3.4 KB
of HTML for every path including invented ones, so it has no 404s. Its parent
(Restaurant Brands International) does publish menus from **public, read-only
Sanity datasets**, and one is named for the US:

```
https://czqk28jt.api.sanity.io/v1/data/query/prod_bk_us
```

82 items, every one with full macros and a weight. It looked finished. Then
the item names:

```
UK Kids Toys · Chicken Royale · Vegan Royale · Semi-skimmed Milk
Capri Sun Blackcurrant & Apple · Chilli Cheese Bites · 6 / 9 / 20 Nuggets
```

No Impossible Whopper. No Croissan'wich. No Rodeo. "Semi-skimmed", "Chilli",
blackcurrant, and a `salt` field in grams next to sodium in milligrams —
which is a European labelling convention. **The dataset named `prod_bk_us`
contains the Burger King UK menu.**

That is §1.3 exactly: Burger King, wrong country, plausible-looking data.
And nothing automated would have caught it — the domain is `sanity.io`, the
dataset name says `_us`, the macros are internally consistent, and a Whopper
at 601 kcal is entirely believable. What caught it was reading eighty item
names.

The sibling dataset `prod_bk_gb` is worse, not better: 1,793 items mixing US
(`Impossible Whopper`, `Croissan'wich`, `Rodeo King`) with UK (`Chicken
Royale`, `Chilli Cheese Bites`), plus development records —
`TEST Chilli Jam & Bacon Double Whopper`, `Impossible Whopper Non-Broiler`,
`Loaded Croissanwich - BHS`. Choosing the real US menu out of that is
guessing, which is the one thing this pipeline may not do.

`bk.com`'s own bundle is 2.1 MB with **zero** literal URLs in it, so the API
it really calls is assembled at runtime and was not recoverable by reading
the source.

There was also a genuine trap inside the data, worth recording for whenever
a real BK source is found, because it is the same shape as everything else
here — the wrong field looks fine:

```
                     nutrition            nutritionWithModifiers
WHOPPER              476.5 kcal  29.9 g   601.5 kcal  30.7 g   287 g
Double WHOPPER       319.5 kcal   6.9 g   840.4 kcal  51.6 g   372 g
```

`nutrition` is the unassembled base — 6.9 g of protein for a Double Whopper
is the patty alone. `nutritionWithModifiers` is the product as sold. Both
fields are *internally* consistent under an Atwater check (4·protein +
4·carbs + 9·fat versus calories; median error 2.9% for both), so an energy
rule would not separate them either.

**Jack in the Box** is a Next.js app whose data comes from
`api.jackintheboxdigital.com/digital-account/menu-experience-api/v2/menu/`.
That endpoint answers unauthenticated — it returns a structured **404**, not
a 401 — so it wants a path parameter (a store or menu id) rather than a
credential. Worth finishing; not blocked.

**Searching for a nutrition PDF was a dead end for all three,** and worth
recording because the search results looked authoritative and were not.
`company.bk.com/pdfs/nutrition.pdf` does not resolve. Both Jack in the Box
asset hosts fail TLS with a hostname mismatch. Every Wendy's "official PDF"
result is Scribd or an SEO menu-price site. This document's own §1.3 is about
trusting a source nobody checked; a search engine's summary of a PDF is not
evidence the PDF exists.

Taco Bell is a weaker source than McDonald's in two ways worth naming. It
does not host its own panel — it links to `nutritionix.com` by item id, so
there is a vendor in the path. And its published menu has moved on further
than ours: of 168 products it lists, 40 are items our April menu scrape has
never heard of (the whole Cantina Chicken line, Breakfast Crunchwraps, Nacho
Fries), so they have nowhere to land. The 37 that do land are the core menu —
Crunchwrap Supreme, Crunchy Taco, Nachos BellGrande, Doritos Locos Tacos,
Mexican Pizza, Bean Burrito — which is what a value ranking is made of.

**Wendy's has no public US nutrition.** In order:

- `wendys.com/nutrition`, `/menu`, `/en-us/nutrition` — all 404.
- `wendys.com/nutrition-allergens` — the only nutrition page in the sitemap.
  It contains **zero** nutrition values and links out to the ordering app.
- `order.wendys.com` renders from `api.app.prd.wendys.digital`, whose
  `/menu` returns **401**. The server-rendered pages carry the *labels*
  ("Protein", "Total Fat") and none of the numbers.
- No nutrition PDF anywhere in the sitemap.
- The one open nutrition page is `wendys.com/en-gb/nutrition` — **the UK
  site** — and it too renders its values client-side.

Two ways past that, and both are refused:

1. **Authenticate against the ordering API.** That is the "behind app auth"
   case §2.4 already ruled out, and it is a different kind of access than
   reading a public page.
2. **Use the UK data.** This is §1.3 verbatim — a scraper quietly serving one
   country's numbers to another. It took months to notice with Burger King
   Malaysia, and it would be worse here: UK portions differ, so the figures
   would be wrong in a way that looks entirely plausible. `verification.py`
   already rejects foreign domains for deals; doing this for nutrition would
   be walking around a rule this project wrote for itself.

So Wendy's is **deferred, not skipped**, and the honest options are: leave it
on the estimated-nutrition list and hidden from ranking (§6.2 already says
un-verified brands stay hidden); transcribe its top ~30 items by hand under
§2.4's manual curation; or find a disclosure route not yet tried. Recorded as
open decision §8.

Ordering changed as a result: **Taco Bell was done second**, because it has a
route and Wendy's does not.

---

## 3. What changes because this is a web app

The README calls this a "mobile app". The thing that is deployed is a website,
and the two want different features.

**Stop investing in:** the friend graph, the activity feed, deal alerts, claimed
meal sharing. All of it assumes install, push, and a contact list. On the web it
has 1 claim and 2 saves after months. It is the largest body of code with the
least return.

**Start investing in what only the web can do:**

- **No-login browsing.** Right now a visitor hits onboarding before seeing a
  single deal. On the web, the value has to be visible before the signup wall,
  or the visitor leaves. This is the single highest-leverage change in the list.
- **Linkable, indexable pages.** "Highest protein per dollar at McDonald's" is a
  page people search for. Today it cannot be crawled (§1.7) and does not exist.
- **Share previews.** A shared deal link should show the deal, not a blank card.
- **Comparison.** Side-by-side across chains is natural on a wide screen and
  cramped on a phone. The desktop layout already built has room for it.

---

## 4. The plan

Six phases. Each ends in a state you could show someone.

### Phase 0 — Stop showing wrong numbers — **built; one step awaiting apply**

The site is live and currently ranks a mayonnaise packet above a chicken
sandwich. Nothing else matters until that stops.

| Step | Status | Detail |
| --- | --- | --- |
| 0.1 | ✅ **applied** | Classification rewritten in `scrapers/foodeals/classification.py` on whole-token matching, with tests over the real bad rows. 462 of 1,124 items changed; 63 left the protein ranking. `audit` now reports zero pending reclassifications, and no item whose name contains *steak* is a beverage any more. |
| 0.2 | ✅ **applied** | Implausible nutrition rows nulled by `audit-fix --apply`. Nine rows, not the 51 first estimated: applying 0.1 first changed what `item_kind` each row had, and most of the 51 stopped tripping the rule once they were classified correctly. Covered by rules in `verification.py`, not a one-off script. |
| 0.3 | ✅ **applied** | Basket generator capped at 2 distinct items / 3 units, and `get_top_deals` now excludes `evaluation_method = 'basket_optimization'` (migration `20260804000001`). The invented Wendy's basket is gone from #1 on the live site. |
| 0.4 | ✅ **applied** | Burger King Malaysia source and its 37 snapshots deleted. `verification.check_deal_source` rejects non-US domains so it cannot return by accident. |
| 0.5 | ⛔ deferred | Deliberate: the decision on 2026-08-04 was to keep the "near you" framing and fix pricing properly in Phase 5, rather than relabel now. See §6.4. |

The commands, dry-run by default:

```
python3 -m foodeals.cli audit          # read-only report
python3 -m foodeals.cli audit-fix      # dry run, prints the SQL
python3 -m foodeals.cli audit-fix --apply
```

A snapshot of every affected row is written to `.phase0-restore-point.json`
before anything changes. That was described here before it was true — the
code did not write the file until 2026-08-04. It does now.

**Done when:** the top 20 by every ranking mode are items a person could
plausibly order, at plausible numbers. The freshness half of the original
criterion moved to Phase 5 with 0.5. **Met**, with the caveat that "plausible
numbers" only holds for a brand once Phase 1.1 has reached it.

### Phase 1 — Make the data true — **in progress**

Note the re-ordering: §1.4's third bug makes this phase blocking rather than
merely improving. Until a brand's nutrition is re-sourced per serving, *no*
ranking of that brand is correct, including the deal ranking that ships today.

| Step | Status | Detail |
| --- | --- | --- |
| 1.1 | ✅ **done, at three brands not five** | `scrapers/foodeals/nutrition/` — sources, linker, writer, CLI. McDonald's **100 items**, Taco Bell **37**, Jack in the Box **20**, all per serving. Wendy's and Burger King are blocked for lack of any public *US* nutrition (§2.5), so the five-brand scope closes at three. |
| 1.2 | ✅ done | `scrapers/foodeals/verification.py` — plausibility rules, fan-out detection, per-100 g detection, domain allowlist, source-yield deltas. `foodeals.cli audit` runs it over the live database read-only and exits non-zero on error. |
| 1.3 | ⬜ not started | Manually verify the top ~30 items per brand (§2.4). Start with the four rows 0.2 caught for the wrong reason — see below. |
| 1.4 | ✅ **applied** | Record price provenance: source, observed date, national-average vs location-specific. Moved ahead of 1.3/1.5 on 2026-08-04 — see §1.5. |
| 1.5 | ⬜ not started | Backfill or mark ineligible the items with no nutrition. |

**A classifier miss that 1.3 needs to fix, found while applying 0.2.** Of the
nine rows nulled, five were genuinely implausible ("Water" at Panera with
10.4 g of protein, Sonic's "Ocean Water" with 16.6 g). The other four were
correctly-shaped nutrition on a *misclassified* item:

    Biscuit & Gravy                       -> sauce   (three brands)
    French Toast Sticks with Syrup        -> sauce
    Kid's Peanut Butter & Jelly Sandwich  -> sauce
    Espresso Chip Bar                     -> beverage

This is the §1.4 bug's cousin: whole-token matching fixed *steak* containing
*tea*, but nothing decides which token is the **head noun**, so a condiment
word anywhere in a dish's name wins. Nulling them lost nothing — every one of
those brands is still per-100 g — but the classification is still wrong, and
it will actively block correct data later: when Phase 1.1 reaches those
brands, `verify_links` will reject the chain's own figure on the grounds that
a sauce cannot have 6 g of protein.

The obvious fix — let an entree noun outrank a sauce noun — regresses "Big
Mac Sauce" into an entree, so it needs its own care rather than a quick
patch.

**How 1.1 actually lands, for the four brands still to do.** One command,
dry-run by default:

```
python3 -m foodeals.cli nutrition --chain mcdonalds --verbose   # dry run
python3 -m foodeals.cli nutrition --chain mcdonalds --apply
python3 -m foodeals.cli nutrition --chain taco_bell --apply
```

A brand needs a `ChainNutritionSource` in `nutrition/`; everything after the
fetch — linking, verification, writing, the stale-row sweep — is shared, and
adding Taco Bell needed no change to any of it.

It fetches, **links**, **verifies**, then writes. The middle two steps are the
point:

- **Linking** decides which stored row a published fact belongs to, and it is
  where this could have reintroduced the original bug. Nothing scores
  similarity. Each rule is a declared normalization followed by exact set
  equality — exact key, then a database alias, then token-set equality, then
  token-set equality after dropping the chain's own sub-brand ("McCafé"). Two
  guards make the refusal real: if one normalized key covers two stored items,
  or two published items land on one stored row, nothing is written. On
  McDonald's that produced 52 exact keys, 21 aliases, 12 token sets, 15
  sub-brand token sets, and **15 honest refusals** — all of them items we
  simply do not stock (the Caesar range, the refreshers, medium sizes).
- **Verifying** runs `verification.py` over the *pairing* of stored item and
  published number, because that is the shape a bad link takes: correct
  nutrition on the wrong product. A drink with 16 g of protein is rejected
  before it is written, not discovered on the home screen.

The 21 aliases are checked in as migration `20260804000002`, one row per
decision with the reason attached, because "Hamburger" → "Hamburger — The
Classic McDonald's Burger" is a judgement someone made, not a rule.

**Two rules had to be relaxed, both because they fired on correct data.** A
verification layer that rejects the authoritative source is one that gets
switched off:

- **Fan-out** rejected three McCrispy variants that genuinely publish 530
  kcal / 27 g. Chains round calories to the ten and protein to the gram, so
  collisions are arithmetic. Rows marked `confirmed` are now skipped — and
  what replaces the check is *stricter*: the writer rejects two facts sharing
  one chain item id, which is the same failure stated in terms the chain
  source can actually commit.
- **Per-100 g detection** is a heuristic for an *unstated* basis. Rows that
  declare `per_serving` are no longer second-guessed.

**Also fixed: the write path could have undone itself.** `menu --write-db`
upserts USDA per-100 g values with no regard for what is already there. One
run would have put 257 kcal back on the Big Mac, silently. It now refuses to
overwrite a `confirmed` row.

**Audit result, before and after** (`foodeals.cli audit`):

```
                               2026-08-03   after McD    now
errors                              94          37        33
warnings                            33          25        21
classification changes             462           0         0
items that stop being rankable      63           0         0
brands failing per-100 g        11 of 16    10 of 16   8 of 16
```

Three brands now report **zero errors**, and Jack in the Box reports no
warnings either. The others' warnings are `nutrition_all_zero` on water,
diet soda and unsweetened tea, and `condiment_calories` on Taco Bell's
sauces — both correct.

```
mcdonald_s        items=113   ok   errors=0   warnings=4
taco_bell         items= 89   ok   errors=0   warnings=3
jack_in_the_box   items= 70   ok   errors=0   warnings=0
```

Taco Bell after the write: 37 rows per serving and confirmed, 31 of them
priced and therefore rankable; 30 rows that held per-100 g values blanked;
the rest still empty. That is a brand going from 50 wrong numbers to 37 right
ones, and it is a trade this project should keep making — the 50 were not
half-right, they were a per-100 g numerator over a per-item price.

**Done when:** the chosen brands pass the harness, and a spot check of 20
random items against the chain's own published nutrition agrees. **Met, at
three brands.** The scope was five; Wendy's and Burger King publish no US
nutrition to the open web (§2.5), so the exit criterion is restated against
what exists rather than what §6.2 assumed.

Note the spot check is weaker than it sounds while the source *is* the
published nutrition — it confirms we transcribed correctly, not that the
figure is right. Big Mac 580/25, Quarter Pounder 520/30, Egg McMuffin 310/17
and Double Quarter Pounder 740/48 all agree with McDonald's public figures. A
genuinely independent check would read the number off the product page HTML
rather than the JSON the page fetches.

#### What step 1.4 shipped

**Two of the three asks already existed.** `observed_at` was already populated
correctly on every row (every one of the 3,234 carries a real April 2026
timestamp) and already exposed to the app via `get_top_items`'s
`price_observed_at`. National-average vs location-specific was already
representable too: `location_id IS NULL` means national average,
`location_id` populated means location-specific, per the FK the schema
already had — no price row happens to use it yet (that's Phase 5), but the
column needed no change. The actual gap, once read against the live schema
rather than assumed, was narrower than the step's three-part name suggested:
**source** was the only one of the three missing.

**`source_document_id` already existed too — and was, and remains, dead.** It
is a real FK to `raw_source_documents`, itself fed by `source_definitions`.
Grepping the whole repo turns up zero INSERTs into `raw_source_documents` for
*any* table, price or deals, ever — the four-table provenance chain
(brand → source_definition → raw_source_document → observation) was designed
and never wired up. Standing it up now, for price alone, would have been a
bigger and riskier change than this step asked for, so it was left alone and
documented in place (`backend/schema.sql`'s column comment) rather than
silently ignored — the same "not fixed, on purpose" treatment 2.3 gave the
RLS-with-no-policies finding.

**What shipped instead mirrors `menu_item_nutrition`'s already-working
pattern:** two plain columns, `price_source_name` and `price_source_url`,
added by migration `20260804000007` and populated by
`db_writer._insert_price_observation` from here on. The source URL comes
from each chain scraper's own `PRICES_URL` constant — already fetched from,
never previously recorded — surfaced once through a new
`cli._menu_scraper_registry()` shared by the write path and the backfill, so
the two cannot name a different URL for the same chain.

**The backfill ran clean, live, in one pass.** `foodeals.cli
backfill-price-provenance --apply` tagged all 3,234 existing rows across all
16 brands with zero left over — the dry run's per-brand counts summed to
exactly 3,234 before anything was written, which is what let it run with a
plain UPDATE rather than needing a restore point: every column touched was
NULL beforehand, so there was nothing to lose.

**Verification gets the same treatment as everything else in Phase 0–2:** a
new `check_price_provenance` rule in `verification.py`, wired into
`foodeals.cli audit`, WARNs on any price row missing a source. It reports
clean today; its job is to catch a seventeenth chain added later without its
`PRICES_URL` wired into the registry, rather than to catch anything that
exists now.

**What this does not fix:** the prices are still national averages from
April 2026 — step 1.4 was about knowing *where a number came from and
whether it's local*, not about the number being fresh or local yet. That
remains §1.5 / Phase 5's job.

### Phase 2 — Ship the menu ranking (1–2 weeks) — **all five steps applied, done-when bar not met**

This is where the product becomes useful.

| Step | Status | Detail |
| --- | --- | --- |
| 2.1 | ✅ **applied** | `get_top_items` (migration `20260804000004`). Ranks by protein/$, calories/$ and protein/kcal over **69 → 66 items** (see 2.3's McCafe fix) from the three confirmed brands. Gated on `nutrition_confidence = 'confirmed' AND serving_basis = 'per_serving'`, so §6.2's rule is enforced in SQL rather than remembered. Brand join yes; **location join no** — see below. |
| 2.2 | ✅ **applied, Search tab only** | Home's Search tab now calls `get_top_items` by default; `ItemCard` replaces `DealCard` there. A deal shows as a chip and opens the existing deal detail screen unchanged. The Map tab was deliberately left deal-ranked — see below. |
| 2.3 | ✅ **applied** | `search_aliases` populated (migration `20260804000006`) and given a reader — `get_search_aliases()`, called from `ApiService._expandFoodQuery`, expands a query before it hits the existing scorer. Found a real gap (Taco Bell's "DLT") and a much bigger one along the way — see below. |
| 2.4 | ✅ **applied** | Brand pages: "Best value at Taco Bell", ranked, linkable. `ranks.brand` is already in the payload. |
| 2.5 | ✅ **applied** | Deal detail keeps working; a deal now shows the item it discounts and what that does to the metric. |

**Done when:** searching "chicken" returns a ranked list of real chicken items
across 16 brands with correct numbers, and every screen has content on it.
**Not met.** All five steps are shipped; the ranking itself still only covers
three of sixteen brands (§1.1's nutrition-harness ceiling). That is a data
problem the code side of Phase 2 cannot close — widening it is more brands
passing Phase 1, not more work here.

#### What 2.1 turned up

**There is no location join to make.** The step as written asked for one. Every
one of the price observations is `price_kind = 'base_menu'`, `is_estimated`,
and `location_id IS NULL` — not one price in the database is attached to a
restaurant. The RPC returns `price_is_estimated` and `price_observed_at` so a
card can qualify the number instead of implying it was checked nearby, and the
join arrives with Phase 5 or not at all.

**The deal badge is built and empty.** `get_top_items` returns the active deal
that names an item, verified working against a probe. Zero of 69 items carry
one, because the four McDonald's rows an active deal points at are not menu
items at all — they are deal wording that got written into `menu_items`:

```
Pick a McDouble or McChicken
Get a 4 piece Chicken McNuggets, small Fries and a small Coca-Cola
Pick a Sausage McMuffin or Sausage Biscuit
```

They have no nutrition and no price, so they cannot rank. They *will* show up
in search, which makes them step 2.3's problem rather than this one's.

**Condiments were still competing with food.** Spicy Ranch came 4th on
calories per dollar — 198 kcal for $0.80 — a smaller version of the mayonnaise
packet that ranked #1 for months. The classifier reads item names and has no
rule that finds the head noun, so it split one Taco Bell shelf down the middle:
`Avocado Ranch Sauce` was a condiment, `Spicy Ranch` beside it was food.

The category-based fix is wrong here: Taco Bell files **Chicken Chipotle Melt**
under "Sauces & Extras" too, and demoting on category alone would delete a real
entree from the ranking. So the general rule went into `verification.py` as
`check_ranking_eligibility` and only *warns* — including about Chicken Chipotle
Melt, which is the correct thing to be unsure about — and migration
`20260804000005` is the human answer for three named rows.

That migration also adds `menu_items.classification_source`. Without it the
next menu scrape would have put all three straight back: `db_writer` upserts
`item_kind = EXCLUDED.item_kind` unconditionally, so a hand fix would have
expired silently. It is the same device `nutrition_confidence = 'confirmed'`
already is for nutrition — a flag the automated path checks before overwriting.

**The lean score scale was unusable and is now re-derived.** §6.5, answered.

#### What 2.2 shipped, and what it deliberately left alone

**The Search tab — the app's default landing view — now ranks items, not
deals.** `ApiService.getTopItems` calls `get_top_items`; a new `ItemSummary`
model carries the payload (including the optional `deal` badge); `ItemCard`
replaces `DealCard` on that tab. Tapping an item with a deal reuses the
existing `DealDetailScreen` unchanged — `ItemSummary.toDealSummary()`
reconstructs a `DealSummary` from the badge the same way `DealSummary.fromDetail`
already does for a deal opened by direct link, leaving `listingUrl` and
`storeExternalId` null and letting `DeliveryAppLinker` fall back to slugs. An
item with no deal opens a small bottom sheet — price, macros, nutrition
source — since there is no standalone item detail screen yet (that is §2.4/
§2.5, not this step).

**The filter sheet's "hide app-only deals" toggle became "only items with a
deal."** That is a direct reading of this step's own line — "deals become...
a separate filter" — now that the ranked unit is an item rather than a deal.

**The header copy would have been false almost every time.** "📍 DEALS NEAR
YOU" / "Best Deals Today" sat above a list where, per §2.1's count, 0 of 69
items carry a deal. Changed to "TOP ITEMS NEAR YOU" / "Best Value Today" so
the screen does not promise a deal on every card and then not show one.

**The Map tab was left alone, on purpose.** It still calls `get_top_deals` and
still ranks deals: nearby-restaurant matching, the sheet's sort control, and
save/claim/archive all key off a deal, and none of that had to change to ship
"home becomes item-ranked by default" — home is the Search tab. Converting the
map is future work, not a gap in this step.

**The Dart test suite was updated but not run.** Flutter is not installed on
this machine (same limitation noted for Phase 1.1). `home_screen_test.dart`
now expects `ItemCard` and a `top_items.json` fixture was added alongside
`FakeApiService.getTopItems`; the assertions were checked by hand against the
new widget tree, not by `flutter test`.

#### What 2.3 turned up

**Every public-data table in this database has row-level security on with
zero policies — brands, menu_items, deals, restaurants, `search_aliases`,
all of it.** Found while checking why a direct anon-key REST read of the
freshly-seeded `search_aliases` came back an empty `200 []` instead of the 5
rows just confirmed via a direct DB connection. `pg_policies` has zero rows
for every one of these tables; `pg_class.relrowsecurity` is `true` for all of
them. RLS-on-no-policy means deny, silently — not an error, an empty list —
which is exactly what `ApiService.getBrands()` has been coping with via
`_fallbackBrands()` this whole time, just never diagnosed. The only tables
with real policies are the seven user-scoped ones (`profiles`,
`friendships`, `saved_deals`, `claimed_deals`, `archived_deals`,
`feed_events`) — which is why the app is built entirely around
`SECURITY DEFINER` RPCs for public data: it is not a style choice, it is the
only path that works. `search_aliases` gets the same treatment here
(`get_search_aliases()`), matching `get_top_items` and
`get_nearby_restaurants`.

**This is not fixed, on purpose.** Deciding which tables should get a public
SELECT policy — and getting that policy right — is a security decision
across two dozen tables, not a Phase 2.3 side effect. Filed here so it does
not get rediscovered from scratch: `getBrands()`'s hardcoded 6-brand
`_fallbackBrands()` list is standing in for a live `brands` table that the
app can already reach by RPC (`get_top_items`/`get_top_deals` return brand
slugs and names) but has never queried directly for its own sake.

**Populating `search_aliases` surfaced a live classification bug, fixed
separately.** Gathering real item names for the alias list turned up three
McCafe drinks — two Caramel Macchiatos and a Caramel Frappe — ranking as
food instead of beverage. Two distinct root causes (a missing "macchiato"
keyword, and an accented "é" silently defeating both the classifier's
tokenizer and a plausibility check in `verification.py`), plus two smaller,
adjacent keyword gaps (plural "slushes"/"limeades", proprietary drink names
like MTN DEW and Hi-C). Fixed and committed ahead of this step
(`885b7e5`); the confirmed-brand corpus went from 69 to 66 items as a
result — see 2.1's row above.

**The one real, verified search gap: "DLT."** Taco Bell's own item is titled
"Nacho Cheese Doritos Locos Tacos" — it shares no substring with what people
actually type. `search_aliases` now maps it to the full name. The roadmap's
other three cited examples (whopper, baconator, frosty) are seeded too, but
resolve nothing yet: Burger King and Wendy's still have no confirmed
per-serving nutrition (§1.1), so they only reach `get_top_deals`, not
`get_top_items`, until that changes.

#### What 2.4 shipped

**`/brand/<slug>` is a real route, not a new endpoint.** `BrandScreen` calls
`getTopItems(brandSlug: ...)`, which was already a named parameter on the
Phase 2.2 method and was already threaded into `get_top_items`'s
`p_brand_slugs`. Nothing changed in `api_service.dart` or the RPC. The only
new thing is a screen that calls it with one slug instead of none, and a
route — `dealPath`/`dealShareUrl` in `routing.dart` got a sibling
`brandPath`/`brandShareUrl`, `onGenerateInitialRoutes`/`generateRoute` got a
second regex, and `BrandLinkScreen` mirrors `DealLinkScreen`'s session gate
exactly: no session, no RPC call, straight to onboarding. Public browsing
without an account is Phase 4.1, not this step, so a signed-out visitor
hitting a shared brand link hits the same wall a shared deal link already
does.

**The rank shown is `ranks.brand`, not list position.** `get_top_items`
computes `rank_brand` with `RANK() ... PARTITION BY brand_slug` over every
confirmed item before any `LIMIT`/`OFFSET` or brand filter is applied (see
the migration's `ranked` CTE), so passing a single slug returns that brand's
true top N in true rank order — position in the returned list and
`item.brandRank` agree by construction, but the card renders the field
instead of the loop index, so a future change to paging or sorting cannot
make them drift apart silently.

**One link in, deliberately not more.** The Search tab's item-detail sheet —
the "no active deal" bottom sheet from Phase 2.2 — is now extracted into
`widgets/item_detail_sheet.dart` and shared between the Search tab and
`BrandScreen`, and it grew a "See full menu at {brand}" button, hidden when
the sheet is already showing an item from the brand page you're on. That is
the one entry point built. It was chosen over a brand directory or a tap
target on `ItemCard`'s brand label because it needed no new UI surface and no
judgment call about which of the sixteen brands to list — the sheet already
knows the one brand relevant to what you just tapped, and only three brands
have anywhere to send you.

**Two of three confirmed brands have nothing to promote to yet.** Only
McDonald's, Taco Bell and Jack in the Box pass the harness, and only items
that surface in the Search tab or a deal detail can reach the "see full menu"
link — so the practical entry point today is narrower than the three-brand
scope suggests, in the same shape as 2.3's alias seeding landing on one
brand. Widening this is a matter of more brands passing Phase 1.1, not more
code here.

**A brand with zero eligible items shows the harness gap, not an error.**
`BrandScreen`'s empty state reads "This brand has not been verified against
the nutrition harness yet" rather than a generic "nothing found" — the same
distinction 2.1 drew in SQL (absent rather than wrong) now has words on
screen for the case where someone reaches `/brand/burger_king` directly.

**The Dart test suite was not run**, for the same reason as 2.1 and 2.2:
Flutter is not installed on this machine. No test file exists yet for
`BrandScreen`, `BrandLinkScreen`, or the extracted `item_detail_sheet.dart` —
`home_screen_test.dart`'s existing coverage of the item-detail sheet's happy
path was preserved by keeping the exact same widget tree, just relocated, but
nothing new was added to assert the brand-link button appears/hides
correctly or that the route resolves `/brand/taco_bell` to the right screen.

#### What 2.5 shipped

**The data was already there; nothing needed to be linked.**
`deal_evaluated_option_items` already tags the one line item a discount
targets with `item_role = 'discounted_item'` and resolves it to a real
`menu_items.id` when the linker matched one — checked live before writing
any SQL: every option today carries either exactly one such row or none
(bundle-shaped options, several `basket_item` rows, no single thing being
discounted). `get_deal_detail` (migration `20260804000008`) now surfaces
that row per option, plus that item's own standalone price and — when it
passes the same `confirmed`/`per_serving` gate `get_top_items` already
enforces — its regular protein/$, calories/$ and protein/kcal, for
comparison against the option's own numbers (deal price already applied,
already returned). `DealOptionResult.discountedItem` carries it into
Flutter; a new card on the deal-detail screen, "What this deal is on,"
shows the item's name, a before/after of whichever metric the screen is
currently ranked by, and a button to it that just opens `BrandScreen`
(§2.4) rather than inventing a second item-detail surface.

**Checked against live data, and the honest number is small.** 11 resolved
`discounted_item` rows across 8 active deals at the time of checking, behind
7 distinct menu items. Two of those seven are McDonald's items that pass the
nutrition gate — and neither has a `base_menu` price on file, so the
before/after numbers are null for both. The other five belong to Wendy's and
Sonic, neither of which has confirmed per-serving nutrition (§1.1's
three-brand ceiling). So today, live, the item name and the "see it on its
own" link always render when a discount resolves to one item; the actual
before/after comparison renders for zero of them. That is not a bug in this
step — it is §1.1's and §1.4's gaps surfacing in a second place, the same
way 2.1's condiment problem and 2.3's McCafe problem were each a Phase 1
issue caught by a Phase 2 screen. The card is written to show the comparison
the moment an item clears both gates, with no further code change.

**Bundle-shaped options show nothing extra, on purpose.** `$3 Off $20+
Purchase`-style deals evaluate several `basket_item` rows and no single
`discounted_item` — there is no one item those deals are "on," so
`get_deal_detail` returns `discounted_item: null` for those options and the
Flutter card does not render, same as before this step shipped.

**"With this deal" is the option's existing number, not a new
recomputation.** `deal_evaluated_options.protein_per_dollar` already divides
the *option's* total protein by the *option's* total out-of-pocket spend —
for a "free item with $5 purchase" deal that denominator is the full $5
basket, not an isolated price for the free item. This step does not change
that methodology; it places the already-computed option metric next to the
item's own solo metric so the gap between them is visible, the same two
numbers that were already on screen separately (the option tile's per-row
figure, and nothing for the item alone) now shown together.

**The Dart test suite was not run**, for the same reason as every prior
phase: Flutter is not installed on this machine. `deal_detail_screen_test.dart`
and its `deal_detail.json` fixture were both updated — the fixture's existing
McDonald's Ranch Snack Wrap option grew a `discounted_item` block with
synthetic-but-realistic numbers (4.9 g/$ standalone vs. 16.0 g/$ with the
deal), and new assertions check the card's title, both labels, both values,
and the link button's text — checked by hand against the widget tree, not by
`flutter test`.

### Phase 3 — Kill the laptop dependency (3–5 days) — **applied, not yet turned on**

| Step | Status | Detail |
| --- | --- | --- |
| 3.1 | ✅ **applied** | Scheduled ingestion in GitHub Actions (free, already where the code is). Menu scrapers weekly, deal scrapers daily. |
| 3.2 | ✅ **applied** | Every run writes a `parser_runs` row: source, counts, duration, pass/fail against the Phase 1 harness. The table already existed, but not in a shape anything could write to — see below. |
| 3.3 | ✅ **applied** | Alert on failure and on silence — a source that returns zero twice running is broken, not empty. |
| 3.4 | ✅ **applied, two of eight sources** | Fixture tests: saved HTML per source, so a parser breaking is a red build rather than an empty database. |

**Done when:** you can not touch the repo for a month and the data stays fresh,
or you find out why within a day. **Not yet testable as written** — the two
scheduled workflows exist and pass locally, but nobody has added
`DATABASE_URL`/`USDA_API_KEY` as GitHub repository secrets yet, so on GitHub
they will run on schedule and fail immediately at the first step until that
five-minute setup happens. See below.

#### What Phase 3 shipped

**`parser_runs` had the same dead-FK problem as price provenance, one table
over.** `raw_source_document_id BIGINT NOT NULL` assumes every run first
stores its raw body in `raw_source_documents`, which nothing in this
codebase does — the same gap step 1.4 hit and declined to fix for price
observations (migration `20260804000007`). Standing it up for real here
would mean seeding a `source_definitions` row per brand per source kind and
writing a full HTML/JSON body to `raw_source_documents` on every run, i.e.
Phase 3's own version of that bigger, separate job. Migration
`20260804000009` takes the same path 1.4 took instead: drop the `NOT NULL`,
leave the FK permanently NULL, and add the two columns queries actually
need — `brand_slug`, `run_kind` — so "how did `mcdonald_s`'s `menu_scrape`
do over its last two runs" is a `WHERE` clause. The raw HTML already has a
free home that cost nothing new: `scrapers/data/raw/`, gitignored, one
folder per crawl.

**`scrape --chain all` and `menu --chain all` could not previously survive
one bad chain.** Neither loop had a `try`/`except` around each chain — one
exception anywhere in the batch killed every chain after it, silently, with
no record of which ones never ran. (`smoke-test` already isolated per-chain
failures, but only for the no-database dry-run path; the two commands an
unattended cron job actually calls did not.) Both now catch per-chain,
record success or failure to `parser_runs` either way, and return exit code
1 if anything failed — the mechanism step 3.3's alerting and step 3.1's
"red build" both depend on.

**That fix had a bug, caught by running it for real rather than by
reasoning about it.** First live test: `menu --chain sonic --write-db`
against production. Sonic's ~90 items each cost a serial USDA lookup;
somewhere past the ten-minute mark the connection sat idle long enough that
Supabase's side closed it, and the very `except` block written to log that
failure called `writer.con.rollback()` on a connection that was no longer
there — `psycopg2.InterfaceError`, uncaught, and the whole batch died anyway,
exactly the failure mode step 3.2 exists to prevent. Fixed with two small
helpers, `_reset_writer_after_failure` (rolls back; if the connection itself
is dead, closes it and opens a fresh one) and `_record_run_safely` (never
raises past a logging attempt), verified by killing a live connection out
from under a `DBWriter` and confirming the failure gets logged instead of
crashing. Left in the roadmap as the reason this run was worth doing live
instead of trusting the design on paper — the exact failure a scheduled,
unattended job would have hit alone at 3 a.m. with nobody around to see the
traceback.

**`nutrition` did not get a `--chain all`.** `run_scrape`/`run_menu` both
got resilient loops; `run_nutrition_cmd` only got a `try`/`except` around
its existing single-chain body plus a `parser_runs` write on `--apply`. The
three confirmed chains (§1.1 — McDonald's, Taco Bell, Jack in the Box) are
called as three explicit steps in the weekly workflow instead. Nutrition
writes are the one thing this pipeline already treats with restore-point
caution (`audit-fix`'s pattern) — widening its blast radius to "whatever is
in `NUTRITION_SOURCES` today" without a second look felt like the wrong
place to save one YAML step.

**Both workflows exist; neither can run yet.** `scrape-deals.yml` (daily,
09:17 UTC) and `scrape-menu.yml` (weekly, Sunday 08:41 UTC) both do
`pip install -e .` then call the CLI exactly as documented, ending with
`check-freshness` so a broken or silent source turns the run red — GitHub's
own failure notification is the alert, on purpose, rather than a new Slack
or email integration nobody asked for. Both need `DATABASE_URL` and
`USDA_API_KEY` added under the repo's Settings → Secrets and variables →
Actions before their first scheduled run; that is a repo-settings action,
not a code change, so it is left for whoever has access to do it.

**`check-freshness` needed a reference list of "sources that should exist,"
and there wasn't one anywhere.** Built from three registries the codebase
already has — `iter_scrapers()`, `_menu_scraper_registry()`,
`NUTRITION_SOURCES` — rather than a new hardcoded list that could drift from
them. Run cold against production before anything had ever written a
`parser_runs` row: correctly flagged all 27 known sources (8 deal, 16 menu,
3 nutrition) as SILENT, exit code 1. After a real Wendy's `scrape --write-db`
run, `deal_scrape:wendy_s` dropped out of the SILENT list on the next check,
confirming the whole loop — write, then read back — works end to end.

**Fixture tests exist for two of eight deal-scraper sources, not all
eight.** Wendy's and McDonald's, chosen for using different parsing
strategies (Wendy's: CSS card selectors with a JSON-LD fallback;
McDonald's: a single teaser-card selector) so the pattern is demonstrated
twice, not once. Both fixtures are real pages a live scrape actually saved
to `scrapers/data/raw/` (gitignored) on 2026-07-08, copied into
`scrapers/tests/fixtures/` and frozen — the same technique
`test_nutrition_taco_bell.py` already used for a nutrition label, just not
previously applied to the deal-parser layer at all. Widening this to the
other six sources (and to menu scrapers, untouched by this step) is copying
that pattern and saving a fixture from the next `foodeals scrape` run, not
new test infrastructure — same shape as 1.1's "adding a brand is a data
change" and 2.4's "adding a brand page is a data change."

**No Slack/email alert channel was built.** The roadmap says "alert on
failure and on silence"; this ships that as a workflow going red rather than
a page to a phone, because no channel was specified and inventing one (whose
webhook, whose inbox) is a product decision, not a technical one. GitHub
already emails repo watchers on a scheduled-workflow failure by default,
which clears the Done-when bar ("find out why within a day") without a new
integration. Documented here the same way the RLS-policy gap was in 2.3 —
noticed, not fixed, because the fix is someone else's call.

### Phase 4 — Make the web app act like a website (1–2 weeks)

| Step | Detail |
| --- | --- |
| 4.1 | Public browsing with no account. Search, rank, brand pages, deal detail — all readable signed out. Sign-in only for saving. |
| 4.2 | Prerendered HTML for indexable routes — brand pages, deal pages, the home ranking. Either a small static generator against the same RPCs, or Flutter's HTML renderer for those routes. |
| 4.3 | Real Open Graph tags per deal and brand, so a shared link previews. |
| 4.4 | Custom domain, sitemap, robots.txt. |
| ~~4.5~~ | ~~Retire the FastAPI backend and the social layer.~~ **Struck 2026-08-04** — decision §6.4 is to keep both. They stay as-is and get no further work. |

**Done when:** a stranger can land on a brand page from a search engine, see a
ranked list, and share it with a working preview — without an account.

### Phase 5 — Local truth (2–3 weeks, needs users)

The honest fix for §1.5, and only worth doing once someone is looking.

| Step | Detail |
| --- | --- |
| 5.1 | Location-specific prices for the top items in one metro area, to prove the model. |
| 5.2 | One-tap price correction from the item page. Web's advantage: no install between seeing a wrong price and fixing it. |
| 5.3 | Confidence-weighted price blending: recent local report > national average. |
| 5.4 | Only then let the map claim "near you" pricing. |

---

## 5. What to stop doing

- Writing new per-chain HTML parsers by hand. §2.4.
- Any further work on friends, feed, or claimed-meal sharing until there are
  users. §3. (The code stays — see §6.4 — but it gets no more effort.)
- Chasing more deal chains. More of a corpus that cannot be ranked is not
  progress. Chains earn a deal scraper once their promos name a specific item at
  a specific price.

---

## 6. Decisions — settled 2026-08-04

1. **Deals or value? → Value.** Rank the menu; a deal is a modifier on an item.
   Phase 2 proceeds as written.
2. **How wide? → ~~Five brands~~ three brands, genuinely correct.** The five
   were McDonald's, Wendy's, Burger King, Taco Bell, Jack in the Box.
   **Revised 2026-08-04 after probing all five:** Wendy's and Burger King
   publish no US nutrition to the open web (§2.5), and the two ways round
   that — defeating app auth, or serving UK figures — are both refused. So
   the answer is **McDonald's, Taco Bell, Jack in the Box**. The principle is
   unchanged and now does more work: everything else stays hidden until it
   passes the harness rather than being shown wrong. That is thirteen hidden
   brands, not eleven.
3. **National averages or local prices? → Keep the "near you" framing, fix it
   properly in Phase 5.** Step 0.5 is dropped as a consequence: no freshness
   label, no relabelling of prices as national averages. This is a knowing
   overstatement until Phase 5 lands, recorded here so it is a decision rather
   than an oversight.
4. **FastAPI backend and social layer? → Keep both, delete nothing.** They cost
   nothing at runtime. Phase 4.5 is struck; the Saved screen keeps its Activity
   tab.
5. **Lean score bounds → `0.01 → 0, 0.08 → 100`.** Answered 2026-08-04 by
   measuring, before 2.1 shipped. The old `0.02 → 0.10` scale was picked
   against deal data that turned out to be per 100 g, so it was calibrated on
   a quantity about 2.3× off. Against the 97 confirmed, per-serving,
   ranking-eligible items now stored:

   | percentile | protein/kcal | old score | new score |
   | --- | --- | --- | --- |
   | p10 | 0.0139 | 0 | 6 |
   | p25 | 0.0245 | 6 | 21 |
   | p50 | 0.0383 | 23 | 40 |
   | p75 | 0.0480 | 35 | 54 |
   | p90 | 0.0561 | 45 | 66 |
   | best | 0.0775 | **72** | 96 |

   Sixteen percent of the menu scored exactly 0, the median item scored 23,
   and **nothing anyone could order could score above 72** — the top of the
   scale was unreachable, so the number read as a verdict on fast food rather
   than a comparison between two things you might actually buy. The new bounds
   anchor to real items in both directions: 0.01 is where Value Fries (0.0091)
   and a Chocolate Chip Cookie (0.0118) sit, 0.08 is just above McCrispy
   Strips (0.0775), the leanest thing on any confirmed menu.

   Nothing hits 100 today, deliberately — a perfect score should be something
   to find. The headroom is for three brands, not sixteen: Chick-fil-A grilled
   nuggets are near 0.19 g/kcal and would clamp. Clamping reads correctly
   ("nothing in fast food is leaner") and does not disturb ordering, because
   both RPCs sort on raw protein-per-calorie server-side and the Dart only
   formats. Re-check the ceiling when a grilled-chicken brand passes the
   harness.

6. **Does the deal ranking stay live while its nutrition is wrong? → Leave
   it, and revisit at Phase 2.** Asked on 2026-08-04 and answered by looking:
   after 0.3, `get_top_deals` returns **three** rows, and none of them are
   McDonald's.

   ```
   wendy_s         Wendy's Wednesday — Free 6pc Nuggs
   sonic_drive_in  FLOAT INTO FLAVOR FOR JUST $1.99
   wendy_s         Fryday — Free Any Size Fry w/ $5 Purchase
   ```

   So the feared problem — McDonald's jumping the ranking because its
   numerator got fixed while everyone else's stayed 2.3× too low — cannot
   happen yet, and hiding un-resourced brands would empty the home screen
   rather than improve it. All three of those deals already show no metric.

   This becomes live again the moment Phase 2 ranks items across brands, and
   the answer there is different: §6.2 already decided that a brand which has
   not passed the harness stays hidden. Phase 2.1's `get_top_items` should
   filter to brands with `confirmed` nutrition from the start, which is why
   the five-brand scope has to be finished before it ships.

### Still to decide

7. **Where do the fifteen brands that are not in the five go?** Phase 1.1
   makes a brand correct one chain source at a time, and §6.2 scoped that to
   five. The other eleven keep per-100 g nutrition indefinitely, and after
   Phase 2 hides them they are invisible but still stored. Either they get
   sources eventually, or they should be marked as not-for-ranking so nobody
   later mistakes stored-and-hidden for stored-and-fine.

8. **What happens to Wendy's?** §2.5: there is no public US nutrition route,
   and the two ways past it are both refused — authenticating against the
   ordering API, or serving UK figures to US users, which is §1.3 again. The
   options, in the order I would rank them:

   1. **Hand-transcribe the top ~30 items.** §2.4 already endorses manual
      curation, and 30 rows is an afternoon. It is also the only option that
      produces correct data rather than an absence of it. Recorded per row as
      `nutrition_source_name = 'Wendy''s (transcribed)'` with the date, so it
      is never mistaken for something automated.
   2. **Leave it hidden.** Costs nothing, and §6.2 already hides un-verified
      brands. But Wendy's supplies two of the three deals currently on the
      site, so hiding it is close to hiding the site.
   3. **Keep probing.** In-store PDFs, the mobile app's API, a franchise
      nutrition portal. Might find something; might spend a day and not.

   This decides whether the five-brand scope in §6.2 survives contact, so it
   wants answering before Burger King and Jack in the Box are attempted —
   they may have the same problem, and if two of five are blocked then the
   scope is really "however many publish", which is a different plan.
