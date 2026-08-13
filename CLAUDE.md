# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

Eatry (`food_deals/`) — a Flutter web/mobile app that ranks fast-food menu
items by protein-per-dollar, calories-per-dollar, and protein-per-calorie
("Lean Protein", shown as calories-per-gram-of-protein — lower is leaner),
with location-aware search. A deal is a modifier on an item (a badge), not
the thing being browsed.

Read `planning/architecture.md` first for the full current-state picture —
data model, the ranking RPC, the nutrition pipeline, brand coverage. Read
`planning/product-roadmap.md` for the historical decision log of how the
product got here; it predates this session's location-aware search,
no-login browsing, and six brand-widening additions, so trust
`architecture.md` over it for "what is true today," and treat the roadmap
as the "why."

## Commands

### Scrapers / nutrition pipeline (Python, `scrapers/`)

Run from the repository root:

```bash
python -m venv venv && venv/Scripts/activate      # Windows; source venv/bin/activate elsewhere
pip install -e .
```

Needs `backend/.env` with `DATABASE_URL` and `USDA_API_KEY` (see
`scrapers/README.md`).

```bash
python -m foodeals.cli list                                    # configured scrapers
python -m foodeals.cli scrape --chain wendys [--write-db]       # deal scraper, one chain
python -m foodeals.cli menu --chain sonic [--write-db]          # full menu + USDA fallback nutrition + price
python -m foodeals.cli nutrition --chain wendy_s [--verbose] [--apply]   # dry run unless --apply
python -m foodeals.cli audit                                     # read-only plausibility report
python -m foodeals.cli audit-fix [--apply]                       # null out implausible nutrition rows
python -m foodeals.cli check-freshness                           # flag broken/silent scrapers, exit 1 if any
python -m foodeals.cli smoke-test                                 # fetch all deal scrapers, no DB write
```

`nutrition --chain <x>` needs the chain registered in `scrapers/foodeals/
nutrition/__init__.py`'s `NUTRITION_SOURCES` — `--chain` takes that dict's
key, which is not always the same string as the brand's DB slug.

Tests: `python -m pytest scrapers/tests/`.

### Flutter (`food_deals/`)

```bash
cd food_deals
flutter pub get
flutter test                              # widget/unit tests
flutter test test/home_screen_test.dart   # a single file
flutter analyze
flutter run -d chrome                     # local dev
flutter build web                         # what Render deploys — tool/render_build.sh
```

### Database

No local database — everything reads/writes the live Supabase project
directly, via `backend/.env`'s `DATABASE_URL`. Migrations live in
`supabase/migrations/`; nothing applies them automatically. If `supabase
login` hasn't been run in this environment (check `supabase projects
list`), don't use `supabase db push` — it will try to apply every pending
migration, not just the new one. Apply a single file directly instead:
connect with `psycopg2` using `DATABASE_URL` from `backend/.env`, then
execute that one `.sql` file's contents. Read-only queries against the
live DB (checking current state) work the same way and are the fastest
way to verify a change before writing it.

## Architecture

Three code areas that look unrelated but connect a specific way — full
detail in `planning/architecture.md`:

- **`food_deals/`** (Flutter) talks **directly to Supabase** — RPCs
  (`get_top_items`, `get_top_deals`, `get_deal_detail`,
  `get_nearby_restaurants`), one edge function, a few direct table reads.
  This is the only thing actually deployed (Render, auto-builds `main` on
  every push).
- **`backend/`** (FastAPI) is a **parallel, unused REST API** — the same
  ranking logic reimplemented, never called by the app. Its own README
  describes a different, older schema (`restaurants`, `item_prices`,
  per-app pricing via DoorDash/Uber Eats) that does not match what's live
  — don't trust it for current schema or architecture. Kept intentionally
  (a deliberate decision, not an oversight), gets no further work.
- **`scrapers/`** (Python) populates the database: deal scrapers, menu
  scrapers (items + USDA-fallback nutrition + prices), and a per-brand
  nutrition pipeline (`scrapers/foodeals/nutrition/`) that replaces USDA's
  per-100g guesses with either the chain's own published figures
  (`nutrition_confidence = 'confirmed'`) or a hand-verified third-party
  aggregator (`'estimated'`) — both tiers rank in the app, labeled
  differently on the card.
- **`website/`** — Eatry's marketing/SEO site: plain static HTML/CSS, no
  build step, deployed as its own Render service (`eatry-site`) separate
  from the Flutter app. Exists because Flutter renders to canvas and isn't
  crawlable (`food_deals/WEB.md`). Homepage only so far — see
  `website/README.md` for what's built vs. planned.

The live Supabase database is the source of truth for the schema;
`backend/schema.sql` plus everything under `supabase/migrations/`
describes it, but nothing auto-syncs — migrations are applied by hand.
