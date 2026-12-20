# backend/

Despite the name, this folder holds no running server. It has two things
the rest of the repo reads:

- **`.env`**: local credentials (`DATABASE_URL`, `USDA_API_KEY`, ...) for
  `scrapers/` and `website/generate.py`. Gitignored. Copy `.env.example`.
  CI gets the same values from GitHub Actions secrets.
- **`schema.sql`**: the reference schema. The live Supabase database is the
  source of truth; `supabase/migrations/` is its change history.

The FastAPI server that used to live here was never used by the app and
now sits in `archive/fastapi-backend/`.
