-- Wire the `review_state` trust gate into the serving RPCs.
--
-- `db_writer.py` has written `review_state` since the deals pipeline
-- started ('auto_approved' for high/confirmed-confidence deals, 'pending'
-- otherwise) but nothing has ever read it — `get_top_deals` and
-- `get_deal_detail` both showed 'pending' deals exactly like approved
-- ones. That was fine while every scraped source was high-trust, but it
-- stopped being fine once a lower-trust source (Jack in the Box's
-- third-party fallback deals page — see `deal_linker.py`'s fixed_price
-- quantity fix) started producing evaluated options: with no gate,
-- anything that source parses wrong ships straight to the top of the
-- rankings with no review step in between.
--
-- Checked live before writing this: today's 9 'pending' deals are
-- exactly the Jack in the Box ones, all 'medium' confidence, and none of
-- them have any `deal_evaluated_options` rows yet — so this filter
-- changes zero currently-visible ranked results. It is a no-op today and
-- a real gate the moment extraction is built for those deals (or any
-- other medium/low-confidence source), which is the point.
--
-- `get_deal_detail` also filters `global_ranks`, not just `deal_row` —
-- otherwise a pending deal's options would still count as competitors
-- when computing `rank_overall`/`rank_brand` for the *approved* deal
-- actually being viewed, quietly wrong-footing its rank badge.
--
-- Reversible: drop the `review_state = 'auto_approved'` AND clauses to
-- restore the previous behaviour.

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
      AND d.review_state = 'auto_approved'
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

CREATE OR REPLACE FUNCTION get_deal_detail(
    p_deal_id BIGINT,
    p_metric TEXT DEFAULT 'protein_per_dollar'
)
RETURNS JSONB
LANGUAGE SQL
STABLE
SECURITY DEFINER
SET search_path = public, extensions
AS $$
WITH deal_row AS (
    SELECT
        d.id,
        d.title,
        d.deal_type,
        d.requires_app,
        d.requires_loyalty,
        d.min_purchase_amount,
        d.summary,
        d.raw_attributes,
        b.slug AS brand_slug,
        b.name AS brand_name
    FROM deals d
    JOIN brands b ON b.id = d.brand_id
    WHERE d.id = p_deal_id
      AND d.status = 'active'
      AND (d.end_at IS NULL OR d.end_at > NOW())
      AND d.review_state = 'auto_approved'
),
global_ranks AS (
    SELECT
        deo.id AS option_id,
        deo.deal_id,
        RANK() OVER (
            ORDER BY CASE p_metric
                WHEN 'calories_per_dollar' THEN deo.calories_per_dollar
                WHEN 'protein_per_calorie' THEN deo.protein_per_calorie
                ELSE deo.protein_per_dollar
            END DESC NULLS LAST
        ) AS rank_overall,
        RANK() OVER (
            PARTITION BY d.brand_id
            ORDER BY CASE p_metric
                WHEN 'calories_per_dollar' THEN deo.calories_per_dollar
                WHEN 'protein_per_calorie' THEN deo.protein_per_calorie
                ELSE deo.protein_per_dollar
            END DESC NULLS LAST
        ) AS rank_brand
    FROM deal_evaluated_options deo
    JOIN deals d ON d.id = deo.deal_id
    WHERE d.status = 'active'
      AND (d.end_at IS NULL OR d.end_at > NOW())
      AND d.review_state = 'auto_approved'
),
option_rows AS (
    SELECT
        gr.option_id,
        gr.rank_overall,
        gr.rank_brand,
        deo.option_label,
        deo.estimated_out_of_pocket_amount AS out_of_pocket,
        deo.regular_menu_total_amount AS regular_price,
        deo.estimated_savings_amount AS savings,
        deo.total_calories,
        deo.total_protein_g,
        deo.protein_per_dollar,
        deo.calories_per_dollar,
        deo.protein_per_calorie
    FROM global_ranks gr
    JOIN deal_evaluated_options deo ON deo.id = gr.option_id
    WHERE gr.deal_id = p_deal_id
),
discounted_item AS (
    -- At most one per option: checked live, every option currently has 0 or
    -- 1 `discounted_item` rows, never more. DISTINCT ON is the tiebreak for
    -- if that ever stops holding, not the expected path.
    SELECT DISTINCT ON (deoi.deal_evaluated_option_id)
        deoi.deal_evaluated_option_id AS option_id,
        mi.id                         AS item_id,
        mi.canonical_key,
        mi.name                       AS item_title,
        b.slug                        AS brand_slug,
        b.name                        AS brand_name,
        lp.price_amount               AS regular_price,
        lp.is_estimated                AS regular_price_is_estimated,
        metric.protein_per_dollar,
        metric.calories_per_dollar,
        metric.protein_per_calorie
    FROM deal_evaluated_option_items deoi
    JOIN option_rows opt ON opt.option_id = deoi.deal_evaluated_option_id
    JOIN menu_items mi ON mi.id = deoi.menu_item_id
    JOIN brands b ON b.id = mi.brand_id
    LEFT JOIN LATERAL (
        SELECT p.price_amount, p.is_estimated
        FROM menu_item_price_observations p
        WHERE p.menu_item_id = mi.id
          AND p.price_kind = 'base_menu'
          AND p.price_amount > 0
        ORDER BY p.observed_at DESC, p.id DESC
        LIMIT 1
    ) lp ON TRUE
    LEFT JOIN LATERAL (
        -- Same rankable gate as `get_top_items`: only a `confirmed`,
        -- `per_serving` item with a real base-menu price gets a number here.
        SELECT
            n.protein_g / NULLIF(lp.price_amount, 0) AS protein_per_dollar,
            n.calories  / NULLIF(lp.price_amount, 0) AS calories_per_dollar,
            n.protein_g / NULLIF(n.calories, 0)      AS protein_per_calorie
        FROM menu_item_nutrition n
        WHERE n.menu_item_id = mi.id
          AND n.nutrition_confidence = 'confirmed'
          AND n.serving_basis = 'per_serving'
          AND n.calories IS NOT NULL
          AND n.protein_g IS NOT NULL
          AND lp.price_amount IS NOT NULL
          AND mi.is_food
          AND mi.protein_ranking_eligible
          AND NOT mi.is_beverage
    ) metric ON TRUE
    WHERE deoi.item_role = 'discounted_item'
    ORDER BY deoi.deal_evaluated_option_id, deoi.id
),
option_json AS (
    SELECT jsonb_agg(
        jsonb_build_object(
            'option_id', opt.option_id::TEXT,
            'option_label', opt.option_label,
            'out_of_pocket', opt.out_of_pocket,
            'regular_price', opt.regular_price,
            'savings', opt.savings,
            'total_calories', opt.total_calories,
            'total_protein_g', opt.total_protein_g,
            'metrics', jsonb_build_object(
                'protein_per_dollar', opt.protein_per_dollar,
                'calories_per_dollar', opt.calories_per_dollar,
                'protein_per_calorie', opt.protein_per_calorie
            ),
            'ranks', jsonb_build_object(
                'overall', opt.rank_overall,
                'brand', opt.rank_brand
            ),
            'items', COALESCE(items.items, '[]'::JSONB),
            'discounted_item', CASE WHEN di.item_id IS NULL THEN NULL ELSE jsonb_build_object(
                'item_id', di.item_id::TEXT,
                'canonical_key', di.canonical_key,
                'title', di.item_title,
                'brand_slug', di.brand_slug,
                'brand_name', di.brand_name,
                'regular_price', di.regular_price,
                'regular_price_is_estimated', di.regular_price_is_estimated,
                'metrics', CASE
                    WHEN di.protein_per_dollar IS NULL
                     AND di.calories_per_dollar IS NULL
                     AND di.protein_per_calorie IS NULL THEN NULL
                    ELSE jsonb_build_object(
                        'protein_per_dollar', di.protein_per_dollar,
                        'calories_per_dollar', di.calories_per_dollar,
                        'protein_per_calorie', di.protein_per_calorie
                    )
                END
            ) END
        )
        ORDER BY opt.rank_overall
    ) AS options
    FROM option_rows opt
    LEFT JOIN LATERAL (
        SELECT jsonb_agg(
            jsonb_build_object(
                'name', COALESCE(mi.name, deoi.item_name_text, ''),
                'role', COALESCE(deoi.item_role, ''),
                'quantity', COALESCE(deoi.quantity, 1),
                'unit_price', deoi.unit_price_amount,
                'calories', deoi.calories,
                'protein_g', deoi.protein_g
            )
            ORDER BY deoi.id
        ) AS items
        FROM deal_evaluated_option_items deoi
        LEFT JOIN menu_items mi ON mi.id = deoi.menu_item_id
        WHERE deoi.deal_evaluated_option_id = opt.option_id
    ) items ON TRUE
    LEFT JOIN discounted_item di ON di.option_id = opt.option_id
)
SELECT jsonb_build_object(
    'deal_id', deal_row.id::TEXT,
    'title', COALESCE(deal_row.title, ''),
    'raw_title', COALESCE(deal_row.title, ''),
    'brand', jsonb_build_object('slug', deal_row.brand_slug, 'name', deal_row.brand_name),
    'brand_slug', deal_row.brand_slug,
    'brand_name', deal_row.brand_name,
    'deal_type', deal_row.deal_type,
    'requires_app', deal_row.requires_app,
    'requires_loyalty', deal_row.requires_loyalty,
    'min_purchase_amount', deal_row.min_purchase_amount,
    'summary', deal_row.summary,
    'coupon_links', CASE
        WHEN deal_row.raw_attributes ? 'coupon_links' THEN deal_row.raw_attributes->'coupon_links'
        ELSE jsonb_build_object(
            'code', deal_row.raw_attributes->>'coupon_code',
            'image_url', deal_row.raw_attributes->>'coupon_image_url',
            'pdf_url', deal_row.raw_attributes->>'coupon_pdf_url',
            'gallery_url', deal_row.raw_attributes->>'coupon_gallery_url',
            'claim_url', deal_row.raw_attributes->>'coupon_claim_url',
            'detail_url_candidate', deal_row.raw_attributes->>'detail_url_candidate'
        )
    END,
    'options', COALESCE(option_json.options, '[]'::JSONB)
)
FROM deal_row
CROSS JOIN option_json;
$$;

GRANT EXECUTE ON FUNCTION get_deal_detail(BIGINT, TEXT) TO anon, authenticated;
