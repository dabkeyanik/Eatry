# foodeals

This repo starts with the deal-sourcing layer for a local fast-food deals app.

The current shape is:

- one BeautifulSoup-based scraper module per franchise
- isolated raw page snapshots for debugging parser changes
- isolated normalized JSON deal outputs for downstream API/database work

Core folders:

- `foodeals/` holds the Python package
- `data/raw/` stores fetched HTML by franchise and crawl id
- `data/normalized/` stores parsed deal records by franchise and crawl id
- `docs/` holds architecture notes

## Install

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

## List supported scrapers

```bash
python3 -m foodeals.cli list
```

## Run one scraper

```bash
python3 -m foodeals.cli scrape --chain wendys
```

## Run all scrapers

```bash
python3 -m foodeals.cli scrape --chain all
```

The first implementation priority is correct data isolation:

- every fetch gets a raw HTML snapshot
- every parse writes a normalized JSON file
- every franchise can evolve independently without breaking the others
