-- Phase 0.3 — keep invented baskets out of the ranking.
--
-- A min-spend offer ("$3 Off $20+ Purchase") names no menu item, so
-- deal_linker enumerates baskets that reach the threshold, sorts them by
-- protein per dollar and keeps the best. That optimises an invented order
-- against the metric it is then ranked by, and it produced the app's top
-- results for months:
--
--   sonic_drive_in  "ORDER DELIVERY TODAY!"
--     3x Jr. Double Cheeseburger + 2x Chicken Strip Sandwich
--       + 2x Mozzarella Sticks   $10.04   11.6 g/$
--
-- Five of the top eight were the same Sonic promo with different baskets.
--
-- These options stay in the table — they are a useful worked example on a
-- deal's detail page, and get_deal_detail still returns them. They simply
-- stop competing for the #1 slot against offers on real, single, priced
-- items.
--
-- Reversible: drop the one AND clause to restore the previous behaviour.

CREATE OR REPLACE FUNCTION get_top_deals(
    p_metric TEXT DEFAULT 'protein_per_dollar',
    p_top_n INTEGER DEFAULT 10,
    p_offset INTEGER DEFAULT 0,
    p_brand_slugs TEXT[] DEFAULT NULL,
    p_deal_types TEXT[] DEFAULT NULL,
    p_requires_app BOOLEAN DEFAULT NULL
)
RETURNS SETOF JSONB
LANGUAGE SQL
STABLE
SECURITY DEFINER
SET search_path = public, extensions
AS $$
WITH all_options AS (
    SELECT
        d.id                                AS deal_id,
        d.title                             AS raw_title,
        d.deal_type,
        d.requires_app,
        d.requires_loyalty,
        d.raw_attributes,
        b.slug                              AS brand_slug,
        b.name                              AS brand_name,
        deo.id                              AS option_id,
        deo.option_label,
        deo.estimated_out_of_pocket_amount  AS out_of_pocket,
        deo.regular_menu_total_amount       AS regular_price,
        deo.estimated_savings_amount        AS savings,
        deo.total_calories,
        deo.total_protein_g,
        deo.protein_per_dollar,
        deo.calories_per_dollar,
        deo.protein_per_calorie,
        CASE p_metric
            WHEN 'calories_per_dollar' THEN deo.calories_per_dollar
            WHEN 'protein_per_calorie' THEN deo.protein_per_calorie
            ELSE deo.protein_per_dollar
        END                                 AS metric_value
    FROM deal_evaluated_options deo
    JOIN deals  d ON d.id = deo.deal_id
    JOIN brands b ON b.id = d.brand_id
    WHERE d.status = 'active'
      AND (d.end_at IS NULL OR d.end_at > NOW())
      AND deo.evaluation_method <> 'basket_optimization'
),
best_options AS (
    SELECT DISTINCT ON (deal_id) *
    FROM all_options
    WHERE metric_value IS NOT NULL
    ORDER BY deal_id, metric_value DESC NULLS LAST
),
ranked AS (
    SELECT *,
        RANK() OVER (ORDER BY metric_value DESC NULLS LAST) AS rank_overall,
        RANK() OVER (
            PARTITION BY brand_slug
            ORDER BY metric_value DESC NULLS LAST
        ) AS rank_brand
    FROM best_options
),
filtered AS (
    SELECT *
    FROM ranked
    WHERE (p_brand_slugs IS NULL OR brand_slug = ANY(p_brand_slugs))
      AND (p_deal_types IS NULL OR deal_type = ANY(p_deal_types))
      AND (p_requires_app IS NULL OR requires_app = p_requires_app)
    ORDER BY rank_overall
    LIMIT GREATEST(1, LEAST(COALESCE(p_top_n, 10), 50))
    OFFSET GREATEST(0, COALESCE(p_offset, 0))
)
SELECT jsonb_build_object(
    'deal_id', deal_id::TEXT,
    'option_id', option_id::TEXT,
    'title', COALESCE(raw_title, ''),
    'raw_title', COALESCE(raw_title, ''),
    'option_label', option_label,
    'brand', jsonb_build_object('slug', brand_slug, 'name', brand_name),
    'brand_slug', brand_slug,
    'brand_name', brand_name,
    'deal_type', deal_type,
    'requires_app', requires_app,
    'requires_loyalty', requires_loyalty,
    'out_of_pocket', out_of_pocket,
    'regular_price', regular_price,
    'savings', savings,
    'total_calories', total_calories,
    'total_protein_g', total_protein_g,
    'metrics', jsonb_build_object(
        'protein_per_dollar', protein_per_dollar,
        'calories_per_dollar', calories_per_dollar,
        'protein_per_calorie', protein_per_calorie
    ),
    'ranks', jsonb_build_object(
        'overall', rank_overall,
        'brand', rank_brand
    ),
    'coupon_links', CASE
        WHEN raw_attributes ? 'coupon_links' THEN raw_attributes->'coupon_links'
        ELSE jsonb_build_object(
            'code', raw_attributes->>'coupon_code',
            'image_url', raw_attributes->>'coupon_image_url',
            'pdf_url', raw_attributes->>'coupon_pdf_url',
            'gallery_url', raw_attributes->>'coupon_gallery_url',
            'claim_url', raw_attributes->>'coupon_claim_url',
            'detail_url_candidate', raw_attributes->>'detail_url_candidate'
        )
    END
)
FROM filtered;
$$;
