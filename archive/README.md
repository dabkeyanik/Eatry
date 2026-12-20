# archive/

Code that is kept for reference but is not part of the running product.
Nothing here is deployed, scheduled, or imported by `scrapers/`, `website/`
or `food_deals/`.

- **`fastapi-backend/`**: an early REST API that reimplemented the ranking
  logic. The app never called it; the live product talks to Supabase RPCs
  directly. Its README describes an older schema (`restaurants`,
  `item_prices`, per-app pricing) that doesn't match the live database.
  `scripts/backfill_brand_locations.py` is the one script here with
  ongoing value (it loads `brand_locations` for "near you" search). It
  reads `DATABASE_URL` from the environment, so export it before running.
- **`visualizer/`**: a local debugging page for scraped deal data.
- **`recommendation_engine_tests/`**: an early prototype of the ranking
  logic, superseded by `get_top_items` (see `planning/architecture.md`).
