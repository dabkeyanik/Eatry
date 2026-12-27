-- Hardee's: remove the Carl's Jr. prices the combined page wrote onto it.
--
-- fastfoodmenuprices.com has no Hardee's page; hardees-prices/ redirects to
-- the combined Hardee's/Carl's Jr. page, whose 2026-08-28 update lists Carl's
-- Jr.'s menu. Every observation written from that version is dated
-- 2026-08-28 12:00 UTC (the page's "Updated on" date, and
-- 20261226000001_price_dates_from_source re-dated later rows to it), so for
-- Hardee's those rows are exactly the Carl's Jr. prices (Monster Biscuit
-- $9.09, Loaded Breakfast Burrito $9.37). Removing them leaves each item's
-- earlier Hardee's price as its latest. The scraper is paused (cli.py), so
-- nothing writes them again.
DO $$
DECLARE
    n integer;
BEGIN
    DELETE FROM menu_item_price_observations o
     USING menu_items mi, brands b
     WHERE o.menu_item_id = mi.id
       AND mi.brand_id = b.id
       AND b.slug = 'hardee_s'
       AND o.price_source_url ILIKE '%fastfoodmenuprices.com/hardees-carls-jr-prices%'
       AND o.observed_at = '2026-08-28 12:00:00+00';
    GET DIAGNOSTICS n = ROW_COUNT;
    IF n > 80 THEN
        RAISE EXCEPTION 'would delete % Hardee''s price rows; expected a few dozen at most', n;
    END IF;
    RAISE NOTICE 'deleted % Hardee''s price rows that came from the Carl''s Jr. page', n;
END $$;
