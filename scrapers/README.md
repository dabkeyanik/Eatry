# foodeals scrapers

Everything related to scraping lives in this `scrapers/` folder.

The pipeline has two layers:

- **Deal scrapers** — fetch active promotions from franchise websites (e.g. Wendy's)
- **Menu scrapers** — fetch the full menu with nutrition (USDA FoodData Central) and prices (fastfoodmenuprices.com)

Core folders:

- `foodeals/` — the Python package
- `data/raw/` — raw HTML snapshots per franchise and crawl ID
- `data/normalized/` — parsed deal records per franchise and crawl ID
- `docs/` — architecture notes
- `supported-franchises.txt` — current franchise scope
- `../parser/` — parsing layer that turns raw HTML into deal records

## Install

Run these from the repository root:

```bash
python3 -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -e .
```

Requires `backend/.env` to exist with at least:

```
DATABASE_URL=postgresql://...
USDA_API_KEY=...
```

## List supported scrapers

```bash
python3 -m foodeals.cli list
```

## Deal scrapers (promotions)

### Run one chain (local JSON only)

```bash
python3 -m foodeals.cli scrape --chain wendys
```

### Run all chains (local JSON only)

```bash
python3 -m foodeals.cli scrape --chain all
```

### Scrape deals and write to database

```bash
python3 -m foodeals.cli scrape --chain wendys --write-db
python3 -m foodeals.cli scrape --chain all --write-db
```

### What gets written (deals)

| Table | Behaviour |
|-------|-----------|
| `brands` | Get-or-created by chain name |
| `menu_items` | Upserted by `(brand_id, canonical_key)` |
| `menu_item_price_observations` | Upserted by `(menu_item_id, source)` |
| `deals` | Deleted then reinserted each run so expired promos are cleared |
| `menu_item_nutrition` | Not written by deal scrapers |

## Menu scrapers (full menu + nutrition + prices)

### Supported chains

| Slug | Chain |
|------|-------|
| `mcdonalds` | McDonald's |
| `burger_king` | Burger King |
| `wendys` | Wendy's |
| `jack_in_the_box` | Jack in the Box |
| `whataburger` | Whataburger |
| `sonic` | Sonic Drive-In |
| `carls_jr` | Carl's Jr. |
| `hardees` | Hardee's |
| `dominos` | Domino's |

### Run one chain

```bash
python3 -m foodeals.cli menu --chain sonic
```

Prints item/nutrition/price counts. No DB write.

### Run one chain and write to database

```bash
python3 -m foodeals.cli menu --chain sonic --write-db
```

### Run all chains and write to database

```bash
python3 -m foodeals.cli menu --chain all --write-db
```

### What gets written (menu)

| Table | Behaviour |
|-------|-----------|
| `brands` | Get-or-created by chain name |
| `menu_items` | Upserted by `(brand_id, canonical_key)` — category updated on conflict |
| `menu_item_nutrition` | Upserted by `menu_item_id` — all nutrition fields updated on conflict |
| `menu_item_price_observations` | Upserted by `(menu_item_id, source)` — price updated on conflict |
| `deals` | Not written by menu scrapers |

Menu scrapers are safe to re-run at any time — all writes are idempotent upserts.

## Deleting menu scraper data

### Delete data for one chain

Run in the Supabase SQL editor. Replace `'Sonic Drive-In'` with the chain name
as written in the `brands` table (`McDonald's`, `Burger King`, `Wendy's`,
`Jack in the Box`, `Whataburger`, `Sonic Drive-In`, `Carl's Jr.`, `Hardee's`).

```sql
DELETE FROM brands WHERE name = 'Sonic Drive-In';
```

Deleting a brand cascades automatically to `menu_items`, `menu_item_nutrition`,
and `menu_item_price_observations` via foreign key constraints.

### Delete all menu scraper data (keep schema intact)

Clears every brand and all dependent menu data. Seed rows for `platforms` and
`tags` are not affected.

```sql
TRUNCATE brands CASCADE;
```

### Re-populate after a delete

Run whichever chains you cleared:

```bash
# One chain
python3 -m foodeals.cli menu --chain sonic --write-db

# All chains
python3 -m foodeals.cli menu --chain all --write-db
```

## Smoke test

Fetches all deal scrapers and reports errors without writing anything:

```bash
python3 -m foodeals.cli smoke-test
```

## Data isolation guarantees

- Every fetch gets a raw HTML snapshot in `data/raw/`
- Every parse writes a normalized JSON file in `data/normalized/`
- Every franchise can evolve independently without breaking others
- All DB writes are upserts — safe to re-run without creating duplicates
