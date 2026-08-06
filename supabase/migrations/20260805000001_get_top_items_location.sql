-- Location-aware get_top_items — makes "near you" real for the item
-- ranking, not just for deals.
--
-- `get_nearby_restaurants` already does the proximity join this needs, but
-- gates it to brands running an active promo (`JOIN active_brand_deals`) —
-- so it can answer "what deals are near me" but not "what's the best
-- protein per dollar near me" for a brand with no promo this week. This
-- brings the same ST_DWithin/ST_Distance pattern to the item ranking with
-- no such gate: a brand's items are available near you whether or not it
-- happens to be running a promo.
--
-- ## Availability only, not price
--
-- Every price row is still `is_estimated`, national-average, from April
-- 2026 — see `20260804000004_get_top_items.sql`'s own note. This migration
-- adds "is there a location of this brand physically near me" as a
-- filter/annotation. It does not make the price local. `price_is_estimated`
-- is untouched, and Phase 5 is still where a real local price lands.
--
-- ## Backward compatible
--
-- p_latitude/p_longitude/p_radius_m default to NULL. When either coordinate
-- is missing, `origin` is empty, `nearby_brand` is empty, the new WHERE
-- clause's first disjunct is true, and every row's `nearest_location` is
-- NULL — i.e. byte-identical output to before this migration for every
-- existing caller.
--
-- `CREATE OR REPLACE` cannot widen a function's parameter list in place —
-- Postgres would treat the 9-parameter version as a new overload alongside
-- the old 6-parameter one, and a call supplying only some parameters (every
-- one of them optional) would then be ambiguous. The fix is the same one
-- `get_nearby_restaurants`/`get_deal_detail` already use in this schema:
-- drop the old signature first.

DROP FUNCTION IF EXISTS get_top_items(TEXT, INTEGER, INTEGER, TEXT[], TEXT[], NUMERIC);

CREATE OR REPLACE FUNCTION get_top_items(
    p_metric TEXT DEFAULT 'protein_per_dollar',
    p_top_n INTEGER DEFAULT 10,
    p_offset INTEGER DEFAULT 0,
    p_brand_slugs TEXT[] DEFAULT NULL,
    p_item_kinds TEXT[] DEFAULT NULL,
    p_max_price NUMERIC DEFAULT NULL,
    p_latitude DOUBLE PRECISION DEFAULT NULL,
    p_longitude DOUBLE PRECISION DEFAULT NULL,
    p_radius_m INTEGER DEFAULT NULL
)
RETURNS SETOF JSONB
LANGUAGE SQL
STABLE
SECURITY DEFINER
SET search_path = public, extensions
AS $$
WITH latest_price AS (
    -- One price per item: the most recent standard menu price. Platform
    -- prices (delivery, app) are a different question and are left out
    -- rather than averaged into this one.
    SELECT DISTINCT ON (p.menu_item_id)
           p.menu_item_id,
           p.price_amount,
           p.observed_at,
           p.is_estimated
    FROM menu_item_price_observations p
    WHERE p.price_kind = 'base_menu'
      AND p.price_amount > 0
    ORDER BY p.menu_item_id, p.observed_at DESC, p.id DESC
),
active_deal AS (
    -- The badge. One deal per item — the most recently starting active one,
    -- since an item carrying two promotions still gets one badge.
    SELECT DISTINCT ON (dmi.menu_item_id)
           dmi.menu_item_id,
           d.id    AS deal_id,
           d.title AS deal_title,
           d.deal_type,
           d.requires_app,
           d.requires_loyalty
    FROM deal_menu_items dmi
    JOIN deals d ON d.id = dmi.deal_id
    WHERE dmi.menu_item_id IS NOT NULL
      AND d.status = 'active'
      AND (d.end_at IS NULL OR d.end_at > NOW())
    ORDER BY dmi.menu_item_id, d.start_at DESC NULLS LAST, d.id DESC
),
origin AS (
    -- Empty when either coordinate is missing — every join/filter below that
    -- depends on it degrades to "not requested" rather than "no results" in
    -- that case, via the LEFT JOIN and the WHERE clause's first disjunct.
    SELECT ST_SetSRID(ST_MakePoint(p_longitude, p_latitude), 4326)::GEOGRAPHY AS geo
    WHERE p_latitude IS NOT NULL AND p_longitude IS NOT NULL
),
nearby_brand AS (
    -- Nearest active location per brand, within radius. Same clamp
    -- (250 m..20 km, default 4 km) and `location_status = 'active'` filter
    -- as `get_nearby_restaurants` — but no `active_brand_deals` join.
    SELECT DISTINCT ON (bl.brand_id)
        bl.brand_id,
        ST_Distance(bl.geo, origin.geo) AS distance_m,
        COALESCE(NULLIF(bl.store_name, ''), b.name) AS location_name,
        CONCAT_WS(', ',
            NULLIF(bl.address_line_1, ''),
            NULLIF(bl.city, ''),
            NULLIF(bl.state_code, ''),
            NULLIF(bl.postal_code, '')
        ) AS location_address
    FROM brand_locations bl
    JOIN brands b ON b.id = bl.brand_id
    CROSS JOIN origin
    WHERE bl.location_status = 'active'
      AND ST_DWithin(
          bl.geo,
          origin.geo,
          GREATEST(250, LEAST(COALESCE(p_radius_m, 4000), 20000))
      )
    ORDER BY bl.brand_id, distance_m
),
rankable AS (
    SELECT
        mi.id                       AS item_id,
        mi.canonical_key,
        mi.name                     AS item_name,
        mi.item_kind,
        mi.category,
        b.slug                      AS brand_slug,
        b.name                      AS brand_name,
        lp.price_amount             AS price,
        lp.observed_at              AS price_observed_at,
        lp.is_estimated             AS price_is_estimated,
        n.calories,
        n.protein_g,
        n.carbs_g,
        n.fat_g,
        n.serving_size_g,
        n.nutrition_source_name,
        n.nutrition_source_url,
        n.last_verified_at,
        n.protein_g / lp.price_amount               AS protein_per_dollar,
        n.calories  / lp.price_amount               AS calories_per_dollar,
        n.protein_g / NULLIF(n.calories, 0)         AS protein_per_calorie,
        ad.deal_id,
        ad.deal_title,
        ad.deal_type,
        ad.requires_app,
        ad.requires_loyalty,
        nb.distance_m               AS nearest_location_distance_m,
        nb.location_name            AS nearest_location_name,
        nb.location_address         AS nearest_location_address
    FROM menu_items mi
    JOIN brands b               ON b.id = mi.brand_id
    JOIN menu_item_nutrition n  ON n.menu_item_id = mi.id
    JOIN latest_price lp        ON lp.menu_item_id = mi.id
    LEFT JOIN active_deal ad    ON ad.menu_item_id = mi.id
    LEFT JOIN nearby_brand nb   ON nb.brand_id = mi.brand_id
    WHERE n.nutrition_confidence = 'confirmed'
      AND n.serving_basis = 'per_serving'
      AND n.calories IS NOT NULL
      AND n.protein_g IS NOT NULL
      AND mi.is_active
      AND mi.is_food
      AND mi.protein_ranking_eligible
      AND NOT mi.is_beverage
      -- No location requested → every brand passes. Location requested →
      -- only brands with an active location in range survive.
      AND (
          (p_latitude IS NULL OR p_longitude IS NULL)
          OR nb.brand_id IS NOT NULL
      )
),
scored AS (
    SELECT *,
        CASE p_metric
            WHEN 'calories_per_dollar' THEN calories_per_dollar
            WHEN 'protein_per_calorie' THEN protein_per_calorie
            ELSE protein_per_dollar
        END AS metric_value
    FROM rankable
),
ranked AS (
    -- item_id breaks ties so paging is stable. Rounded chain figures collide
    -- constantly — McDonald's alone has several items at exactly 5.7 g/$ —
    -- and without a tiebreak the same item can appear on two pages or none.
    SELECT *,
        RANK() OVER (ORDER BY metric_value DESC NULLS LAST) AS rank_overall,
        RANK() OVER (
            PARTITION BY brand_slug
            ORDER BY metric_value DESC NULLS LAST
        ) AS rank_brand
    FROM scored
    WHERE metric_value IS NOT NULL
),
filtered AS (
    SELECT *
    FROM ranked
    WHERE (p_brand_slugs IS NULL OR brand_slug = ANY(p_brand_slugs))
      AND (p_item_kinds  IS NULL OR item_kind  = ANY(p_item_kinds))
      AND (p_max_price   IS NULL OR price <= p_max_price)
    ORDER BY metric_value DESC NULLS LAST, item_id
    LIMIT GREATEST(1, LEAST(COALESCE(p_top_n, 10), 50))
    OFFSET GREATEST(0, COALESCE(p_offset, 0))
)
SELECT jsonb_build_object(
    'item_id', item_id::TEXT,
    'canonical_key', canonical_key,
    'title', item_name,
    'item_kind', item_kind,
    'category', category,
    'brand', jsonb_build_object('slug', brand_slug, 'name', brand_name),
    'brand_slug', brand_slug,
    'brand_name', brand_name,
    'price', price,
    -- Both returned so a card can qualify the price instead of implying it
    -- was checked nearby. Until Phase 5 these are always true / April 2026.
    'price_is_estimated', price_is_estimated,
    'price_observed_at', price_observed_at,
    'calories', calories,
    'protein_g', protein_g,
    'carbs_g', carbs_g,
    'fat_g', fat_g,
    'serving_size_g', serving_size_g,
    'nutrition', jsonb_build_object(
        'source_name', nutrition_source_name,
        'source_url', nutrition_source_url,
        'basis', 'per_serving',
        'confidence', 'confirmed',
        'last_verified_at', last_verified_at
    ),
    'metrics', jsonb_build_object(
        'protein_per_dollar', protein_per_dollar,
        'calories_per_dollar', calories_per_dollar,
        'protein_per_calorie', protein_per_calorie
    ),
    'ranks', jsonb_build_object(
        'overall', rank_overall,
        'brand', rank_brand
    ),
    'deal', CASE WHEN deal_id IS NULL THEN NULL ELSE jsonb_build_object(
        'deal_id', deal_id::TEXT,
        'title', COALESCE(deal_title, ''),
        'deal_type', deal_type,
        'requires_app', requires_app,
        'requires_loyalty', requires_loyalty
    ) END,
    -- Availability, not a checked-nearby price (see header comment). NULL
    -- when no location was requested, or when this brand had none in range
    -- (impossible to reach here in the latter case — see `rankable`'s WHERE).
    'nearest_location', CASE WHEN nearest_location_distance_m IS NULL THEN NULL ELSE jsonb_build_object(
        'distance_m', nearest_location_distance_m,
        'name', nearest_location_name,
        'address', nearest_location_address
    ) END
)
FROM filtered;
$$;

GRANT EXECUTE ON FUNCTION get_top_items(
    TEXT, INTEGER, INTEGER, TEXT[], TEXT[], NUMERIC,
    DOUBLE PRECISION, DOUBLE PRECISION, INTEGER
) TO anon, authenticated;

-- Reuses the GIST index `idx_brand_locations_geo` already created for
-- `get_nearby_restaurants` (backend/schema.sql) — no new index needed.
