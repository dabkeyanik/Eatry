-- Prices read from menu and receipt photos on the walk-in page.
--
-- Why a table of its own and not menu_item_price_observations: get_top_items
-- takes each item's latest base_menu observation whatever its location_id,
-- so one store's price written there would become everyone's price. Store
-- prices live here and only the walk-in page, at that store, reads them
-- (get_store_prices). Folding them into the national ranking is a separate
-- decision.
--
-- Nobody reads or writes these tables directly: RLS is on with no policies,
-- and the browser goes through the SECURITY DEFINER functions below, which
-- validate everything. photo_reads is written only by the read-photo edge
-- function (service role), to rate-limit model calls.

CREATE TABLE IF NOT EXISTS photo_reads (
    id       BIGSERIAL PRIMARY KEY,
    ip_hash  TEXT NOT NULL,
    kind     TEXT NOT NULL,
    read_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS photo_reads_ip_at ON photo_reads (ip_hash, read_at);
CREATE INDEX IF NOT EXISTS photo_reads_at ON photo_reads (read_at);
ALTER TABLE photo_reads ENABLE ROW LEVEL SECURITY;

CREATE TABLE IF NOT EXISTS price_submissions (
    id               BIGSERIAL PRIMARY KEY,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    kind             TEXT NOT NULL CHECK (kind IN ('menu', 'receipt')),
    brand_id         BIGINT NOT NULL REFERENCES brands(id) ON DELETE CASCADE,
    menu_item_id     BIGINT NOT NULL REFERENCES menu_items(id) ON DELETE CASCADE,
    -- OpenStreetMap id of the store ('node:123'), from the walk-in page.
    place_key        TEXT,
    place_name       TEXT,
    latitude         DOUBLE PRECISION,
    longitude        DOUBLE PRECISION,
    state_code       TEXT,
    observed_on      DATE NOT NULL,
    raw_name         TEXT,
    price            NUMERIC(10, 2) NOT NULL CHECK (price > 0 AND price < 100),
    -- What the page predicted (national x Drive Thru Index level): the
    -- comparison get_price_accuracy reports.
    predicted_price  NUMERIC(10, 2),
    national_price   NUMERIC(10, 2),
    receipt_ok       BOOLEAN,
    client_id        TEXT,
    status           TEXT NOT NULL DEFAULT 'pending'
                         CHECK (status IN ('pending', 'accepted', 'rejected')),
    status_reason    TEXT,
    decided_at       TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS price_submissions_store
    ON price_submissions (place_key, menu_item_id, observed_on DESC);
CREATE INDEX IF NOT EXISTS price_submissions_client_day
    ON price_submissions (client_id, created_at);
ALTER TABLE price_submissions ENABLE ROW LEVEL SECURITY;


-- One photo's matched lines. Each line is accepted when its price is within
-- 0.6x-2x of the national price (a misread is usually off by far more), or
-- when a different phone reported the same item at the same store within
-- 5% in the last 30 days. Everything else waits as 'pending'. A receipt
-- whose lines didn't add up to its subtotal is never auto-accepted.
CREATE OR REPLACE FUNCTION submit_prices(p JSONB)
RETURNS JSONB
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
    v_kind      TEXT := p->>'kind';
    v_brand_id  BIGINT;
    v_place     TEXT := NULLIF(LEFT(p->>'place_key', 40), '');
    v_client    TEXT := NULLIF(LEFT(p->>'client_id', 64), '');
    v_receipt_ok BOOLEAN := (p->>'receipt_ok')::BOOLEAN;
    v_on        DATE := CURRENT_DATE;
    v_line      JSONB;
    v_item_id   BIGINT;
    v_price     NUMERIC;
    v_national  NUMERIC;
    v_status    TEXT;
    v_reason    TEXT;
    v_new_id    BIGINT;
    v_twin      BIGINT;
    n_accepted  INTEGER := 0;
    n_pending   INTEGER := 0;
    n_skipped   INTEGER := 0;
BEGIN
    IF v_kind NOT IN ('menu', 'receipt') THEN
        RAISE EXCEPTION 'kind must be menu or receipt';
    END IF;
    SELECT id INTO v_brand_id FROM brands WHERE slug = p->>'brand_slug';
    IF v_brand_id IS NULL THEN
        RAISE EXCEPTION 'unknown brand';
    END IF;
    IF jsonb_typeof(p->'lines') <> 'array'
       OR jsonb_array_length(p->'lines') NOT BETWEEN 1 AND 80 THEN
        RAISE EXCEPTION 'lines must be 1 to 80 entries';
    END IF;
    IF (p->>'observed_on') ~ '^\d{4}-\d{2}-\d{2}$' THEN
        v_on := (p->>'observed_on')::DATE;
        IF v_on > CURRENT_DATE OR v_on < CURRENT_DATE - 30 THEN
            v_on := CURRENT_DATE;
        END IF;
    END IF;
    -- A phone, or a store, can only send so much in a day.
    IF (SELECT COUNT(*) FROM price_submissions
        WHERE created_at > NOW() - INTERVAL '1 day'
          AND (client_id = v_client OR (v_place IS NOT NULL AND place_key = v_place))) > 400 THEN
        RAISE EXCEPTION 'daily limit reached';
    END IF;

    FOR v_line IN SELECT * FROM jsonb_array_elements(p->'lines') LOOP
        v_item_id := NULL;
        BEGIN
            v_price := ROUND((v_line->>'price')::NUMERIC, 2);
            SELECT mi.id INTO v_item_id FROM menu_items mi
            WHERE mi.id = (v_line->>'menu_item_id')::BIGINT AND mi.brand_id = v_brand_id;
        EXCEPTION WHEN others THEN
            v_item_id := NULL;
        END;
        IF v_item_id IS NULL OR v_price IS NULL OR v_price <= 0 OR v_price >= 100 THEN
            n_skipped := n_skipped + 1;
            CONTINUE;
        END IF;

        -- The national price get_top_items would show (latest base_menu).
        SELECT po.price_amount INTO v_national
        FROM menu_item_price_observations po
        WHERE po.menu_item_id = v_item_id AND po.price_kind = 'base_menu' AND po.price_amount > 0
        ORDER BY po.observed_at DESC, po.id DESC
        LIMIT 1;

        IF v_receipt_ok IS FALSE THEN
            v_status := 'pending'; v_reason := 'receipt_sum';
        ELSIF v_national IS NULL THEN
            v_status := 'pending'; v_reason := 'no_reference';
        ELSIF v_price / v_national BETWEEN 0.6 AND 2.0 THEN
            v_status := 'accepted'; v_reason := 'in_range';
        ELSE
            v_status := 'pending'; v_reason := 'out_of_range';
        END IF;

        INSERT INTO price_submissions (
            kind, brand_id, menu_item_id, place_key, place_name, latitude, longitude,
            state_code, observed_on, raw_name, price, predicted_price, national_price,
            receipt_ok, client_id, status, status_reason,
            decided_at
        ) VALUES (
            v_kind, v_brand_id, v_item_id, v_place, LEFT(p->>'place_name', 160),
            (p->>'latitude')::DOUBLE PRECISION, (p->>'longitude')::DOUBLE PRECISION,
            LEFT(p->>'state_code', 2), v_on, LEFT(v_line->>'raw_name', 120), v_price,
            NULLIF(ROUND((v_line->>'predicted_price')::NUMERIC, 2), 0), v_national,
            v_receipt_ok, v_client, v_status, v_reason,
            CASE WHEN v_status = 'accepted' THEN NOW() END
        ) RETURNING id INTO v_new_id;

        -- Corroboration: another phone, same store and item, same price.
        IF v_status = 'pending' AND v_place IS NOT NULL AND v_client IS NOT NULL THEN
            SELECT s.id INTO v_twin FROM price_submissions s
            WHERE s.place_key = v_place AND s.menu_item_id = v_item_id
              AND s.id <> v_new_id AND s.client_id IS DISTINCT FROM v_client
              AND s.status <> 'rejected'
              AND s.observed_on >= v_on - 30
              AND ABS(s.price - v_price) <= v_price * 0.05
            LIMIT 1;
            IF v_twin IS NOT NULL THEN
                UPDATE price_submissions
                SET status = 'accepted', status_reason = 'corroborated', decided_at = NOW()
                WHERE id IN (v_new_id, v_twin);
                v_status := 'accepted';
            END IF;
        END IF;

        IF v_status = 'accepted' THEN n_accepted := n_accepted + 1;
        ELSE n_pending := n_pending + 1; END IF;
    END LOOP;

    RETURN jsonb_build_object('accepted', n_accepted, 'pending', n_pending, 'skipped', n_skipped);
END;
$$;


-- Accepted prices at one store, newest per item, from the last 120 days.
CREATE OR REPLACE FUNCTION get_store_prices(p_place_key TEXT, p_brand_slug TEXT)
RETURNS TABLE (menu_item_id TEXT, price NUMERIC, observed_on DATE, kind TEXT)
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public
AS $$
    SELECT DISTINCT ON (s.menu_item_id)
           s.menu_item_id::TEXT, s.price, s.observed_on, s.kind
    FROM price_submissions s
    JOIN brands b ON b.id = s.brand_id
    WHERE s.place_key = p_place_key
      AND b.slug = p_brand_slug
      AND s.status = 'accepted'
      AND s.observed_on >= CURRENT_DATE - 120
    ORDER BY s.menu_item_id, s.observed_on DESC, s.id DESC;
$$;


-- How close the page's local estimate (national x Drive Thru Index) came
-- to prices people actually paid, over accepted submissions.
CREATE OR REPLACE FUNCTION get_price_accuracy()
RETURNS JSONB
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public
AS $$
    WITH e AS (
        SELECT ABS(predicted_price - price) / price AS err
        FROM price_submissions
        WHERE status = 'accepted' AND predicted_price > 0
          AND observed_on >= CURRENT_DATE - 180
    )
    SELECT jsonb_build_object(
        'n', COUNT(*),
        'median_error', ROUND((PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY err))::NUMERIC, 3),
        'within_10pct', ROUND(AVG(CASE WHEN err <= 0.10 THEN 1.0 ELSE 0.0 END), 3)
    )
    FROM e;
$$;

REVOKE ALL ON FUNCTION submit_prices(JSONB) FROM PUBLIC;
REVOKE ALL ON FUNCTION get_store_prices(TEXT, TEXT) FROM PUBLIC;
REVOKE ALL ON FUNCTION get_price_accuracy() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION submit_prices(JSONB) TO anon, authenticated;
GRANT EXECUTE ON FUNCTION get_store_prices(TEXT, TEXT) TO anon, authenticated;
GRANT EXECUTE ON FUNCTION get_price_accuracy() TO anon, authenticated;
