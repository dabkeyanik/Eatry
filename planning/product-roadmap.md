# Eatry — Product and Data Roadmap

Written 2026-08-03, after the redesign landed. Companion to
`design-implementation-plan.md`, which covered how the app looks. This one is
about whether it works.

Everything in §1 is measured, not estimated — read-only queries against the live
Supabase database on 2026-08-03, plus the checked-in scraper output.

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

Two independent bugs:

**Nutrition is fanned out across unrelated items.** Sixteen McDonald's items
share the exact tuple `(13.49g protein, 270 cal)` — including Ketchup Packet,
Creamy Ranch Sauce, and McCafé Premium Roast Coffee. Eleven Domino's items share
`(12.30, 298)`, Coke Zero among them. Ten Wendy's items share `(16.50, 326)`.
One USDA lookup result is being applied to many items.

**`item_kind` is wrong at scale.** "Country-Fried Steak Biscuit", "Philly Steak
Pizza", "Steak, Egg & Cheese Bagel" and "Steak & Egg Burrito" are all classified
`beverage`. Sonic's "Ocean Water" is `unknown` and flagged
`protein_ranking_eligible = true`. The `is_beverage` / `protein_ranking_eligible`
columns exist and are already read by the linker — they are simply populated
with nonsense, so the guard rail is there and does nothing.

The root cause of both is the enrichment strategy: chain menu items are
fuzzy-matched against **USDA FoodData Central**, a database of generic foods. It
is being asked to tell us the protein in a Big Mac, and it answers with whatever
generic entry scores highest. That was never going to work, and it is not
necessary — see §2.2.

### 1.5 Prices are national averages, three months old

All 3,234 price observations are `price_kind = 'base_menu'`,
`is_estimated = true`, scraped from **fastfoodmenuprices.com**, observed between
2026-04-13 and 2026-04-30. There is not one location-specific price in the
database.

The README's pitch is "the best deals in your local area". The map screen shows
restaurants near you. The price driving every ranking is a national average from
a third-party aggregator, four months stale. That gap is a promise the product
is not currently keeping.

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
- public — no login, no app;
- stable — legally mandated, so it does not disappear in a redesign;
- exactly aligned to menu item identity — no fuzzy matching, ever.

USDA FoodData Central is the wrong tool. It is a generic-foods database, and
using it forces a name-matching step that is the direct cause of §1.4. Replacing
the enrichment source removes the entire class of bug rather than patching it.

Keep `usda_client.py` only as a labelled fallback for items a chain does not
publish, and mark those rows `is_estimated`.

### 2.3 Add the missing layer: verification

There is no point in the pipeline where anything asks "is this plausible?" Add
it, and it catches all three of §1.2, §1.3 and §1.4 automatically:

- a beverage cannot have 16 g of protein;
- 16 items cannot share one nutrition tuple;
- a US chain's deals cannot come from a `.com.my` domain;
- a scrape returning 0 deals for a chain that had 9 last week is a failure, not
  an empty result.

### 2.4 Alternatives considered

| Option | Verdict |
| --- | --- |
| **Official chain APIs** | Do not exist publicly. Deals live behind app auth. Not available at this scale. |
| **Delivery platform APIs** (DoorDash, Uber Eats) | Merchant-gated. You would need to be a restaurant. Not available. |
| **Licensed coupon feeds** | Cost money, and carry the same defect: offer text with no item, price or nutrition. Buys the weak half of the data. |
| **LLM extraction instead of per-chain parsers** | **Worth adopting.** `parser/` is ~60KB of hand-written CSS selectors across 6 chains, and `menu_scrapers/` another ~180KB across 16. Selectors break silently on redesign. Fetch the page, extract against a fixed schema, validate the result. Fewer files, survives redesigns, and the validator in §2.3 is what makes it safe. |
| **Crowdsourced prices** | **Worth adopting later, for prices only.** Price is the one datum that is genuinely local and genuinely stale, and a web app can collect a correction in one tap with no install. Needs users first — Phase 5. |
| **Manual curation of the top of the ranking** | **Worth adopting now.** You do not need 1,124 correct items. You need the ~30 highest-ranked items per brand to be right, because that is all anyone sees. That is ~500 rows: one focused day of work, and the product becomes trustworthy immediately. |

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

### Phase 0 — Stop showing wrong numbers (days)

The site is live and currently ranks a mayonnaise packet above a chicken
sandwich. Nothing else matters until that stops.

| Step | Detail |
| --- | --- |
| 0.1 | Fix `item_kind` / `is_beverage` / `protein_ranking_eligible` classification from item names and categories, and enforce it in `get_top_deals`. Beverages and condiments leave the protein ranking. |
| 0.2 | Quarantine the fanned-out nutrition rows — any `(protein, calories)` tuple shared by more than two items in a brand is suspect. Null them rather than serve them. |
| 0.3 | Constrain `deal_linker.py`'s combination generator: an evaluated option must correspond to something a person would order. Cap basket size, require resolved items, drop the `ORDER DELIVERY TODAY!` class of synthetic option. |
| 0.4 | Delete the Burger King Malaysia source. |
| 0.5 | Show data age in the UI. If the newest price is from April, the app should say so rather than imply it is live. |

**Done when:** the top 20 by every ranking mode are items a person could
plausibly order, at plausible numbers, and nothing on screen claims more
freshness than the data has.

### Phase 1 — Make the data true (1–2 weeks)

| Step | Detail |
| --- | --- |
| 1.1 | Replace USDA enrichment with chain-published nutrition, one brand at a time, biggest first. Match on the chain's own item identity, never on fuzzy name similarity. |
| 1.2 | Build the verification harness (§2.3): plausibility rules, per-source row-count deltas, duplicate-tuple detection, domain allowlist. Runs on every ingest and fails the run loudly. |
| 1.3 | Manually verify the top ~30 items per brand (§2.4). This is the set users actually see. |
| 1.4 | Record price provenance properly: source, observed date, national-average vs location-specific. Surface it. |
| 1.5 | Backfill nutrition for the 261 items that have none, or mark them ineligible so they cannot rank. |

**Done when:** every one of the 16 brands passes the harness, and a spot check of
20 random items against the chain's own published nutrition agrees.

### Phase 2 — Ship the menu ranking (1–2 weeks)

This is where the product becomes useful.

| Step | Detail |
| --- | --- |
| 2.1 | `get_top_items` RPC: rank `menu_items` by protein/$, calories/$ and lean score, filtered to eligible food, with brand and location joins. Mirrors `get_top_deals`' shape so the client reuses `DealCard`. |
| 2.2 | Home becomes item-ranked by default. Deals become a badge on an item and a separate filter, not the whole corpus. |
| 2.3 | Wire search to the item corpus, and populate `search_aliases` (whopper, big mac, frosty, baconator). The scoring function already exists. |
| 2.4 | Brand pages: "Best value at Taco Bell", ranked, linkable. |
| 2.5 | Deal detail keeps working; a deal now shows the item it discounts and what that does to the metric. |

**Done when:** searching "chicken" returns a ranked list of real chicken items
across 16 brands with correct numbers, and every screen has content on it.

### Phase 3 — Kill the laptop dependency (3–5 days)

| Step | Detail |
| --- | --- |
| 3.1 | Scheduled ingestion in GitHub Actions (free, already where the code is). Menu scrapers weekly, deal scrapers daily. |
| 3.2 | Every run writes a `parser_runs` row: source, counts, duration, pass/fail against the Phase 1 harness. The table already exists. |
| 3.3 | Alert on failure and on silence — a source that returns zero twice running is broken, not empty. |
| 3.4 | Fixture tests: saved HTML per source, so a parser breaking is a red build rather than an empty database. |

**Done when:** you can not touch the repo for a month and the data stays fresh,
or you find out why within a day.

### Phase 4 — Make the web app act like a website (1–2 weeks)

| Step | Detail |
| --- | --- |
| 4.1 | Public browsing with no account. Search, rank, brand pages, deal detail — all readable signed out. Sign-in only for saving. |
| 4.2 | Prerendered HTML for indexable routes — brand pages, deal pages, the home ranking. Either a small static generator against the same RPCs, or Flutter's HTML renderer for those routes. |
| 4.3 | Real Open Graph tags per deal and brand, so a shared link previews. |
| 4.4 | Custom domain, sitemap, robots.txt. |
| 4.5 | Retire the FastAPI backend and the social layer, or move them behind a flag. ~90KB of unused code and a whole navigation tab. |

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
  users. §3.
- The FastAPI backend. It has diverged from a product it does not serve.
- Chasing more deal chains. More of a corpus that cannot be ranked is not
  progress. Chains earn a deal scraper once their promos name a specific item at
  a specific price.

---

## 6. Decisions that are yours

1. **Is the product "deals" or "value"?** This plan assumes value — rank the
   menu, deals modify it. If it must stay deals-first, Phase 2 changes shape and
   the honest ceiling is a few dozen rows per week.
2. **How wide, how deep?** 16 brands shallow and shaky, or 5 brands genuinely
   correct? Phase 1 is cheaper and the result more defensible at 5.
3. **National averages or local prices?** Phase 5 is real work. The alternative
   is to say "national average" in the UI and drop "near you" from the pitch.
4. **Does the social layer come back?** If yes it belongs after a native app,
   not before.
5. **Lean score bounds** — still open from the design plan, and it gets worse
   with an item corpus: the scale was picked for deals.
