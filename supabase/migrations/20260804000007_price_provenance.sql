-- Phase 1.4 — record price provenance.
--
-- `menu_item_price_observations.source_document_id` already exists as a FK to
-- `raw_source_documents`, but that table (and `source_definitions` upstream
-- of it) has no write path anywhere in this codebase for any table — price
-- or deals — so the FK is always NULL. Standing up that four-table chain
-- (brand -> source_definition -> raw_source_document -> observation) is a
-- separate, bigger piece of work than this step, and nothing else in the
-- repo does it either.
--
-- This instead mirrors the pattern `menu_item_nutrition` already uses and
-- already works: plain source name/URL text columns, populated at write
-- time by `db_writer.py`. `observed_at` and `location_id` already exist and
-- already carry the other two things this step asks for — observed date,
-- and national-average vs location-specific via `location_id IS NULL` (see
-- roadmap §1.5) — so the only real gap is the source.

ALTER TABLE menu_item_price_observations
    ADD COLUMN IF NOT EXISTS price_source_name TEXT,
    ADD COLUMN IF NOT EXISTS price_source_url  TEXT;
