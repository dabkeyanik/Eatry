-- Rank a multi-unit deal by its price per unit, not its whole price.
--
-- get_top_items' deal_price_per_item CTE took deo.estimated_out_of_pocket_amount
-- as the deal price of the one discounted item in the option. That is right
-- for every deal written until now (quantity 1), but a "2 for $5" option has
-- one discounted_item row with quantity 2 and an out-of-pocket amount of $5,
-- so one biscuit ranked at $5 instead of $2.50 -- worse than its regular
-- price, which hid the deal entirely. deal_linker.py already prices these as
-- unit = fixed_price / quantity (see _build_fixed_price_options), so the
-- ranking now divides the same way: out-of-pocket / quantity.
--
-- price_component_count = 1 still guarantees one price-contributing item
-- row, so dividing by that row's quantity is the whole option's unit price.
-- Quantity-1 options are unchanged (x / 1). Everything else in the function
-- is copied verbatim from 20260812000002_deal_adjusted_item_ranking.sql.
--
-- Reversible: re-apply 20260812000002_deal_adjusted_item_ranking.sql.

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
    -- since an item carrying two promotions still gets one badge. Separate
    -- from deal_price_per_item below on purpose — see header comment.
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
deal_price_per_item AS (
    -- The cheapest qualifying single-item deal price per item, if any. See
    -- header comment for exactly what "qualifying" excludes and why.
    SELECT DISTINCT ON (deoi.menu_item_id)
           deoi.menu_item_id,
           ROUND(deo.estimated_out_of_pocket_amount / deoi.quantity, 2) AS deal_price,
           d.id                                AS deal_id,
           d.title                             AS deal_title
    FROM deal_evaluated_options deo
    JOIN deal_evaluated_option_items deoi
        ON deoi.deal_evaluated_option_id = deo.id
       AND deoi.item_role = 'discounted_item'
       AND deoi.contributes_to_price
    JOIN deals d ON d.id = deo.deal_id
    WHERE d.status = 'active'
      AND (d.end_at IS NULL OR d.end_at > NOW())
      AND d.review_state = 'auto_approved'
      AND deo.evaluation_method <> 'basket_optimization'
      AND deo.price_component_count = 1
      AND deoi.menu_item_id IS NOT NULL
      -- > 0, not just NOT NULL: a $0 out-of-pocket price is real (e.g. a
      -- free item with no minimum purchase) but undivideable. deal_linker.py's
      -- _finalize_option already refuses to compute protein_per_dollar for
      -- these for the same reason (`if estimated_out_of_pocket_amount > 0`)
      -- — mirrors that guard instead of crashing get_top_items on it. Same
      -- shape as latest_price's own `price_amount > 0` filter above.
      AND deo.estimated_out_of_pocket_amount > 0
      AND deoi.quantity > 0
    ORDER BY deoi.menu_item_id, deo.estimated_out_of_pocket_amount / deoi.quantity ASC, deo.id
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
        -- LEAST() ignores NULL arguments in Postgres and only returns NULL
        -- when both are NULL (confirmed live) — this is exactly "regular
        -- price, or deal price, or whichever one exists, or neither".
        LEAST(lp.price_amount, dpi.deal_price)      AS price,
        lp.price_amount                              AS regular_price,
        lp.observed_at              AS price_observed_at,
        lp.is_estimated             AS price_is_estimated,
        (dpi.deal_price IS NOT NULL
            AND (lp.price_amount IS NULL OR dpi.deal_price < lp.price_amount)
        )                            AS price_is_deal,
        dpi.deal_id                  AS price_deal_id,
        dpi.deal_title                AS price_deal_title,
        n.calories,
        n.protein_g,
        n.carbs_g,
        n.fat_g,
        n.serving_size_g,
        n.nutrition_source_name,
        n.nutrition_source_url,
        n.nutrition_confidence,
        n.last_verified_at,
        n.protein_g / LEAST(lp.price_amount, dpi.deal_price)  AS protein_per_dollar,
        n.calories  / LEAST(lp.price_amount, dpi.deal_price)  AS calories_per_dollar,
        n.protein_g / NULLIF(n.calories, 0)                    AS protein_per_calorie,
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
    LEFT JOIN latest_price lp        ON lp.menu_item_id = mi.id
    LEFT JOIN deal_price_per_item dpi ON dpi.menu_item_id = mi.id
    LEFT JOIN active_deal ad    ON ad.menu_item_id = mi.id
    LEFT JOIN nearby_brand nb   ON nb.brand_id = mi.brand_id
    WHERE n.nutrition_confidence IN ('confirmed', 'estimated')
      AND n.serving_basis = 'per_serving'
      AND n.calories IS NOT NULL
      AND n.protein_g IS NOT NULL
      AND mi.is_active
      AND mi.is_food
      AND mi.protein_ranking_eligible
      AND NOT mi.is_beverage
      -- Replaces the old inner-join-on-latest_price exclusion, now that an
      -- item can be rankable on deal price alone with no regular price.
      AND LEAST(lp.price_amount, dpi.deal_price) IS NOT NULL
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
      -- Effective (possibly deal-adjusted) price — "under $5" should
      -- include an item a deal gets there, not just its regular price.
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
    -- Effective price — what the metrics below are actually computed from.
    'price', price,
    'regular_price', regular_price,
    -- Both returned so a card can qualify the price instead of implying it
    -- was checked nearby. Until Phase 5 these are always true / April 2026.
    'price_is_estimated', price_is_estimated,
    'price_observed_at', price_observed_at,
    'price_is_deal', price_is_deal,
    'price_deal', CASE WHEN price_is_deal THEN jsonb_build_object(
        'deal_id', price_deal_id::TEXT,
        'title', COALESCE(price_deal_title, '')
    ) ELSE NULL END,
    'calories', calories,
    'protein_g', protein_g,
    'carbs_g', carbs_g,
    'fat_g', fat_g,
    'serving_size_g', serving_size_g,
    'nutrition', jsonb_build_object(
        'source_name', nutrition_source_name,
        'source_url', nutrition_source_url,
        'basis', 'per_serving',
        -- No longer hardcoded — 'confirmed' (chain-published) or
        -- 'estimated' (third-party), so the app can label the difference.
        'confidence', nutrition_confidence,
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
    -- Unchanged from before this migration: any active deal on this item,
    -- independent of whether it's the one driving `price` above.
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
