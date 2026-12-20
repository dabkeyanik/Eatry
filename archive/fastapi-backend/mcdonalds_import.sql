BEGIN;

-- Generated from scrapers/data/normalized/mcdonalds/latest.json

INSERT INTO brands (slug, name, category)
VALUES ('mcdonald_s', 'McDonald''s', 'fast_food')
ON CONFLICT (slug) DO UPDATE SET name = EXCLUDED.name, updated_at = NOW();

INSERT INTO source_definitions (
    brand_id,
    source_name,
    source_kind,
    source_url,
    parser_name,
    parser_version,
    fetch_method,
    is_active
)
SELECT
    id,
    'deals',
    'offers_page',
    'https://www.mcdonalds.com/us/en-us/deals.html',
    'mcdonalds_parser',
    'v2',
    'http',
    TRUE
FROM brands
WHERE slug = 'mcdonald_s'
ON CONFLICT (brand_id, source_name) DO UPDATE
SET
    source_url = EXCLUDED.source_url,
    source_kind = EXCLUDED.source_kind,
    parser_name = EXCLUDED.parser_name,
    parser_version = EXCLUDED.parser_version,
    updated_at = NOW();

DO $mcd_import$
DECLARE
    v_brand_id BIGINT;
    v_deal_id INTEGER;
    v_menu_item_id INTEGER;
    v_tag_id BIGINT;
BEGIN
    SELECT id INTO v_brand_id FROM brands WHERE slug = 'mcdonald_s';

    INSERT INTO deals (
        brand_id, canonical_key, title, summary, offer_text, terms,
        source_name, source_url, deal_type, store_scope, status, review_state,
        confidence, parser_confidence_score, location_participation_confidence,
        price_text, headline_value_text, headline_price_amount, effective_price_amount,
        discount_amount, discount_percent, requires_app, requires_loyalty,
        requires_new_user, requires_promo_code, requires_delivery, requires_pickup,
        requires_dine_in, excludes_delivery, one_time_use, equal_or_lesser_value,
        limited_time, meal_deal, min_purchase_amount, minimum_quantity,
        start_at, end_at, last_seen_at, freshness_checked_at, raw_attributes
    ) VALUES (
        v_brand_id, 'mcdonald_s:free_snack_wrap_say_less', 'Free Snack Wrap®? Say less.', 'New here? Start with a free Ranch or Spicy Snack Wrap on your first purchase of $1+ when you download the app.* Every $1 you spend earns 100 points, redeemable for free food and more, so keep earning.', 'Free Snack Wrap®? Say less. New here? Start with a free Ranch or Spicy Snack Wrap on your first purchase of $1+ when you download the app.* Every $1 you spend earns 100 points, redeemable for free food and more, so keep earning. *Offer valid 1x thru the last day of the month for new app users at participating McDonald''s. May take up to 48 hours to appear in your deals. Excludes tax. Must opt in to Rewards. Get a Free Snack Wrap in the App', '*Offer valid 1x thru the last day of the month for new app users at participating McDonald''s. May take up to 48 hours to appear in your deals. Excludes tax. Must opt in to Rewards.', 'deals', 'https://www.mcdonalds.com/us/en-us/deals.html', 'free_item', 'participating_locations', 'active', 'auto_approved', 'confirmed', 0.95, 0.65, '$0', '$0', 0.0, 1.0, NULL, NULL, TRUE, TRUE, TRUE, FALSE, FALSE, FALSE, FALSE, FALSE, TRUE, FALSE, FALSE, FALSE, 1.0, NULL, NULL, '2026-04-30', NOW(), NOW(), '{"bold_items": ["free Ranch or Spicy Snack Wrap on your first purchase of $1+"], "list_items": [], "selector": "div.teaser[class*=''publication'']"}'::jsonb
    )
    ON CONFLICT (canonical_key) DO UPDATE SET
        title = EXCLUDED.title,
        summary = EXCLUDED.summary,
        offer_text = EXCLUDED.offer_text,
        terms = EXCLUDED.terms,
        source_name = EXCLUDED.source_name,
        source_url = EXCLUDED.source_url,
        deal_type = EXCLUDED.deal_type,
        store_scope = EXCLUDED.store_scope,
        status = 'active',
        review_state = EXCLUDED.review_state,
        confidence = EXCLUDED.confidence,
        parser_confidence_score = EXCLUDED.parser_confidence_score,
        location_participation_confidence = EXCLUDED.location_participation_confidence,
        price_text = EXCLUDED.price_text,
        headline_value_text = EXCLUDED.headline_value_text,
        headline_price_amount = EXCLUDED.headline_price_amount,
        effective_price_amount = EXCLUDED.effective_price_amount,
        discount_amount = EXCLUDED.discount_amount,
        discount_percent = EXCLUDED.discount_percent,
        requires_app = EXCLUDED.requires_app,
        requires_loyalty = EXCLUDED.requires_loyalty,
        requires_new_user = EXCLUDED.requires_new_user,
        requires_promo_code = EXCLUDED.requires_promo_code,
        requires_delivery = EXCLUDED.requires_delivery,
        requires_pickup = EXCLUDED.requires_pickup,
        requires_dine_in = EXCLUDED.requires_dine_in,
        excludes_delivery = EXCLUDED.excludes_delivery,
        one_time_use = EXCLUDED.one_time_use,
        equal_or_lesser_value = EXCLUDED.equal_or_lesser_value,
        limited_time = EXCLUDED.limited_time,
        meal_deal = EXCLUDED.meal_deal,
        min_purchase_amount = EXCLUDED.min_purchase_amount,
        minimum_quantity = EXCLUDED.minimum_quantity,
        start_at = EXCLUDED.start_at,
        end_at = EXCLUDED.end_at,
        last_seen_at = NOW(),
        freshness_checked_at = NOW(),
        raw_attributes = EXCLUDED.raw_attributes,
        updated_at = NOW()
    RETURNING id INTO v_deal_id;

    DELETE FROM deal_menu_items WHERE deal_id = v_deal_id;
    DELETE FROM deal_conditions WHERE deal_id = v_deal_id;
    DELETE FROM deal_tags WHERE deal_id = v_deal_id;

    INSERT INTO menu_items (brand_id, canonical_key, name, category, description)
    VALUES (v_brand_id, 'ranch_snack_wrap', 'Ranch Snack Wrap', NULL, NULL)
    ON CONFLICT (brand_id, canonical_key) DO UPDATE
        SET name = EXCLUDED.name, updated_at = NOW()
    RETURNING id INTO v_menu_item_id;

    INSERT INTO deal_menu_items (
        deal_id, menu_item_id, item_name_text, item_role, quantity, size_text,
        selection_group, discount_kind, benefit_price_amount, benefit_text,
        match_confidence, notes
    ) VALUES (
        v_deal_id, v_menu_item_id, 'Ranch Snack Wrap', 'discounted_item', 1, NULL, 'snack_wrap_choice', 'free', 0.0, NULL, 'medium', 'Choose one Snack Wrap flavor for free'
    );

    INSERT INTO menu_items (brand_id, canonical_key, name, category, description)
    VALUES (v_brand_id, 'spicy_snack_wrap', 'Spicy Snack Wrap', NULL, NULL)
    ON CONFLICT (brand_id, canonical_key) DO UPDATE
        SET name = EXCLUDED.name, updated_at = NOW()
    RETURNING id INTO v_menu_item_id;

    INSERT INTO deal_menu_items (
        deal_id, menu_item_id, item_name_text, item_role, quantity, size_text,
        selection_group, discount_kind, benefit_price_amount, benefit_text,
        match_confidence, notes
    ) VALUES (
        v_deal_id, v_menu_item_id, 'Spicy Snack Wrap', 'discounted_item', 1, NULL, 'snack_wrap_choice', 'free', 0.0, NULL, 'medium', 'Choose one Snack Wrap flavor for free'
    );

    INSERT INTO deal_conditions (
        deal_id, condition_group, condition_type, operator_text,
        value_text, value_numeric, unit, display_text, raw_text, sort_order
    ) VALUES (
        v_deal_id, 'redemption', 'app_only', NULL, NULL, NULL, NULL, 'Redeem in the McDonald''s app', NULL, 1
    );

    INSERT INTO deal_conditions (
        deal_id, condition_group, condition_type, operator_text,
        value_text, value_numeric, unit, display_text, raw_text, sort_order
    ) VALUES (
        v_deal_id, 'eligibility', 'rewards_opt_in', NULL, NULL, NULL, NULL, 'Must opt in to Rewards', '*Offer valid 1x thru the last day of the month for new app users at participating McDonald''s. May take up to 48 hours to appear in your deals. Excludes tax. Must opt in to Rewards.', 2
    );

    INSERT INTO deal_conditions (
        deal_id, condition_group, condition_type, operator_text,
        value_text, value_numeric, unit, display_text, raw_text, sort_order
    ) VALUES (
        v_deal_id, 'eligibility', 'new_user_only', NULL, NULL, NULL, NULL, 'Only for new app users', NULL, 3
    );

    INSERT INTO deal_conditions (
        deal_id, condition_group, condition_type, operator_text,
        value_text, value_numeric, unit, display_text, raw_text, sort_order
    ) VALUES (
        v_deal_id, 'redemption', 'one_time_use', NULL, NULL, NULL, NULL, 'One-time use', '*Offer valid 1x thru the last day of the month for new app users at participating McDonald''s. May take up to 48 hours to appear in your deals. Excludes tax. Must opt in to Rewards.', 4
    );

    INSERT INTO deal_conditions (
        deal_id, condition_group, condition_type, operator_text,
        value_text, value_numeric, unit, display_text, raw_text, sort_order
    ) VALUES (
        v_deal_id, 'availability', 'participating_locations_only', NULL, NULL, NULL, NULL, 'Only at participating locations', '*Offer valid 1x thru the last day of the month for new app users at participating McDonald''s. May take up to 48 hours to appear in your deals. Excludes tax. Must opt in to Rewards.', 5
    );

    INSERT INTO deal_conditions (
        deal_id, condition_group, condition_type, operator_text,
        value_text, value_numeric, unit, display_text, raw_text, sort_order
    ) VALUES (
        v_deal_id, 'timing', 'valid_through', '<=', '2026-04-30', NULL, NULL, 'Valid through 2026-04-30', '*Offer valid 1x thru the last day of the month for new app users at participating McDonald''s. May take up to 48 hours to appear in your deals. Excludes tax. Must opt in to Rewards.', 6
    );

    INSERT INTO deal_conditions (
        deal_id, condition_group, condition_type, operator_text,
        value_text, value_numeric, unit, display_text, raw_text, sort_order
    ) VALUES (
        v_deal_id, 'pricing', 'min_purchase_amount', '>=', NULL, 1.0, 'USD', 'Requires at least $1 purchase', 'New here? Start with a free Ranch or Spicy Snack Wrap on your first purchase of $1+ when you download the app.* Every $1 you spend earns 100 points, redeemable for free food and more, so keep earning.', 7
    );

    SELECT id INTO v_tag_id FROM tags WHERE slug = 'app_required';
    IF v_tag_id IS NOT NULL THEN
        INSERT INTO deal_tags (deal_id, tag_id) VALUES (v_deal_id, v_tag_id) ON CONFLICT DO NOTHING;
    END IF;

    SELECT id INTO v_tag_id FROM tags WHERE slug = 'chicken';
    IF v_tag_id IS NOT NULL THEN
        INSERT INTO deal_tags (deal_id, tag_id) VALUES (v_deal_id, v_tag_id) ON CONFLICT DO NOTHING;
    END IF;

    SELECT id INTO v_tag_id FROM tags WHERE slug = 'loyalty_required';
    IF v_tag_id IS NOT NULL THEN
        INSERT INTO deal_tags (deal_id, tag_id) VALUES (v_deal_id, v_tag_id) ON CONFLICT DO NOTHING;
    END IF;

    SELECT id INTO v_tag_id FROM tags WHERE slug = 'min_purchase';
    IF v_tag_id IS NOT NULL THEN
        INSERT INTO deal_tags (deal_id, tag_id) VALUES (v_deal_id, v_tag_id) ON CONFLICT DO NOTHING;
    END IF;

    SELECT id INTO v_tag_id FROM tags WHERE slug = 'new_user_only';
    IF v_tag_id IS NOT NULL THEN
        INSERT INTO deal_tags (deal_id, tag_id) VALUES (v_deal_id, v_tag_id) ON CONFLICT DO NOTHING;
    END IF;

    SELECT id INTO v_tag_id FROM tags WHERE slug = 'one_time_use';
    IF v_tag_id IS NOT NULL THEN
        INSERT INTO deal_tags (deal_id, tag_id) VALUES (v_deal_id, v_tag_id) ON CONFLICT DO NOTHING;
    END IF;

    INSERT INTO deals (
        brand_id, canonical_key, title, summary, offer_text, terms,
        source_name, source_url, deal_type, store_scope, status, review_state,
        confidence, parser_confidence_score, location_participation_confidence,
        price_text, headline_value_text, headline_price_amount, effective_price_amount,
        discount_amount, discount_percent, requires_app, requires_loyalty,
        requires_new_user, requires_promo_code, requires_delivery, requires_pickup,
        requires_dine_in, excludes_delivery, one_time_use, equal_or_lesser_value,
        limited_time, meal_deal, min_purchase_amount, minimum_quantity,
        start_at, end_at, last_seen_at, freshness_checked_at, raw_attributes
    ) VALUES (
        v_brand_id, 'mcdonald_s:wanna_save_do_it_with_mcvalue', 'Wanna save $ $? Do it with McValue', 'Get more than you expect (and for less) with meal deals, all-day deals, stuff-you-can’t-stop-thinking-about deals & more with McValue . Check out the three ways to save.* Meal Deals starting at $5 Buy one, Add one for $1 all day long App Exclusive Deals', 'Wanna save $ $? Do it with McValue Get more than you expect (and for less) with meal deals, all-day deals, stuff-you-can’t-stop-thinking-about deals & more with McValue . Check out the three ways to save.* Meal Deals starting at $5 Buy one, Add one for $1 all day long App Exclusive Deals *Prices and participation may vary. Meal Deal for a limited time only. Buy one add one for $1 valid for item of equal or lesser value. Must opt in to Rewards for app deals. Order in the App', '*Prices and participation may vary. Meal Deal for a limited time only. Buy one add one for $1 valid for item of equal or lesser value. Must opt in to Rewards for app deals.', 'deals', 'https://www.mcdonalds.com/us/en-us/deals.html', 'value_menu', 'participating_locations', 'active', 'auto_approved', 'confirmed', 0.95, 0.65, '$5', '$5', 5.0, NULL, NULL, NULL, TRUE, TRUE, FALSE, FALSE, FALSE, FALSE, FALSE, FALSE, FALSE, TRUE, TRUE, TRUE, NULL, NULL, NULL, NULL, NOW(), NOW(), '{"bold_items": ["Meal Deals starting at $5", "Buy one, Add one for $1 all day long", "App Exclusive Deals"], "list_items": ["Meal Deals starting at $5", "Buy one, Add one for $1 all day long", "App Exclusive Deals"], "selector": "div.teaser[class*=''publication'']", "suboffers": ["Meal Deals starting at $5", "Buy one, Add one for $1 all day long", "App Exclusive Deals"]}'::jsonb
    )
    ON CONFLICT (canonical_key) DO UPDATE SET
        title = EXCLUDED.title,
        summary = EXCLUDED.summary,
        offer_text = EXCLUDED.offer_text,
        terms = EXCLUDED.terms,
        source_name = EXCLUDED.source_name,
        source_url = EXCLUDED.source_url,
        deal_type = EXCLUDED.deal_type,
        store_scope = EXCLUDED.store_scope,
        status = 'active',
        review_state = EXCLUDED.review_state,
        confidence = EXCLUDED.confidence,
        parser_confidence_score = EXCLUDED.parser_confidence_score,
        location_participation_confidence = EXCLUDED.location_participation_confidence,
        price_text = EXCLUDED.price_text,
        headline_value_text = EXCLUDED.headline_value_text,
        headline_price_amount = EXCLUDED.headline_price_amount,
        effective_price_amount = EXCLUDED.effective_price_amount,
        discount_amount = EXCLUDED.discount_amount,
        discount_percent = EXCLUDED.discount_percent,
        requires_app = EXCLUDED.requires_app,
        requires_loyalty = EXCLUDED.requires_loyalty,
        requires_new_user = EXCLUDED.requires_new_user,
        requires_promo_code = EXCLUDED.requires_promo_code,
        requires_delivery = EXCLUDED.requires_delivery,
        requires_pickup = EXCLUDED.requires_pickup,
        requires_dine_in = EXCLUDED.requires_dine_in,
        excludes_delivery = EXCLUDED.excludes_delivery,
        one_time_use = EXCLUDED.one_time_use,
        equal_or_lesser_value = EXCLUDED.equal_or_lesser_value,
        limited_time = EXCLUDED.limited_time,
        meal_deal = EXCLUDED.meal_deal,
        min_purchase_amount = EXCLUDED.min_purchase_amount,
        minimum_quantity = EXCLUDED.minimum_quantity,
        start_at = EXCLUDED.start_at,
        end_at = EXCLUDED.end_at,
        last_seen_at = NOW(),
        freshness_checked_at = NOW(),
        raw_attributes = EXCLUDED.raw_attributes,
        updated_at = NOW()
    RETURNING id INTO v_deal_id;

    DELETE FROM deal_menu_items WHERE deal_id = v_deal_id;
    DELETE FROM deal_conditions WHERE deal_id = v_deal_id;
    DELETE FROM deal_tags WHERE deal_id = v_deal_id;

    INSERT INTO deal_conditions (
        deal_id, condition_group, condition_type, operator_text,
        value_text, value_numeric, unit, display_text, raw_text, sort_order
    ) VALUES (
        v_deal_id, 'redemption', 'app_only', NULL, NULL, NULL, NULL, 'Redeem in the McDonald''s app', NULL, 1
    );

    INSERT INTO deal_conditions (
        deal_id, condition_group, condition_type, operator_text,
        value_text, value_numeric, unit, display_text, raw_text, sort_order
    ) VALUES (
        v_deal_id, 'eligibility', 'rewards_opt_in', NULL, NULL, NULL, NULL, 'Must opt in to Rewards', '*Prices and participation may vary. Meal Deal for a limited time only. Buy one add one for $1 valid for item of equal or lesser value. Must opt in to Rewards for app deals.', 2
    );

    INSERT INTO deal_conditions (
        deal_id, condition_group, condition_type, operator_text,
        value_text, value_numeric, unit, display_text, raw_text, sort_order
    ) VALUES (
        v_deal_id, 'timing', 'limited_time', NULL, NULL, NULL, NULL, 'Limited time deal', '*Prices and participation may vary. Meal Deal for a limited time only. Buy one add one for $1 valid for item of equal or lesser value. Must opt in to Rewards for app deals.', 3
    );

    INSERT INTO deal_conditions (
        deal_id, condition_group, condition_type, operator_text,
        value_text, value_numeric, unit, display_text, raw_text, sort_order
    ) VALUES (
        v_deal_id, 'pricing', 'equal_or_lesser_value', NULL, NULL, NULL, NULL, 'Second item must be equal or lesser value', '*Prices and participation may vary. Meal Deal for a limited time only. Buy one add one for $1 valid for item of equal or lesser value. Must opt in to Rewards for app deals.', 4
    );

    INSERT INTO deal_conditions (
        deal_id, condition_group, condition_type, operator_text,
        value_text, value_numeric, unit, display_text, raw_text, sort_order
    ) VALUES (
        v_deal_id, 'availability', 'participating_locations_only', NULL, NULL, NULL, NULL, 'Only at participating locations', '*Prices and participation may vary. Meal Deal for a limited time only. Buy one add one for $1 valid for item of equal or lesser value. Must opt in to Rewards for app deals.', 5
    );

    SELECT id INTO v_tag_id FROM tags WHERE slug = 'app_required';
    IF v_tag_id IS NOT NULL THEN
        INSERT INTO deal_tags (deal_id, tag_id) VALUES (v_deal_id, v_tag_id) ON CONFLICT DO NOTHING;
    END IF;

    SELECT id INTO v_tag_id FROM tags WHERE slug = 'limited_time';
    IF v_tag_id IS NOT NULL THEN
        INSERT INTO deal_tags (deal_id, tag_id) VALUES (v_deal_id, v_tag_id) ON CONFLICT DO NOTHING;
    END IF;

    SELECT id INTO v_tag_id FROM tags WHERE slug = 'loyalty_required';
    IF v_tag_id IS NOT NULL THEN
        INSERT INTO deal_tags (deal_id, tag_id) VALUES (v_deal_id, v_tag_id) ON CONFLICT DO NOTHING;
    END IF;

    SELECT id INTO v_tag_id FROM tags WHERE slug = 'meal_deal';
    IF v_tag_id IS NOT NULL THEN
        INSERT INTO deal_tags (deal_id, tag_id) VALUES (v_deal_id, v_tag_id) ON CONFLICT DO NOTHING;
    END IF;

    INSERT INTO deals (
        brand_id, canonical_key, title, summary, offer_text, terms,
        source_name, source_url, deal_type, store_scope, status, review_state,
        confidence, parser_confidence_score, location_participation_confidence,
        price_text, headline_value_text, headline_price_amount, effective_price_amount,
        discount_amount, discount_percent, requires_app, requires_loyalty,
        requires_new_user, requires_promo_code, requires_delivery, requires_pickup,
        requires_dine_in, excludes_delivery, one_time_use, equal_or_lesser_value,
        limited_time, meal_deal, min_purchase_amount, minimum_quantity,
        start_at, end_at, last_seen_at, freshness_checked_at, raw_attributes
    ) VALUES (
        v_brand_id, 'mcdonald_s:meal_deals_get_more_than_you_expect', 'Meal Deals: Get more than you expect', 'Like a 4 piece Chicken McNuggets® , small Fries and small soft drink with your choice of a sandwich, all for the low, from: The McChicken® Meal Deal for $5 The McDouble® Meal Deal starting at $5* The new Daily Double Meal Deal starting at $6*', 'Meal Deals: Get more than you expect Like a 4 piece Chicken McNuggets® , small Fries and small soft drink with your choice of a sandwich, all for the low, from: The McChicken® Meal Deal for $5 The McDouble® Meal Deal starting at $5* The new Daily Double Meal Deal starting at $6* *Price and participation vary. McDouble Meal Deal is $5.50 and $6 in some areas. Daily Double Meal Deal is $7 in some areas. Order in the App', '*Price and participation vary. McDouble Meal Deal is $5.50 and $6 in some areas. Daily Double Meal Deal is $7 in some areas.', 'deals', 'https://www.mcdonalds.com/us/en-us/deals.html', 'bundle_price', 'participating_locations', 'active', 'auto_approved', 'confirmed', 0.95, 0.65, '$5', '$5', 5.0, 5.0, NULL, NULL, TRUE, FALSE, FALSE, FALSE, FALSE, FALSE, FALSE, FALSE, FALSE, FALSE, FALSE, TRUE, NULL, NULL, NULL, NULL, NOW(), NOW(), '{"bold_items": ["4 piece Chicken McNuggets", "small Fries", "small soft drink", "The McChicken Meal Deal", "The McDouble Meal Deal", "The new Daily Double Meal Deal"], "list_items": ["The McChicken Meal Deal for $5", "The McDouble Meal Deal starting at $5", "The new Daily Double Meal Deal starting at $6"], "selector": "div.teaser[class*=''publication'']"}'::jsonb
    )
    ON CONFLICT (canonical_key) DO UPDATE SET
        title = EXCLUDED.title,
        summary = EXCLUDED.summary,
        offer_text = EXCLUDED.offer_text,
        terms = EXCLUDED.terms,
        source_name = EXCLUDED.source_name,
        source_url = EXCLUDED.source_url,
        deal_type = EXCLUDED.deal_type,
        store_scope = EXCLUDED.store_scope,
        status = 'active',
        review_state = EXCLUDED.review_state,
        confidence = EXCLUDED.confidence,
        parser_confidence_score = EXCLUDED.parser_confidence_score,
        location_participation_confidence = EXCLUDED.location_participation_confidence,
        price_text = EXCLUDED.price_text,
        headline_value_text = EXCLUDED.headline_value_text,
        headline_price_amount = EXCLUDED.headline_price_amount,
        effective_price_amount = EXCLUDED.effective_price_amount,
        discount_amount = EXCLUDED.discount_amount,
        discount_percent = EXCLUDED.discount_percent,
        requires_app = EXCLUDED.requires_app,
        requires_loyalty = EXCLUDED.requires_loyalty,
        requires_new_user = EXCLUDED.requires_new_user,
        requires_promo_code = EXCLUDED.requires_promo_code,
        requires_delivery = EXCLUDED.requires_delivery,
        requires_pickup = EXCLUDED.requires_pickup,
        requires_dine_in = EXCLUDED.requires_dine_in,
        excludes_delivery = EXCLUDED.excludes_delivery,
        one_time_use = EXCLUDED.one_time_use,
        equal_or_lesser_value = EXCLUDED.equal_or_lesser_value,
        limited_time = EXCLUDED.limited_time,
        meal_deal = EXCLUDED.meal_deal,
        min_purchase_amount = EXCLUDED.min_purchase_amount,
        minimum_quantity = EXCLUDED.minimum_quantity,
        start_at = EXCLUDED.start_at,
        end_at = EXCLUDED.end_at,
        last_seen_at = NOW(),
        freshness_checked_at = NOW(),
        raw_attributes = EXCLUDED.raw_attributes,
        updated_at = NOW()
    RETURNING id INTO v_deal_id;

    DELETE FROM deal_menu_items WHERE deal_id = v_deal_id;
    DELETE FROM deal_conditions WHERE deal_id = v_deal_id;
    DELETE FROM deal_tags WHERE deal_id = v_deal_id;

    INSERT INTO menu_items (brand_id, canonical_key, name, category, description)
    VALUES (v_brand_id, '4_piece_chicken_mcnuggets', '4 piece Chicken McNuggets', NULL, NULL)
    ON CONFLICT (brand_id, canonical_key) DO UPDATE
        SET name = EXCLUDED.name, updated_at = NOW()
    RETURNING id INTO v_menu_item_id;

    INSERT INTO deal_menu_items (
        deal_id, menu_item_id, item_name_text, item_role, quantity, size_text,
        selection_group, discount_kind, benefit_price_amount, benefit_text,
        match_confidence, notes
    ) VALUES (
        v_deal_id, v_menu_item_id, '4 piece Chicken McNuggets', 'included_item', 1, NULL, NULL, NULL, NULL, NULL, 'medium', NULL
    );

    INSERT INTO menu_items (brand_id, canonical_key, name, category, description)
    VALUES (v_brand_id, 'small_fries', 'small Fries', NULL, NULL)
    ON CONFLICT (brand_id, canonical_key) DO UPDATE
        SET name = EXCLUDED.name, updated_at = NOW()
    RETURNING id INTO v_menu_item_id;

    INSERT INTO deal_menu_items (
        deal_id, menu_item_id, item_name_text, item_role, quantity, size_text,
        selection_group, discount_kind, benefit_price_amount, benefit_text,
        match_confidence, notes
    ) VALUES (
        v_deal_id, v_menu_item_id, 'small Fries', 'included_item', 1, NULL, NULL, NULL, NULL, NULL, 'medium', NULL
    );

    INSERT INTO menu_items (brand_id, canonical_key, name, category, description)
    VALUES (v_brand_id, 'small_soft_drink', 'small soft drink', NULL, NULL)
    ON CONFLICT (brand_id, canonical_key) DO UPDATE
        SET name = EXCLUDED.name, updated_at = NOW()
    RETURNING id INTO v_menu_item_id;

    INSERT INTO deal_menu_items (
        deal_id, menu_item_id, item_name_text, item_role, quantity, size_text,
        selection_group, discount_kind, benefit_price_amount, benefit_text,
        match_confidence, notes
    ) VALUES (
        v_deal_id, v_menu_item_id, 'small soft drink', 'included_item', 1, NULL, NULL, NULL, NULL, NULL, 'medium', NULL
    );

    INSERT INTO menu_items (brand_id, canonical_key, name, category, description)
    VALUES (v_brand_id, 'mcchicken', 'McChicken', NULL, NULL)
    ON CONFLICT (brand_id, canonical_key) DO UPDATE
        SET name = EXCLUDED.name, updated_at = NOW()
    RETURNING id INTO v_menu_item_id;

    INSERT INTO deal_menu_items (
        deal_id, menu_item_id, item_name_text, item_role, quantity, size_text,
        selection_group, discount_kind, benefit_price_amount, benefit_text,
        match_confidence, notes
    ) VALUES (
        v_deal_id, v_menu_item_id, 'McChicken', 'choice_item', 1, NULL, 'meal_deal_choice', 'bundle_price', 5.0, NULL, 'medium', 'Choose one sandwich for the meal deal bundle'
    );

    INSERT INTO menu_items (brand_id, canonical_key, name, category, description)
    VALUES (v_brand_id, 'mcdouble', 'McDouble', NULL, NULL)
    ON CONFLICT (brand_id, canonical_key) DO UPDATE
        SET name = EXCLUDED.name, updated_at = NOW()
    RETURNING id INTO v_menu_item_id;

    INSERT INTO deal_menu_items (
        deal_id, menu_item_id, item_name_text, item_role, quantity, size_text,
        selection_group, discount_kind, benefit_price_amount, benefit_text,
        match_confidence, notes
    ) VALUES (
        v_deal_id, v_menu_item_id, 'McDouble', 'choice_item', 1, NULL, 'meal_deal_choice', 'bundle_price', 5.0, NULL, 'medium', 'Choose one sandwich for the meal deal bundle'
    );

    INSERT INTO menu_items (brand_id, canonical_key, name, category, description)
    VALUES (v_brand_id, 'daily_double', 'Daily Double', NULL, NULL)
    ON CONFLICT (brand_id, canonical_key) DO UPDATE
        SET name = EXCLUDED.name, updated_at = NOW()
    RETURNING id INTO v_menu_item_id;

    INSERT INTO deal_menu_items (
        deal_id, menu_item_id, item_name_text, item_role, quantity, size_text,
        selection_group, discount_kind, benefit_price_amount, benefit_text,
        match_confidence, notes
    ) VALUES (
        v_deal_id, v_menu_item_id, 'Daily Double', 'choice_item', 1, NULL, 'meal_deal_choice', 'bundle_price', 6.0, NULL, 'medium', 'Choose one sandwich for the meal deal bundle'
    );

    INSERT INTO deal_conditions (
        deal_id, condition_group, condition_type, operator_text,
        value_text, value_numeric, unit, display_text, raw_text, sort_order
    ) VALUES (
        v_deal_id, 'redemption', 'app_only', NULL, NULL, NULL, NULL, 'Redeem in the McDonald''s app', NULL, 1
    );

    INSERT INTO deal_conditions (
        deal_id, condition_group, condition_type, operator_text,
        value_text, value_numeric, unit, display_text, raw_text, sort_order
    ) VALUES (
        v_deal_id, 'availability', 'participating_locations_only', NULL, NULL, NULL, NULL, 'Only at participating locations', '*Price and participation vary. McDouble Meal Deal is $5.50 and $6 in some areas. Daily Double Meal Deal is $7 in some areas.', 2
    );

    INSERT INTO deal_conditions (
        deal_id, condition_group, condition_type, operator_text,
        value_text, value_numeric, unit, display_text, raw_text, sort_order
    ) VALUES (
        v_deal_id, 'pricing', 'meal_deal', NULL, NULL, NULL, NULL, 'Meal deal bundle', 'Like a 4 piece Chicken McNuggets® , small Fries and small soft drink with your choice of a sandwich, all for the low, from: The McChicken® Meal Deal for $5 The McDouble® Meal Deal starting at $5* The new Daily Double Meal Deal starting at $6*', 3
    );

    SELECT id INTO v_tag_id FROM tags WHERE slug = 'app_required';
    IF v_tag_id IS NOT NULL THEN
        INSERT INTO deal_tags (deal_id, tag_id) VALUES (v_deal_id, v_tag_id) ON CONFLICT DO NOTHING;
    END IF;

    SELECT id INTO v_tag_id FROM tags WHERE slug = 'beef';
    IF v_tag_id IS NOT NULL THEN
        INSERT INTO deal_tags (deal_id, tag_id) VALUES (v_deal_id, v_tag_id) ON CONFLICT DO NOTHING;
    END IF;

    SELECT id INTO v_tag_id FROM tags WHERE slug = 'burger';
    IF v_tag_id IS NOT NULL THEN
        INSERT INTO deal_tags (deal_id, tag_id) VALUES (v_deal_id, v_tag_id) ON CONFLICT DO NOTHING;
    END IF;

    SELECT id INTO v_tag_id FROM tags WHERE slug = 'chicken';
    IF v_tag_id IS NOT NULL THEN
        INSERT INTO deal_tags (deal_id, tag_id) VALUES (v_deal_id, v_tag_id) ON CONFLICT DO NOTHING;
    END IF;

    SELECT id INTO v_tag_id FROM tags WHERE slug = 'drink';
    IF v_tag_id IS NOT NULL THEN
        INSERT INTO deal_tags (deal_id, tag_id) VALUES (v_deal_id, v_tag_id) ON CONFLICT DO NOTHING;
    END IF;

    SELECT id INTO v_tag_id FROM tags WHERE slug = 'fries';
    IF v_tag_id IS NOT NULL THEN
        INSERT INTO deal_tags (deal_id, tag_id) VALUES (v_deal_id, v_tag_id) ON CONFLICT DO NOTHING;
    END IF;

    SELECT id INTO v_tag_id FROM tags WHERE slug = 'meal_deal';
    IF v_tag_id IS NOT NULL THEN
        INSERT INTO deal_tags (deal_id, tag_id) VALUES (v_deal_id, v_tag_id) ON CONFLICT DO NOTHING;
    END IF;

    INSERT INTO deals (
        brand_id, canonical_key, title, summary, offer_text, terms,
        source_name, source_url, deal_type, store_scope, status, review_state,
        confidence, parser_confidence_score, location_participation_confidence,
        price_text, headline_value_text, headline_price_amount, effective_price_amount,
        discount_amount, discount_percent, requires_app, requires_loyalty,
        requires_new_user, requires_promo_code, requires_delivery, requires_pickup,
        requires_dine_in, excludes_delivery, one_time_use, equal_or_lesser_value,
        limited_time, meal_deal, min_purchase_amount, minimum_quantity,
        start_at, end_at, last_seen_at, freshness_checked_at, raw_attributes
    ) VALUES (
        v_brand_id, 'mcdonald_s:buy_one_add_one_1_breakfast', 'Buy one, Add one $1: Breakfast', 'Snag an item off the menu and add a different one (or the same one) for just a buck*, choosing from: Sausage McMuffin® Sausage Biscuit Sausage Burrito Hash Browns', 'Buy one, Add one $1: Breakfast Snag an item off the menu and add a different one (or the same one) for just a buck*, choosing from: Sausage McMuffin® Sausage Biscuit Sausage Burrito Hash Browns *Prices and participation may vary. Valid for item of equal or lesser value. Excludes delivery. Order in the App', '*Prices and participation may vary. Valid for item of equal or lesser value. Excludes delivery.', 'deals', 'https://www.mcdonalds.com/us/en-us/deals.html', 'add_on_price', 'participating_locations', 'active', 'auto_approved', 'confirmed', 0.95, 0.65, '$1', '$1', 1.0, NULL, NULL, NULL, TRUE, FALSE, FALSE, FALSE, FALSE, FALSE, FALSE, TRUE, FALSE, TRUE, FALSE, FALSE, NULL, 2, NULL, NULL, NOW(), NOW(), '{"bold_items": ["Sausage McMuffin", "Sausage Biscuit", "Sausage Burrito", "Hash Browns"], "list_items": ["Sausage McMuffin", "Sausage Biscuit", "Sausage Burrito", "Hash Browns"], "selector": "div.teaser[class*=''publication'']"}'::jsonb
    )
    ON CONFLICT (canonical_key) DO UPDATE SET
        title = EXCLUDED.title,
        summary = EXCLUDED.summary,
        offer_text = EXCLUDED.offer_text,
        terms = EXCLUDED.terms,
        source_name = EXCLUDED.source_name,
        source_url = EXCLUDED.source_url,
        deal_type = EXCLUDED.deal_type,
        store_scope = EXCLUDED.store_scope,
        status = 'active',
        review_state = EXCLUDED.review_state,
        confidence = EXCLUDED.confidence,
        parser_confidence_score = EXCLUDED.parser_confidence_score,
        location_participation_confidence = EXCLUDED.location_participation_confidence,
        price_text = EXCLUDED.price_text,
        headline_value_text = EXCLUDED.headline_value_text,
        headline_price_amount = EXCLUDED.headline_price_amount,
        effective_price_amount = EXCLUDED.effective_price_amount,
        discount_amount = EXCLUDED.discount_amount,
        discount_percent = EXCLUDED.discount_percent,
        requires_app = EXCLUDED.requires_app,
        requires_loyalty = EXCLUDED.requires_loyalty,
        requires_new_user = EXCLUDED.requires_new_user,
        requires_promo_code = EXCLUDED.requires_promo_code,
        requires_delivery = EXCLUDED.requires_delivery,
        requires_pickup = EXCLUDED.requires_pickup,
        requires_dine_in = EXCLUDED.requires_dine_in,
        excludes_delivery = EXCLUDED.excludes_delivery,
        one_time_use = EXCLUDED.one_time_use,
        equal_or_lesser_value = EXCLUDED.equal_or_lesser_value,
        limited_time = EXCLUDED.limited_time,
        meal_deal = EXCLUDED.meal_deal,
        min_purchase_amount = EXCLUDED.min_purchase_amount,
        minimum_quantity = EXCLUDED.minimum_quantity,
        start_at = EXCLUDED.start_at,
        end_at = EXCLUDED.end_at,
        last_seen_at = NOW(),
        freshness_checked_at = NOW(),
        raw_attributes = EXCLUDED.raw_attributes,
        updated_at = NOW()
    RETURNING id INTO v_deal_id;

    DELETE FROM deal_menu_items WHERE deal_id = v_deal_id;
    DELETE FROM deal_conditions WHERE deal_id = v_deal_id;
    DELETE FROM deal_tags WHERE deal_id = v_deal_id;

    INSERT INTO menu_items (brand_id, canonical_key, name, category, description)
    VALUES (v_brand_id, 'sausage_mcmuffin', 'Sausage McMuffin', NULL, NULL)
    ON CONFLICT (brand_id, canonical_key) DO UPDATE
        SET name = EXCLUDED.name, updated_at = NOW()
    RETURNING id INTO v_menu_item_id;

    INSERT INTO deal_menu_items (
        deal_id, menu_item_id, item_name_text, item_role, quantity, size_text,
        selection_group, discount_kind, benefit_price_amount, benefit_text,
        match_confidence, notes
    ) VALUES (
        v_deal_id, v_menu_item_id, 'Sausage McMuffin', 'eligible_item', 1, NULL, 'breakfast', NULL, NULL, NULL, 'medium', NULL
    );

    INSERT INTO menu_items (brand_id, canonical_key, name, category, description)
    VALUES (v_brand_id, 'sausage_mcmuffin', 'Sausage McMuffin', NULL, NULL)
    ON CONFLICT (brand_id, canonical_key) DO UPDATE
        SET name = EXCLUDED.name, updated_at = NOW()
    RETURNING id INTO v_menu_item_id;

    INSERT INTO deal_menu_items (
        deal_id, menu_item_id, item_name_text, item_role, quantity, size_text,
        selection_group, discount_kind, benefit_price_amount, benefit_text,
        match_confidence, notes
    ) VALUES (
        v_deal_id, v_menu_item_id, 'Sausage McMuffin', 'discounted_item', 1, NULL, 'breakfast', 'fixed_price', 1.0, NULL, 'medium', 'Second eligible item priced at $1'
    );

    INSERT INTO menu_items (brand_id, canonical_key, name, category, description)
    VALUES (v_brand_id, 'sausage_biscuit', 'Sausage Biscuit', NULL, NULL)
    ON CONFLICT (brand_id, canonical_key) DO UPDATE
        SET name = EXCLUDED.name, updated_at = NOW()
    RETURNING id INTO v_menu_item_id;

    INSERT INTO deal_menu_items (
        deal_id, menu_item_id, item_name_text, item_role, quantity, size_text,
        selection_group, discount_kind, benefit_price_amount, benefit_text,
        match_confidence, notes
    ) VALUES (
        v_deal_id, v_menu_item_id, 'Sausage Biscuit', 'eligible_item', 1, NULL, 'breakfast', NULL, NULL, NULL, 'medium', NULL
    );

    INSERT INTO menu_items (brand_id, canonical_key, name, category, description)
    VALUES (v_brand_id, 'sausage_biscuit', 'Sausage Biscuit', NULL, NULL)
    ON CONFLICT (brand_id, canonical_key) DO UPDATE
        SET name = EXCLUDED.name, updated_at = NOW()
    RETURNING id INTO v_menu_item_id;

    INSERT INTO deal_menu_items (
        deal_id, menu_item_id, item_name_text, item_role, quantity, size_text,
        selection_group, discount_kind, benefit_price_amount, benefit_text,
        match_confidence, notes
    ) VALUES (
        v_deal_id, v_menu_item_id, 'Sausage Biscuit', 'discounted_item', 1, NULL, 'breakfast', 'fixed_price', 1.0, NULL, 'medium', 'Second eligible item priced at $1'
    );

    INSERT INTO menu_items (brand_id, canonical_key, name, category, description)
    VALUES (v_brand_id, 'sausage_burrito', 'Sausage Burrito', NULL, NULL)
    ON CONFLICT (brand_id, canonical_key) DO UPDATE
        SET name = EXCLUDED.name, updated_at = NOW()
    RETURNING id INTO v_menu_item_id;

    INSERT INTO deal_menu_items (
        deal_id, menu_item_id, item_name_text, item_role, quantity, size_text,
        selection_group, discount_kind, benefit_price_amount, benefit_text,
        match_confidence, notes
    ) VALUES (
        v_deal_id, v_menu_item_id, 'Sausage Burrito', 'eligible_item', 1, NULL, 'breakfast', NULL, NULL, NULL, 'medium', NULL
    );

    INSERT INTO menu_items (brand_id, canonical_key, name, category, description)
    VALUES (v_brand_id, 'sausage_burrito', 'Sausage Burrito', NULL, NULL)
    ON CONFLICT (brand_id, canonical_key) DO UPDATE
        SET name = EXCLUDED.name, updated_at = NOW()
    RETURNING id INTO v_menu_item_id;

    INSERT INTO deal_menu_items (
        deal_id, menu_item_id, item_name_text, item_role, quantity, size_text,
        selection_group, discount_kind, benefit_price_amount, benefit_text,
        match_confidence, notes
    ) VALUES (
        v_deal_id, v_menu_item_id, 'Sausage Burrito', 'discounted_item', 1, NULL, 'breakfast', 'fixed_price', 1.0, NULL, 'medium', 'Second eligible item priced at $1'
    );

    INSERT INTO menu_items (brand_id, canonical_key, name, category, description)
    VALUES (v_brand_id, 'hash_browns', 'Hash Browns', NULL, NULL)
    ON CONFLICT (brand_id, canonical_key) DO UPDATE
        SET name = EXCLUDED.name, updated_at = NOW()
    RETURNING id INTO v_menu_item_id;

    INSERT INTO deal_menu_items (
        deal_id, menu_item_id, item_name_text, item_role, quantity, size_text,
        selection_group, discount_kind, benefit_price_amount, benefit_text,
        match_confidence, notes
    ) VALUES (
        v_deal_id, v_menu_item_id, 'Hash Browns', 'eligible_item', 1, NULL, 'breakfast', NULL, NULL, NULL, 'medium', NULL
    );

    INSERT INTO menu_items (brand_id, canonical_key, name, category, description)
    VALUES (v_brand_id, 'hash_browns', 'Hash Browns', NULL, NULL)
    ON CONFLICT (brand_id, canonical_key) DO UPDATE
        SET name = EXCLUDED.name, updated_at = NOW()
    RETURNING id INTO v_menu_item_id;

    INSERT INTO deal_menu_items (
        deal_id, menu_item_id, item_name_text, item_role, quantity, size_text,
        selection_group, discount_kind, benefit_price_amount, benefit_text,
        match_confidence, notes
    ) VALUES (
        v_deal_id, v_menu_item_id, 'Hash Browns', 'discounted_item', 1, NULL, 'breakfast', 'fixed_price', 1.0, NULL, 'medium', 'Second eligible item priced at $1'
    );

    INSERT INTO deal_conditions (
        deal_id, condition_group, condition_type, operator_text,
        value_text, value_numeric, unit, display_text, raw_text, sort_order
    ) VALUES (
        v_deal_id, 'redemption', 'app_only', NULL, NULL, NULL, NULL, 'Redeem in the McDonald''s app', NULL, 1
    );

    INSERT INTO deal_conditions (
        deal_id, condition_group, condition_type, operator_text,
        value_text, value_numeric, unit, display_text, raw_text, sort_order
    ) VALUES (
        v_deal_id, 'pricing', 'equal_or_lesser_value', NULL, NULL, NULL, NULL, 'Second item must be equal or lesser value', '*Prices and participation may vary. Valid for item of equal or lesser value. Excludes delivery.', 2
    );

    INSERT INTO deal_conditions (
        deal_id, condition_group, condition_type, operator_text,
        value_text, value_numeric, unit, display_text, raw_text, sort_order
    ) VALUES (
        v_deal_id, 'fulfillment', 'excludes_delivery', NULL, NULL, NULL, NULL, 'Not valid for delivery', '*Prices and participation may vary. Valid for item of equal or lesser value. Excludes delivery.', 3
    );

    INSERT INTO deal_conditions (
        deal_id, condition_group, condition_type, operator_text,
        value_text, value_numeric, unit, display_text, raw_text, sort_order
    ) VALUES (
        v_deal_id, 'availability', 'participating_locations_only', NULL, NULL, NULL, NULL, 'Only at participating locations', '*Prices and participation may vary. Valid for item of equal or lesser value. Excludes delivery.', 4
    );

    INSERT INTO deal_conditions (
        deal_id, condition_group, condition_type, operator_text,
        value_text, value_numeric, unit, display_text, raw_text, sort_order
    ) VALUES (
        v_deal_id, 'pricing', 'minimum_quantity', '>=', NULL, 2, 'items', 'Buy one eligible item and add a second for $1', 'Snag an item off the menu and add a different one (or the same one) for just a buck*, choosing from: Sausage McMuffin® Sausage Biscuit Sausage Burrito Hash Browns', 5
    );

    INSERT INTO deal_conditions (
        deal_id, condition_group, condition_type, operator_text,
        value_text, value_numeric, unit, display_text, raw_text, sort_order
    ) VALUES (
        v_deal_id, 'timing', 'daypart', NULL, 'breakfast', NULL, NULL, 'Breakfast', NULL, 6
    );

    SELECT id INTO v_tag_id FROM tags WHERE slug = 'app_required';
    IF v_tag_id IS NOT NULL THEN
        INSERT INTO deal_tags (deal_id, tag_id) VALUES (v_deal_id, v_tag_id) ON CONFLICT DO NOTHING;
    END IF;

    SELECT id INTO v_tag_id FROM tags WHERE slug = 'breakfast';
    IF v_tag_id IS NOT NULL THEN
        INSERT INTO deal_tags (deal_id, tag_id) VALUES (v_deal_id, v_tag_id) ON CONFLICT DO NOTHING;
    END IF;

    SELECT id INTO v_tag_id FROM tags WHERE slug = 'fries';
    IF v_tag_id IS NOT NULL THEN
        INSERT INTO deal_tags (deal_id, tag_id) VALUES (v_deal_id, v_tag_id) ON CONFLICT DO NOTHING;
    END IF;

    INSERT INTO deals (
        brand_id, canonical_key, title, summary, offer_text, terms,
        source_name, source_url, deal_type, store_scope, status, review_state,
        confidence, parser_confidence_score, location_participation_confidence,
        price_text, headline_value_text, headline_price_amount, effective_price_amount,
        discount_amount, discount_percent, requires_app, requires_loyalty,
        requires_new_user, requires_promo_code, requires_delivery, requires_pickup,
        requires_dine_in, excludes_delivery, one_time_use, equal_or_lesser_value,
        limited_time, meal_deal, min_purchase_amount, minimum_quantity,
        start_at, end_at, last_seen_at, freshness_checked_at, raw_attributes
    ) VALUES (
        v_brand_id, 'mcdonald_s:buy_one_add_one_1_lunch_to_late_night', 'Buy one, Add one $1: Lunch to late night', 'Are you team lunch, dinner or late night? There are options for you, too*—choosing from: McChicken® Double Cheeseburger 6 piece Chicken McNuggets® Small Fries', 'Buy one, Add one $1: Lunch to late night Are you team lunch, dinner or late night? There are options for you, too*—choosing from: McChicken® Double Cheeseburger 6 piece Chicken McNuggets® Small Fries *Prices and participation may vary. Valid for item of equal or lesser value. Excludes delivery. Order in the App', '*Prices and participation may vary. Valid for item of equal or lesser value. Excludes delivery.', 'deals', 'https://www.mcdonalds.com/us/en-us/deals.html', 'add_on_price', 'participating_locations', 'active', 'auto_approved', 'confirmed', 0.95, 0.65, '$1', '$1', 1.0, NULL, NULL, NULL, TRUE, FALSE, FALSE, FALSE, FALSE, FALSE, FALSE, TRUE, FALSE, TRUE, FALSE, FALSE, NULL, 2, NULL, NULL, NOW(), NOW(), '{"bold_items": ["McChicken", "Double Cheeseburger", "6 piece Chicken McNuggets", "Small Fries"], "list_items": ["McChicken", "Double Cheeseburger", "6 piece Chicken McNuggets", "Small Fries"], "selector": "div.teaser[class*=''publication'']"}'::jsonb
    )
    ON CONFLICT (canonical_key) DO UPDATE SET
        title = EXCLUDED.title,
        summary = EXCLUDED.summary,
        offer_text = EXCLUDED.offer_text,
        terms = EXCLUDED.terms,
        source_name = EXCLUDED.source_name,
        source_url = EXCLUDED.source_url,
        deal_type = EXCLUDED.deal_type,
        store_scope = EXCLUDED.store_scope,
        status = 'active',
        review_state = EXCLUDED.review_state,
        confidence = EXCLUDED.confidence,
        parser_confidence_score = EXCLUDED.parser_confidence_score,
        location_participation_confidence = EXCLUDED.location_participation_confidence,
        price_text = EXCLUDED.price_text,
        headline_value_text = EXCLUDED.headline_value_text,
        headline_price_amount = EXCLUDED.headline_price_amount,
        effective_price_amount = EXCLUDED.effective_price_amount,
        discount_amount = EXCLUDED.discount_amount,
        discount_percent = EXCLUDED.discount_percent,
        requires_app = EXCLUDED.requires_app,
        requires_loyalty = EXCLUDED.requires_loyalty,
        requires_new_user = EXCLUDED.requires_new_user,
        requires_promo_code = EXCLUDED.requires_promo_code,
        requires_delivery = EXCLUDED.requires_delivery,
        requires_pickup = EXCLUDED.requires_pickup,
        requires_dine_in = EXCLUDED.requires_dine_in,
        excludes_delivery = EXCLUDED.excludes_delivery,
        one_time_use = EXCLUDED.one_time_use,
        equal_or_lesser_value = EXCLUDED.equal_or_lesser_value,
        limited_time = EXCLUDED.limited_time,
        meal_deal = EXCLUDED.meal_deal,
        min_purchase_amount = EXCLUDED.min_purchase_amount,
        minimum_quantity = EXCLUDED.minimum_quantity,
        start_at = EXCLUDED.start_at,
        end_at = EXCLUDED.end_at,
        last_seen_at = NOW(),
        freshness_checked_at = NOW(),
        raw_attributes = EXCLUDED.raw_attributes,
        updated_at = NOW()
    RETURNING id INTO v_deal_id;

    DELETE FROM deal_menu_items WHERE deal_id = v_deal_id;
    DELETE FROM deal_conditions WHERE deal_id = v_deal_id;
    DELETE FROM deal_tags WHERE deal_id = v_deal_id;

    INSERT INTO menu_items (brand_id, canonical_key, name, category, description)
    VALUES (v_brand_id, 'mcchicken', 'McChicken', NULL, NULL)
    ON CONFLICT (brand_id, canonical_key) DO UPDATE
        SET name = EXCLUDED.name, updated_at = NOW()
    RETURNING id INTO v_menu_item_id;

    INSERT INTO deal_menu_items (
        deal_id, menu_item_id, item_name_text, item_role, quantity, size_text,
        selection_group, discount_kind, benefit_price_amount, benefit_text,
        match_confidence, notes
    ) VALUES (
        v_deal_id, v_menu_item_id, 'McChicken', 'eligible_item', 1, NULL, 'lunch_to_late_night', NULL, NULL, NULL, 'medium', NULL
    );

    INSERT INTO menu_items (brand_id, canonical_key, name, category, description)
    VALUES (v_brand_id, 'mcchicken', 'McChicken', NULL, NULL)
    ON CONFLICT (brand_id, canonical_key) DO UPDATE
        SET name = EXCLUDED.name, updated_at = NOW()
    RETURNING id INTO v_menu_item_id;

    INSERT INTO deal_menu_items (
        deal_id, menu_item_id, item_name_text, item_role, quantity, size_text,
        selection_group, discount_kind, benefit_price_amount, benefit_text,
        match_confidence, notes
    ) VALUES (
        v_deal_id, v_menu_item_id, 'McChicken', 'discounted_item', 1, NULL, 'lunch_to_late_night', 'fixed_price', 1.0, NULL, 'medium', 'Second eligible item priced at $1'
    );

    INSERT INTO menu_items (brand_id, canonical_key, name, category, description)
    VALUES (v_brand_id, 'double_cheeseburger', 'Double Cheeseburger', NULL, NULL)
    ON CONFLICT (brand_id, canonical_key) DO UPDATE
        SET name = EXCLUDED.name, updated_at = NOW()
    RETURNING id INTO v_menu_item_id;

    INSERT INTO deal_menu_items (
        deal_id, menu_item_id, item_name_text, item_role, quantity, size_text,
        selection_group, discount_kind, benefit_price_amount, benefit_text,
        match_confidence, notes
    ) VALUES (
        v_deal_id, v_menu_item_id, 'Double Cheeseburger', 'eligible_item', 1, NULL, 'lunch_to_late_night', NULL, NULL, NULL, 'medium', NULL
    );

    INSERT INTO menu_items (brand_id, canonical_key, name, category, description)
    VALUES (v_brand_id, 'double_cheeseburger', 'Double Cheeseburger', NULL, NULL)
    ON CONFLICT (brand_id, canonical_key) DO UPDATE
        SET name = EXCLUDED.name, updated_at = NOW()
    RETURNING id INTO v_menu_item_id;

    INSERT INTO deal_menu_items (
        deal_id, menu_item_id, item_name_text, item_role, quantity, size_text,
        selection_group, discount_kind, benefit_price_amount, benefit_text,
        match_confidence, notes
    ) VALUES (
        v_deal_id, v_menu_item_id, 'Double Cheeseburger', 'discounted_item', 1, NULL, 'lunch_to_late_night', 'fixed_price', 1.0, NULL, 'medium', 'Second eligible item priced at $1'
    );

    INSERT INTO menu_items (brand_id, canonical_key, name, category, description)
    VALUES (v_brand_id, '6_piece_chicken_mcnuggets', '6 piece Chicken McNuggets', NULL, NULL)
    ON CONFLICT (brand_id, canonical_key) DO UPDATE
        SET name = EXCLUDED.name, updated_at = NOW()
    RETURNING id INTO v_menu_item_id;

    INSERT INTO deal_menu_items (
        deal_id, menu_item_id, item_name_text, item_role, quantity, size_text,
        selection_group, discount_kind, benefit_price_amount, benefit_text,
        match_confidence, notes
    ) VALUES (
        v_deal_id, v_menu_item_id, '6 piece Chicken McNuggets', 'eligible_item', 1, NULL, 'lunch_to_late_night', NULL, NULL, NULL, 'medium', NULL
    );

    INSERT INTO menu_items (brand_id, canonical_key, name, category, description)
    VALUES (v_brand_id, '6_piece_chicken_mcnuggets', '6 piece Chicken McNuggets', NULL, NULL)
    ON CONFLICT (brand_id, canonical_key) DO UPDATE
        SET name = EXCLUDED.name, updated_at = NOW()
    RETURNING id INTO v_menu_item_id;

    INSERT INTO deal_menu_items (
        deal_id, menu_item_id, item_name_text, item_role, quantity, size_text,
        selection_group, discount_kind, benefit_price_amount, benefit_text,
        match_confidence, notes
    ) VALUES (
        v_deal_id, v_menu_item_id, '6 piece Chicken McNuggets', 'discounted_item', 1, NULL, 'lunch_to_late_night', 'fixed_price', 1.0, NULL, 'medium', 'Second eligible item priced at $1'
    );

    INSERT INTO menu_items (brand_id, canonical_key, name, category, description)
    VALUES (v_brand_id, 'small_fries', 'Small Fries', NULL, NULL)
    ON CONFLICT (brand_id, canonical_key) DO UPDATE
        SET name = EXCLUDED.name, updated_at = NOW()
    RETURNING id INTO v_menu_item_id;

    INSERT INTO deal_menu_items (
        deal_id, menu_item_id, item_name_text, item_role, quantity, size_text,
        selection_group, discount_kind, benefit_price_amount, benefit_text,
        match_confidence, notes
    ) VALUES (
        v_deal_id, v_menu_item_id, 'Small Fries', 'eligible_item', 1, NULL, 'lunch_to_late_night', NULL, NULL, NULL, 'medium', NULL
    );

    INSERT INTO menu_items (brand_id, canonical_key, name, category, description)
    VALUES (v_brand_id, 'small_fries', 'Small Fries', NULL, NULL)
    ON CONFLICT (brand_id, canonical_key) DO UPDATE
        SET name = EXCLUDED.name, updated_at = NOW()
    RETURNING id INTO v_menu_item_id;

    INSERT INTO deal_menu_items (
        deal_id, menu_item_id, item_name_text, item_role, quantity, size_text,
        selection_group, discount_kind, benefit_price_amount, benefit_text,
        match_confidence, notes
    ) VALUES (
        v_deal_id, v_menu_item_id, 'Small Fries', 'discounted_item', 1, NULL, 'lunch_to_late_night', 'fixed_price', 1.0, NULL, 'medium', 'Second eligible item priced at $1'
    );

    INSERT INTO deal_conditions (
        deal_id, condition_group, condition_type, operator_text,
        value_text, value_numeric, unit, display_text, raw_text, sort_order
    ) VALUES (
        v_deal_id, 'redemption', 'app_only', NULL, NULL, NULL, NULL, 'Redeem in the McDonald''s app', NULL, 1
    );

    INSERT INTO deal_conditions (
        deal_id, condition_group, condition_type, operator_text,
        value_text, value_numeric, unit, display_text, raw_text, sort_order
    ) VALUES (
        v_deal_id, 'pricing', 'equal_or_lesser_value', NULL, NULL, NULL, NULL, 'Second item must be equal or lesser value', '*Prices and participation may vary. Valid for item of equal or lesser value. Excludes delivery.', 2
    );

    INSERT INTO deal_conditions (
        deal_id, condition_group, condition_type, operator_text,
        value_text, value_numeric, unit, display_text, raw_text, sort_order
    ) VALUES (
        v_deal_id, 'fulfillment', 'excludes_delivery', NULL, NULL, NULL, NULL, 'Not valid for delivery', '*Prices and participation may vary. Valid for item of equal or lesser value. Excludes delivery.', 3
    );

    INSERT INTO deal_conditions (
        deal_id, condition_group, condition_type, operator_text,
        value_text, value_numeric, unit, display_text, raw_text, sort_order
    ) VALUES (
        v_deal_id, 'availability', 'participating_locations_only', NULL, NULL, NULL, NULL, 'Only at participating locations', '*Prices and participation may vary. Valid for item of equal or lesser value. Excludes delivery.', 4
    );

    INSERT INTO deal_conditions (
        deal_id, condition_group, condition_type, operator_text,
        value_text, value_numeric, unit, display_text, raw_text, sort_order
    ) VALUES (
        v_deal_id, 'pricing', 'minimum_quantity', '>=', NULL, 2, 'items', 'Buy one eligible item and add a second for $1', 'Are you team lunch, dinner or late night? There are options for you, too*—choosing from: McChicken® Double Cheeseburger 6 piece Chicken McNuggets® Small Fries', 5
    );

    INSERT INTO deal_conditions (
        deal_id, condition_group, condition_type, operator_text,
        value_text, value_numeric, unit, display_text, raw_text, sort_order
    ) VALUES (
        v_deal_id, 'timing', 'daypart', NULL, 'lunch_to_late_night', NULL, NULL, 'Lunch To Late Night', NULL, 6
    );

    SELECT id INTO v_tag_id FROM tags WHERE slug = 'app_required';
    IF v_tag_id IS NOT NULL THEN
        INSERT INTO deal_tags (deal_id, tag_id) VALUES (v_deal_id, v_tag_id) ON CONFLICT DO NOTHING;
    END IF;

    SELECT id INTO v_tag_id FROM tags WHERE slug = 'beef';
    IF v_tag_id IS NOT NULL THEN
        INSERT INTO deal_tags (deal_id, tag_id) VALUES (v_deal_id, v_tag_id) ON CONFLICT DO NOTHING;
    END IF;

    SELECT id INTO v_tag_id FROM tags WHERE slug = 'burger';
    IF v_tag_id IS NOT NULL THEN
        INSERT INTO deal_tags (deal_id, tag_id) VALUES (v_deal_id, v_tag_id) ON CONFLICT DO NOTHING;
    END IF;

    SELECT id INTO v_tag_id FROM tags WHERE slug = 'chicken';
    IF v_tag_id IS NOT NULL THEN
        INSERT INTO deal_tags (deal_id, tag_id) VALUES (v_deal_id, v_tag_id) ON CONFLICT DO NOTHING;
    END IF;

    SELECT id INTO v_tag_id FROM tags WHERE slug = 'fries';
    IF v_tag_id IS NOT NULL THEN
        INSERT INTO deal_tags (deal_id, tag_id) VALUES (v_deal_id, v_tag_id) ON CONFLICT DO NOTHING;
    END IF;

    SELECT id INTO v_tag_id FROM tags WHERE slug = 'late_night';
    IF v_tag_id IS NOT NULL THEN
        INSERT INTO deal_tags (deal_id, tag_id) VALUES (v_deal_id, v_tag_id) ON CONFLICT DO NOTHING;
    END IF;
END $mcd_import$;

UPDATE deals
SET status = 'expired', updated_at = NOW()
WHERE brand_id = (SELECT id FROM brands WHERE slug = 'mcdonald_s')
  AND status = 'active'
  AND canonical_key NOT IN ('mcdonald_s:free_snack_wrap_say_less', 'mcdonald_s:wanna_save_do_it_with_mcvalue', 'mcdonald_s:meal_deals_get_more_than_you_expect', 'mcdonald_s:buy_one_add_one_1_breakfast', 'mcdonald_s:buy_one_add_one_1_lunch_to_late_night');

COMMIT;
