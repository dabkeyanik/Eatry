-- Rank items by their best available price, not just the regular menu price.
--
-- `get_top_items` has always computed protein_per_dollar/calories_per_dollar
-- from an item's regular menu price only (`latest_price`). The `active_deal`
-- CTE attaches a badge when the item has an active deal, but that badge was
-- purely decorative -- it never changed the ranking number. Verified live
-- before writing this: McDonald's "Free Big Mac (R) w/ $1 min. Purchase" is
-- the single best value in the database (25 g protein for a $1 minimum
-- purchase = 25 g/$), but Big Mac was ranked at its $8.29 regular price
-- (3.0 g/$) -- the best deal in the app was invisible to the app's own
-- "best value" sort. Several items (Egg McMuffin, Sausage Burrito, the
-- McGriddles/Biscuit sandwiches) don't appear in get_top_items at all today,
-- because they have no regular price observation -- but they do have a
-- valid deal price, so a real, current, well-priced deal was 100% invisible
-- regardless of value.
--
-- Fix: each item's ranking price is now the better of its regular price and
-- its best qualifying single-item deal price. "Qualifying" is deliberately
-- narrow -- a deal_evaluated_options row with price_component_count = 1 (a
-- free_item/fixed_price/fixed_off option naming exactly one discounted_item
-- that contributes to price), on an active, review_state = 'auto_approved',
-- non-expired deal, excluding evaluation_method = 'basket_optimization' --
-- same exclusions get_top_deals already applies. This deliberately excludes
-- bogo/add_on_price (a two-item purchase, not "this item is now cheaper")
-- and bundle_price/basket options (multi-item, no single substitutable
-- price): those aren't the same claim as "this item's price dropped", so
-- they keep going through get_top_deals/the badge only, not this item's own
-- ranking. price_component_count is already a stored, computed column on
-- deal_evaluated_options, so this reuses it rather than re-deriving the
-- same classification from deal_type strings.
--
-- Checked live: for a given item, nutrition doesn't vary by which deal
-- references it, only price does -- so "cheapest qualifying option" is the
-- correct choice for both protein_per_dollar and calories_per_dollar
-- simultaneously (protein_per_calorie is price-independent and untouched).
-- Postgres's LEAST()/GREATEST() ignore NULL arguments and only return NULL
-- when every argument is NULL (confirmed live, not assumed) -- exactly the
-- "regular or deal or neither" semantics this needs, so
-- LEAST(regular_price, deal_price) alone replaces what would otherwise be a
-- three-way CASE.
--
-- The existing `active_deal` badge (any active deal referencing the item,
-- most-recently-started) is untouched -- it's a different concept ("this
-- item has *a* deal") from "this item's *ranking price* came from a deal".
-- New, additive fields: `regular_price` (nullable now -- an item can rank on
-- deal price alone), `price_is_deal`, and `price_deal` (the winning deal's
-- id/title, null unless price_is_deal). `price` becomes the effective
-- (possibly deal-adjusted) price, so it stays internally consistent with
-- the metrics shown next to it, and `p_max_price` now filters against that
-- same effective price -- "show me items under $5" should include a deal
-- that gets an item there.
--
-- latest_price's join changes from JOIN to LEFT JOIN (an item can now be
-- rankable on deal price alone, with no regular price at all -- the Egg
-- McMuffin case), and the WHERE clause gains an explicit
-- `price IS NOT NULL` to replace the exclusion the old inner join used to
-- provide implicitly.
--
-- Reversible: drop the `deal_price_per_item` CTE, change `LEFT JOIN
-- latest_price` back to `JOIN latest_price`, change `price`/
-- `protein_per_dollar`/`calories_per_dollar` back to reading directly off
-- `lp.price_amount`, and remove the `price_is_deal`/`price_deal`/
-- `regular_price` output fields.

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
           deo.estimated_out_of_pocket_amount AS deal_price,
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
    ORDER BY deoi.menu_item_id, deo.estimated_out_of_pocket_amount ASC, deo.id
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
