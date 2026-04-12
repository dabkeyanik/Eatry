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
| `restaurants` | Get-or-created by chain name |
| `menu_items` | Upserted by `(restaurant_id, name)` |
| `item_prices` | Upserted — price applied to every known delivery app |
| `deals` | Deleted then reinserted each run so expired promos are cleared |
| `nutrition` | Not written by deal scrapers |

## Menu scrapers (full menu + nutrition + prices)

### Run and write to database

```bash
# McDonald's
python3 -m foodeals.cli menu --chain mcdonalds --write-db

# All supported chains
python3 -m foodeals.cli menu --chain all --write-db
```

Dry run (no DB write — prints item/nutrition/price counts):

```bash
python3 -m foodeals.cli menu --chain mcdonalds
```

### What gets written (menu)

| Table | Behaviour |
|-------|-----------|
| `restaurants` | Get-or-created by chain name |
| `menu_items` | Upserted by `(restaurant_id, name)` — category updated on conflict |
| `nutrition` | Upserted by `menu_item_id` — all fields updated on conflict |
| `item_prices` | Upserted by `(menu_item_id, app_id)` — price updated on conflict |
| `deals` | Not written by menu scrapers |

The menu scraper is safe to re-run at any time — all writes are idempotent upserts.

## Resetting and repopulating the database

### Soft reset (recommended) — clear chain data, keep app seeds

Run this in the Supabase SQL editor. It removes all restaurant data and cascades
to `menu_items`, `item_prices`, `nutrition`, and `deals`. The `apps` table
(DoorDash, Uber Eats, Grubhub) is left intact.

```sql
TRUNCATE restaurants CASCADE;
```

Then repopulate:

```bash
python3 -m foodeals.cli menu --chain mcdonalds --write-db
```

### Full reset — clear everything including apps

If you also truncate `apps`, you must reseed it before running the scraper,
otherwise `item_prices` will come back empty (the scraper reads app IDs from
the DB and skips price writes if none are found).

```sql
TRUNCATE apps CASCADE;  -- also clears all dependent tables
```

Reseed apps by re-running the database initialisation script:

```bash
cd ../backend
python init_db.py
```

Then repopulate:

```bash
cd ../scrapers
python3 -m foodeals.cli menu --chain mcdonalds --write-db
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
