# Franchise Data Pipeline

This document is the exact operating procedure for adding a new franchise to FoodDeals.

The goal is to move a chain from:

- public source pages
- public menu pages
- nutrition sources
- price sources

to:

- normalized local raw snapshots
- normalized deal JSON
- normalized menu/nutrition/price rows
- linked deal items against canonical menu items
- evaluated deal options with value and macro metrics

This is the franchise checklist we should follow every time.

## Pipeline Order

Set up a franchise in this order:

1. Source inventory
2. Deal scraper
3. Deal parser
4. Menu scraper
5. Nutrition enrichment
6. Price enrichment
7. Text normalization
8. Database write
9. Deal-to-menu linking
10. Deal evaluation and ranking
11. Visual/manual QA
12. Franchise sign-off

Do not skip ahead. If a chain has weak source quality, no downstream step will save it.

## What Lives Where

Core folders:

- deal scraper sources and fetchers:
  - [scrapers/foodeals/scrapers/franchises](/Users/aadit/Downloads/foodeals/scrapers/foodeals/scrapers/franchises)
- menu/nutrition/price scrapers:
  - [scrapers/foodeals/scrapers/franchises/menu_scrapers](/Users/aadit/Downloads/foodeals/scrapers/foodeals/scrapers/franchises/menu_scrapers)
- deal parser layer:
  - [parser/foodeals_parser/chains](/Users/aadit/Downloads/foodeals/parser/foodeals_parser/chains)
- DB write + classification:
  - [scrapers/foodeals/db_writer.py](/Users/aadit/Downloads/foodeals/scrapers/foodeals/db_writer.py)
- deal linking + evaluation:
  - [scrapers/foodeals/deal_linker.py](/Users/aadit/Downloads/foodeals/scrapers/foodeals/deal_linker.py)
- nutrition client:
  - [scrapers/foodeals/usda_client.py](/Users/aadit/Downloads/foodeals/scrapers/foodeals/usda_client.py)
- CLI entrypoints:
  - [scrapers/foodeals/cli.py](/Users/aadit/Downloads/foodeals/scrapers/foodeals/cli.py)

Local output folders:

- raw deal source snapshots:
  - `/Users/aadit/Downloads/foodeals/scrapers/data/raw/<chain>/<crawl_id>/`
- normalized deal outputs:
  - `/Users/aadit/Downloads/foodeals/scrapers/data/normalized/<chain>/`

## Step 1: Source Inventory

For each franchise, make a source inventory before writing code.

Track these source classes separately:

- `deal sources`
  - official offers page
  - coupon page
  - rewards page
  - promo/news page
  - embedded JSON in public pages
- `menu sources`
  - official menu page
  - official nutrition page
  - public item detail pages
- `price sources`
  - official public menu prices if available
  - public menu pages with visible prices
  - fallback third-party price aggregators only if needed
- `nutrition sources`
  - USDA FoodData Central
  - chain-published nutrition PDFs/pages if needed later

For every source candidate, decide:

- is it official or third-party
- does it expose current active data
- is it static HTML, embedded JSON, or client-rendered
- does it need cookies, geo, or browser context
- does it expose item names cleanly enough for linking
- is it trustworthy enough for production

Output of this step:

- a short note with chosen URLs
- a confidence level per URL
- a note on what each source is used for

## Step 2: Deal Scraper Setup

Every chain gets its own deal scraper module.

Create or update:

- `scrapers/foodeals/scrapers/franchises/<chain>.py`

The scraper’s job is only to:

- fetch raw source material
- write raw snapshots
- pass `RawSourceDocument` objects into the parser

It should not contain heavy business logic.

The scraper must save every fetched source locally:

- HTML or JSON body
- metadata sidecar
- crawl id

Required outputs:

- `scrapers/data/raw/<chain>/<crawl_id>/<source>.html`
- `scrapers/data/raw/<chain>/<crawl_id>/<source>.metadata.json`

Rules:

- prefer plain HTTP fetch first
- use browser/API-context fetch only when static fetch is insufficient
- never let downstream code depend on live HTML

## Step 3: Deal Parser Setup

Every chain gets its own parser module.

Create or update:

- `parser/foodeals_parser/chains/<chain>.py`

Parser contract:

- input: `RawSourceDocument`
- output: `DealRecord[]`

Parser responsibilities:

- extract deals from raw HTML/JSON
- reject stale or fake marketing content
- turn raw promo text into structured deal fields

Preferred parsing order:

1. embedded structured data that is current and trustworthy
2. chain-specific selectors
3. controlled heuristics
4. return zero deals rather than weak guesses

Required parsed deal fields:

- `title`
- `summary`
- `price_text`
- `offer_text`
- `terms`
- `source_url`
- `source_name`
- `confidence`
- `deal_type`
- `deal_items`
- `conditions`
- `requires_app`
- `requires_loyalty`
- `requires_new_user`
- `min_purchase_amount`
- `minimum_quantity`
- `effective_price_amount`
- `headline_price_amount`

Common deal item roles:

- `discounted_item`
- `eligible_item`
- `included_item`
- `choice_item`

Common condition types:

- app only
- loyalty required
- new user only
- one time use
- minimum purchase
- equal or lesser value
- breakfast only
- delivery excluded
- participating locations only
- coupon required

## Step 4: Menu Scraper Setup

Every chain that will be evaluated needs a menu scraper.

Create or update:

- `scrapers/foodeals/scrapers/franchises/menu_scrapers/<chain>_menu.py`

The menu scraper should return menu items with:

- item name
- category
- price if found
- calories, protein, carbs, fat, serving size if found

The menu scraper should be written to gather:

1. canonical menu item names
2. visible prices
3. nutrition-enrichment queries

For most chains in this repo, menu/nutrition flow uses:

- public menu extraction
- then USDA enrichment through [usda_client.py](/Users/aadit/Downloads/foodeals/scrapers/foodeals/usda_client.py)

Important exception:

- some chains may rely on a different public nutrition source or chain-specific workaround

## Step 5: Nutrition Enrichment

Nutrition enrichment is a separate concern from menu scraping.

Current default path:

- query USDA FoodData Central using [usda_client.py](/Users/aadit/Downloads/foodeals/scrapers/foodeals/usda_client.py)

Rules:

- canonical item name is the input
- brand name should be included in search when possible
- missing nutrition is allowed
- bad nutrition should not be forced into DB

Important nuance:

- USDA data may be per 100g rather than per serving
- the source/basis must be preserved in DB

Output fields we care about:

- calories
- protein_g
- carbs_g
- fat_g
- serving_size_g
- nutrition basis / provenance

## Step 6: Price Enrichment

Price enrichment is separate from nutrition.

For each chain, document exactly where price comes from:

- official public source if possible
- fallback aggregator only when necessary

Rules:

- price should be item-level when possible
- combo/bundle prices belong to deals, not canonical menu items
- national average price is acceptable as a fallback but should be treated as lower-confidence than official price

Price matching should use:

1. exact normalized item name
2. alias resolution
3. fuzzy fallback only when exact/alias fail

The menu scraper must clearly indicate when:

- price is exact
- price is fuzzy matched
- price is missing

## Step 7: Text Normalization

Text normalization is required before we write or link anything.

Normalize consistently across:

- scraped titles
- item names
- menu item names
- alias names
- deal item text

At minimum, normalization should:

- lowercase for comparison
- collapse whitespace
- strip trademarks and noisy punctuation where appropriate
- normalize separators
- remove duplicate markup artifacts

There are two different normalization goals:

- `display normalization`
  - keep user-facing text readable
- `matching normalization`
  - make item names linkable

Deal parser normalization is handled in:

- [parser/foodeals_parser/base.py](/Users/aadit/Downloads/foodeals/parser/foodeals_parser/base.py)

Menu/deal linking normalization is handled in:

- [scrapers/foodeals/deal_linker.py](/Users/aadit/Downloads/foodeals/scrapers/foodeals/deal_linker.py)

Do not use one raw string for every purpose.

## Step 8: Local Normalized Outputs

Before touching the database, every scrape must produce inspectable local outputs.

Deal outputs:

- `/Users/aadit/Downloads/foodeals/scrapers/data/normalized/<chain>/<crawl_id>.json`
- `/Users/aadit/Downloads/foodeals/scrapers/data/normalized/<chain>/latest.json`

These files are the handoff contract between:

- fetching
- parsing
- visual QA
- DB import

The normalized output should always be reviewable before we trust the chain.

## Step 9: Database Write

Once deal and menu outputs are acceptable, write them into the database.

Commands:

```bash
cd /Users/aadit/Downloads/foodeals
source .venv/bin/activate
python -m foodeals.cli scrape --chain <chain> --write-db
python -m foodeals.cli menu --chain <chain> --write-db
```

DB write responsibilities live in:

- [db_writer.py](/Users/aadit/Downloads/foodeals/scrapers/foodeals/db_writer.py)

What gets written:

- brands
- deals
- raw deal metadata fields
- structured deal items
- structured deal conditions
- tags
- menu items
- menu nutrition
- menu price observations
- item classification fields

## Step 10: Deal-to-Menu Linking

This is the step that makes deal recommendations intelligent instead of text-only.

Goal:

- map parsed `deal_items.item_name_text` to canonical `menu_items`

This happens in:

- [deal_linker.py](/Users/aadit/Downloads/foodeals/scrapers/foodeals/deal_linker.py)

Linking order:

1. exact normalized match
2. manual alias match
3. representative alias match
4. fuzzy brand-scoped fallback

This step should write or use:

- `menu_item_aliases`
- resolved `deal_menu_items`
- resolution method and confidence

Important rules:

- preserve unresolved items instead of guessing blindly
- use representative aliases only when the product meaning is clear
- keep beverage proxies and nutrition proxies explicit

## Step 11: Deal Evaluation and Ranking

Once deals are linked to menu items, compute evaluated options.

Command:

```bash
cd /Users/aadit/Downloads/foodeals
source .venv/bin/activate
python -m foodeals.cli evaluate-deals --chain <chain>
```

This step computes:

- out-of-pocket price
- regular total price
- savings
- calories
- protein
- protein per dollar
- calories per dollar
- protein per calorie
- completeness/confidence

Evaluation responsibilities:

- enumerate valid deal options
- handle bundle choices
- handle free-item deals
- handle add-on price deals
- apply guardrails for unrealistic baskets
- classify which items count for protein ranking

Output tables include:

- `deal_evaluated_options`
- `deal_evaluated_option_items`

## Step 12: Analyze and QA

Every franchise must pass both automated and manual review.

### CLI smoke checks

```bash
cd /Users/aadit/Downloads/foodeals
source .venv/bin/activate
python -m foodeals.cli smoke-test
python -m foodeals.cli scrape --chain <chain>
python -m foodeals.cli menu --chain <chain>
python -m foodeals.cli evaluate-deals --chain <chain>
```

### Visual QA

Use the local visualizer to inspect:

- raw source snapshots
- normalized deal JSON
- structured conditions
- structured deal items
- evaluated options

### What to verify manually

- real active deals exist
- no stale promotions leak through
- item names are explicit enough to resolve
- one-time/app/loyalty/coupon conditions are preserved
- prices look plausible
- nutrition is not obviously broken
- evaluated options are realistic
- protein rankings are not driven by nonsense beverages or spam baskets

## Franchise Sign-Off Checklist

A franchise is only ready when all of these are true:

- deal sources are documented
- raw snapshots are saved locally
- parser returns real current deals
- stale/non-deal content is rejected
- menu items exist for the chain
- nutrition coverage is acceptable for core items
- price coverage is acceptable for core items
- text normalization is stable
- DB write succeeds
- at least the important deal items resolve to canonical menu items
- `evaluate-deals` produces plausible option sets
- visualizer output looks trustworthy

## Exact Commands We Use

List configured chains:

```bash
cd /Users/aadit/Downloads/foodeals
source .venv/bin/activate
python -m foodeals.cli list
```

Run one chain’s deal scrape:

```bash
python -m foodeals.cli scrape --chain <chain>
```

Run one chain’s menu/nutrition/price pass:

```bash
python -m foodeals.cli menu --chain <chain>
```

Write deals to DB:

```bash
python -m foodeals.cli scrape --chain <chain> --write-db
```

Write menu rows to DB:

```bash
python -m foodeals.cli menu --chain <chain> --write-db
```

Compute evaluated deal options:

```bash
python -m foodeals.cli evaluate-deals --chain <chain>
```

Run all scrapers once:

```bash
python -m foodeals.cli smoke-test
```

## Practical Rules

- one scraper per franchise
- one parser per franchise
- keep fetch, parse, and evaluate separate
- store raw before parsing
- write normalized JSON before DB import
- treat price, nutrition, and deals as separate data products
- never let deal text directly power recommendations without linking to canonical menu items
- return zero deals rather than fake ones
- prefer a missing field over a wrong field

## Current Repo Pattern

When adding a new franchise, the default path should be:

1. create the deal scraper
2. create the deal parser
3. get local raw and normalized outputs working
4. create the menu scraper
5. enrich with nutrition and price
6. write menu rows to DB
7. write deals to DB
8. add alias seeds if needed
9. run `evaluate-deals`
10. inspect in the visualizer

That is the franchise setup pipeline we should follow every time.
