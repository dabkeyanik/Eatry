-- Allow parser_runs.run_kind = 'price_scrape': the weekly Drive Thru Index
-- price step (`foodeals.cli dti-prices`) logs one run per chain, so
-- check-freshness can flag a chain whose prices stop updating.
ALTER TABLE parser_runs
    DROP CONSTRAINT IF EXISTS parser_runs_run_kind_check;
ALTER TABLE parser_runs
    ADD CONSTRAINT parser_runs_run_kind_check
    CHECK (run_kind IS NULL OR run_kind IN ('deal_scrape', 'menu_scrape', 'nutrition_scrape', 'price_scrape'));
