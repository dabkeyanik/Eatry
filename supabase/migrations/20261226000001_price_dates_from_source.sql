-- Price dates from the source, not the scrape (site audit, 2026-12-26).
--
-- Until 2026-12-26 every menu scrape stamped its rows with the time of the
-- run, so prices fastfoodmenuprices.com last changed on 2026-08-28 (every
-- chain page reads "Updated on Aug 28, 2026") showed "as of Dec 2026".
-- The scraper now dates rows with the page's own "Updated on" date
-- (ffmp.page_updated_on, noon UTC); this re-dates the rows written before
-- that. Only dates change, never amounts. Rows from other sources (Dave's
-- price sheet, photos in store_prices) are untouched.
DO $$
DECLARE
    changed integer;
BEGIN
    UPDATE menu_item_price_observations
       SET observed_at = TIMESTAMPTZ '2026-08-28 12:00:00+00'
     WHERE price_source_url ILIKE '%fastfoodmenuprices.com%'
       AND observed_at > TIMESTAMPTZ '2026-08-28 12:00:00+00';
    GET DIAGNOSTICS changed = ROW_COUNT;
    RAISE NOTICE 're-dated % fastfoodmenuprices.com price rows to 2026-08-28', changed;
END $$;
