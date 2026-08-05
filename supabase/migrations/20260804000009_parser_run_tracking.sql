-- Phase 3.2 — every scheduled scrape run leaves a row, so a source going
-- quiet is something you find out about rather than something you notice
-- three weeks later when a brand's numbers look stale.
--
-- `parser_runs` already existed, built for a pipeline that never got built:
-- `raw_source_document_id BIGINT NOT NULL` assumes every run stores its raw
-- HTML in `raw_source_documents` first. Nothing in this codebase writes that
-- table — `source_document_id` on price observations is the same dead FK,
-- documented in migration `20260804000007` when step 1.4 hit it. Standing up
-- `raw_source_documents`/`source_definitions` for real would mean seeding a
-- source-definition row per brand per source kind (menu, deals, nutrition —
-- ~30 rows) and storing a full HTML/JSON body on every run; that is Phase
-- 3's own version of the bigger, separate job 1.4 already declined. The raw
-- HTML already has a home that costs nothing new: `scrapers/data/raw/`,
-- gitignored, one folder per crawl (see `scrapers/foodeals/storage.py`).
--
-- So this migration does the minimum that makes `parser_runs` usable today:
-- drop the NOT NULL (every row's FK stays NULL, on purpose, same call as
-- 1.4) and add the two columns queries actually need — `brand_slug` and
-- `run_kind` — so "how did mcdonald_s's menu_scrape do over its last five
-- runs" is a WHERE clause instead of a join through tables nothing fills in.

ALTER TABLE parser_runs
    ALTER COLUMN raw_source_document_id DROP NOT NULL;

ALTER TABLE parser_runs
    ADD COLUMN IF NOT EXISTS brand_slug TEXT,
    ADD COLUMN IF NOT EXISTS run_kind   TEXT;

ALTER TABLE parser_runs
    DROP CONSTRAINT IF EXISTS parser_runs_run_kind_check;

ALTER TABLE parser_runs
    ADD CONSTRAINT parser_runs_run_kind_check
    CHECK (run_kind IS NULL OR run_kind IN ('deal_scrape', 'menu_scrape', 'nutrition_scrape'));

-- Freshness checks (`foodeals.cli check-freshness`, step 3.3) ask "what were
-- the last two runs for this brand+kind" — this is that query's index.
CREATE INDEX IF NOT EXISTS idx_parser_runs_brand_kind_started
    ON parser_runs (brand_slug, run_kind, started_at DESC);
