# Visualizer

Local browser viewer for scraper and parser output.

It reads directly from:

- `scrapers/data/raw`
- `scrapers/data/normalized`

This is intentionally file-based for now so we can inspect pipeline output before a database layer exists.

## Run

```bash
python3 visualizer/viewer_server.py
```

Then open:

```text
http://127.0.0.1:8123
```

## What it shows

- all chains with latest deal counts
- crawl history per chain
- parsed deal cards
- full normalized JSON payload
- raw source snapshots and metadata

Later, the viewer can switch from filesystem reads to database reads without changing the browser UI much.
