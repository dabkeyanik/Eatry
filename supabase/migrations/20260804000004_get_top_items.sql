-- Phase 2.1 — rank the menu, not the promotions.
--
-- `get_top_deals` can only rank what a chain happens to be promoting this
-- week, which after Phase 0.3 is three offers, none of which carry a metric.
-- The thing a user actually wants ranked is the menu: what is the most
-- protein per dollar I can order right now. That is this function.
--
-- ## What it will not show you
--
-- Only brands whose nutrition came from the chain itself. `menu_items` holds
-- ~1200 rows across 16 brands, but 641 of those still carry a per-100 g
-- figure from a fuzzy USDA match — a numerator on a different basis from the
-- price denominator, which is the bug §1.4 is about. Ranking on it produced
-- "Creamy Ranch Sauce, 38.3 g protein per dollar" as the best thing at
-- McDonald's for months.
--
-- So the gate is both halves of what Phase 1.1 established:
--
--     nutrition_confidence = 'confirmed'   the chain published it
--     serving_basis        = 'per_serving' it is per item, like the price
--
-- Today that is McDonald's, Taco Bell and Jack in the Box, and 71 items once
-- drinks, sauces and unpriced items drop out. Thirteen brands return nothing.
-- That is decision §6.2 working as intended: a brand that has not passed the
-- harness is absent rather than wrong. Adding a brand to this ranking is a
-- data change, not a code change — write confirmed per-serving rows for it
-- and it appears.
--
-- ## Prices are the weak half now
--
-- Every price in the table is `is_estimated`, `base_menu`, national, and from
-- April 2026 — there is not one location-specific price, so there is no
-- location join to make here despite what the roadmap step says. Both fields
-- are returned so a caller can say so on the card rather than implying a
-- price that was checked near you (§6.3).
--
-- This matters more than it sounds. Jack in the Box takes 13 of the top 15 by
-- protein per dollar, on stored prices like $1.29 for a Chicken Sandwich,
-- while McDonald's averages $5.94 an item. That gap is the price side, not
-- the protein side, and no amount of SQL here fixes it — Phase 5 does. It is
-- recorded in the roadmap rather than papered over with a per-brand fudge.
--
-- ## Shape
--
-- Mirrors `get_top_deals`: one JSONB row per result, nested `brand`, `metrics`
-- and `ranks` objects, same three metric names, same clamped paging. What it
-- does not do is dress an item up as a deal — there is no `deal_id` at the top
-- level, because a card that carried one would link to a deal that does not
-- exist. Instead `deal` is the discount that names this item when there is
-- one and NULL otherwise, which is the badge Phase 2.2 needs.

CREATE OR REPLACE FUNCTION get_top_items(
    p_metric TEXT DEFAULT 'protein_per_dollar',
    p_top_n INTEGER DEFAULT 10,
    p_offset INTEGER DEFAULT 0,
    p_brand_slugs TEXT[] DEFAULT NULL,
    p_item_kinds TEXT[] DEFAULT NULL,
    p_max_price NUMERIC DEFAULT NULL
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
        ad.requires_loyalty
    FROM menu_items mi
    JOIN brands b               ON b.id = mi.brand_id
    JOIN menu_item_nutrition n  ON n.menu_item_id = mi.id
    JOIN latest_price lp        ON lp.menu_item_id = mi.id
    LEFT JOIN active_deal ad    ON ad.menu_item_id = mi.id
    WHERE n.nutrition_confidence = 'confirmed'
      AND n.serving_basis = 'per_serving'
      AND n.calories IS NOT NULL
      AND n.protein_g IS NOT NULL
      AND mi.is_active
      AND mi.is_food
      AND mi.protein_ranking_eligible
      AND NOT mi.is_beverage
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
    ) END
)
FROM filtered;
$$;

GRANT EXECUTE ON FUNCTION get_top_items(TEXT, INTEGER, INTEGER, TEXT[], TEXT[], NUMERIC)
    TO anon, authenticated;

-- The ranking reads every confirmed nutrition row on every call, and the
-- confirmed set only grows. Two partial indexes keep that cheap.
CREATE INDEX IF NOT EXISTS idx_menu_item_nutrition_rankable
    ON menu_item_nutrition (menu_item_id)
    WHERE nutrition_confidence = 'confirmed' AND serving_basis = 'per_serving';

CREATE INDEX IF NOT EXISTS idx_price_obs_base_menu_latest
    ON menu_item_price_observations (menu_item_id, observed_at DESC)
    WHERE price_kind = 'base_menu';
