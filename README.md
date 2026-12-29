# Eatry

**Which fast-food item gets you the most protein for your money?** Eatry ranks
menu items across 23 US chains by protein per dollar, calories per dollar,
lean protein (calories per gram of protein), and lean protein per dollar
(calories per gram times dollars per gram of protein). It uses the chains' own nutrition
disclosures and prices that account for any active deal.

**Live:** [eatry-web.onrender.com](https://eatry-web.onrender.com): the
[full ranking](https://eatry-web.onrender.com/items/), a page per chain,
ranked deals, and the [Flutter app](https://eatry-web.onrender.com/app/).

![Tests](https://github.com/dabkeyanik/Eatry/actions/workflows/test.yml/badge.svg)
![Daily data refresh](https://github.com/dabkeyanik/Eatry/actions/workflows/scrape-deals.yml/badge.svg)
![Flutter app](https://github.com/dabkeyanik/Eatry/actions/workflows/flutter.yml/badge.svg)

**Engineering write-up:** [How Eatry is built](https://eatry-web.onrender.com/built/)

![Eatry homepage: best protein, calories and lean score per dollar across 23 chains](docs/home.png)

---

## What it does

- **Tells you what to order where you're standing.** Open
  [`/here/`](https://eatry-web.onrender.com/here/) inside a restaurant: it
  looks up the chains' stores around you live from OpenStreetMap, works out
  which one you're in (or takes a ZIP code), then shows the most protein (or calories) your budget buys there, as an order
  a counter will actually ring up. It can be added to your phone's home
  screen and opens with no signal.
- **Reads a menu board from a photo.** At a store whose prices differ from
  the typical price (or a restaurant it doesn't cover), snap the board:
  a Supabase Edge Function sends it to a free vision model on OpenRouter for
  schema-checked JSON, and the browser matches each line to the menu and
  checks its arithmetic before ranking anything.
- **Ranks items, not coupons.** A deal is a modifier on an item: each item is
  priced at the cheaper of its menu price and its best qualifying single-item
  deal. A "Free Big Mac with $1 purchase" ranks as a $1 Big Mac. Before this
  was fixed, it ranked at the $8.29 menu price, and the best value in the
  database was invisible to its own "best value" sort.
- **Labels how much to trust each number.** Nutrition is either
  *confirmed* (the chain's own published figures, fetched live) or
  *estimated* (a hand-checked third-party source, used only where a chain
  publishes nothing). Both rank, labeled differently. Prices are labeled as
  typical US prices with the date they were last checked.
- **Location-aware.** Rankings can be limited to chains with a location
  within a radius of you (a distance filter inside the ranking query).
- **Budget basket.** Give it a budget and a goal (protein or calories), and
  it picks the best combination of distinct items that fits. Each deal
  prices one item, breakfast and the main menu are never mixed, and prices
  over 60 days old are left out.

## The app

<p>
  <img src="docs/app-home.png" width="300" alt="Eatry app home: every item ranked by lean protein, with typical prices and the month they were checked">
  &nbsp;
  <img src="docs/app-walk-in.png" width="300" alt="Eatry app walk-in screen at McDonald's: best order under $10 for protein, 62 g for $9.78, with buttons to read the menu board or scan a receipt">
</p>

A Flutter app ([web](https://eatry-web.onrender.com/app/), Android) with the
same rankings and the same walk-in screen as the site:
[`/app/here?chain=mcdonalds`](https://eatry-web.onrender.com/app/here?chain=mcdonalds)
opens it at a chain. It finds the store, scales prices to the city, builds
the best order for a budget, and reads menu-board and receipt photos.

- **One rule set, two languages, one set of answers.** The walk-in and photo
  rules are JavaScript on the site and Dart in the app. A script runs the
  site's JavaScript on 86 cases (`scrapers/tests/fixtures/make_*_cases.js`)
  and saves its answers; pytest checks the site still gives them, and the
  Flutter suite checks the Dart port does. A rule can't change on one side
  without a test failing.
- **No local Flutter needed.** Every change is analyzed, tested (200+
  widget and unit tests) and built for web on GitHub Actions before it
  reaches `main`, and each run also builds an Android APK. Pushing an
  `app-v*` tag publishes one as a release:
  **[download the latest APK](https://github.com/dabkeyanik/Eatry/releases/latest)**
  (signed with a development key, so not through Google Play).

## How it works

```mermaid
flowchart LR
  subgraph Sources
    A[Chain nutrition pages & PDFs]
    B[Drive Thru Index prices<br/>+ price survey + menu-board photos]
    C[Chain deal pages]
  end
  subgraph "scrapers/ (Python, GitHub Actions)"
    N[Nutrition pipeline<br/>fetch → link → verify → write]
    M[Menu + price scrapers<br/>weekly]
    D[Deal scrapers + evaluator<br/>daily]
  end
  DB[(Supabase Postgres<br/>get_top_items RPC)]
  W[website/<br/>static SEO site, regenerated daily]
  F[food_deals/<br/>Flutter web app]
  H[/here/ walk-in page<br/>OSM store lookup · local prices · photo reading/]
  A --> N --> DB
  B --> M --> DB
  C --> D --> DB
  DB --> W
  DB --> F
  W --> H
```

| Area | What's there |
|---|---|
| `scrapers/` | Python package `foodeals`: 22 active menu/price scrapers (most on one shared price-page parser), 10 deal scrapers, a deal evaluation engine (BOGO, fixed price, free item, mix-and-match), and a per-chain nutrition pipeline. CLI: `python -m foodeals.cli --help`. |
| `supabase/migrations/` | Schema history, including `get_top_items`, the ranking RPC (deal-adjusted price, confidence gate, radius filter). |
| `website/` | Static HTML generated from the database by `generate.py`: a page per chain, deal and ranking, plus a sitemap. Crawlable, unlike a canvas-rendered app. |
| `food_deals/` | Flutter app for web (served at `/app`) and Android: search, location-aware ranking, basket builder, and the walk-in screen (`lib/walk_in/`), with photo reading. |
| `scrapers/foodeals/prices/` | Weekly typical prices from Drive Thru Index for 19 chains, matched to Eatry's items through reviewed match files (`data/dti/`). |
| `.github/workflows/` | Daily deal scrape + site rebuild, weekly menu and price refresh, freshness check, tests on every push. |
| `planning/` | `architecture.md` (current state, in depth) and `product-roadmap.md` (decision history). |

![Full ranking: every item across all chains, sortable by four metrics](docs/items.png)

## Engineering decisions worth reading

- **The nutrition linker never guesses.** It matches a published nutrition
  row to a menu item only on an exact canonical key, a recorded alias, or an
  identical token set. Anything ambiguous is refused. This replaced a USDA
  lookup that had fuzzy-matched one food onto sixteen unrelated items.
  Every row also passes an Atwater check (4·protein + 4·carbs + 9·fat ≈
  calories) before it's written.
- **Price matching refuses to change the item.** A fuzzy price match may add
  one word ("Spicy Chicken" → "Spicy Chicken Sandwich") but never drop one,
  so a "Spicy Chicken Caesar" salad can't take the sandwich's price.
  Regression tests pin each case that once went wrong.
- **Typical prices, picked on purpose.** Drive Thru Index reads prices from
  each chain's own ordering app, daily, for thousands of stores. Eatry
  doesn't average them all (airports and toll roads would skew it): each
  week it picks stores whose overall menu is within 3% of the chain's
  national typical level, takes the median per item across five of them,
  and dates it with the day DTI checked. Item names are matched once by
  hand into reviewed files, using calories to pin the size (Chick-fil-A
  Nuggets at 250 cal is the 8-count), and a price that jumps more than
  1.8× is held back unless that jump was reviewed.
- **Failures have to be loud.** Every scraper run is logged per chain, and
  `check-freshness` fails the scheduled job when a source breaks or goes
  quiet. A failed scheduled run opens a GitHub issue (which emails the
  owner), and the next successful run closes it. Sources known to be empty are reported but don't fail the job.
  Generated pages carry their data date, and if it's more than 10 days old
  they say so on screen.
- **"Where am I" is a question it's allowed to not answer.** Phone GPS
  indoors is often off by tens of meters, and food courts put chains side by
  side, so `/here/` only says "You're at McDonald's" when one chain is
  clearly closest and the phone's accuracy is good. Otherwise it asks.
  Stores are found by each chain's Wikidata ID, not by name, and only
  around the user, so there's no nationwide store list to load or keep
  fresh.
- **Bugs get written down, not just fixed.** `planning/architecture.md`
  records each data bug with its evidence: Wendy's half/full salad prices,
  Carl's Jr. holding Hardee's menu, the McDonald's TLS-fingerprint block.

## Running it

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e . pytest
python -m pytest scrapers/tests            # no network or database needed
```

Scraping and site generation need `backend/.env` with `DATABASE_URL` and
`USDA_API_KEY` (copy `backend/.env.example`):

```bash
python -m foodeals.cli menu --chain wendys          # dry run, prints items + prices
python -m foodeals.cli check-freshness              # what's stale or broken
python website/generate.py                          # rebuild the static site
```

## Known limits

- Prices are typical US prices, not a specific store's. For 19 chains
  they come weekly from [Drive Thru Index](https://drivethruindex.com/)
  (205 of 322 ranked items); the rest, including all of McDonald's, Subway
  and Panera, still come from a third-party price survey. The walk-in page
  scales them to the user's city with DTI's per-city price levels, and users
  can correct a store from its menu board.
- Hardee's gets only 2 fresh prices: DTI's Hardee's menus lack the
  Thickburgers and biscuits, and the old price source now lists Carl's
  Jr.'s menu, so its own scrape stays paused.
- Taco Bell's current deals are "build your own" boxes with no fixed
  contents, so they're listed but not ranked.
- `archive/` holds retired prototypes, including an early FastAPI server
  the app never used.
