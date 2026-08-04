-- Phase 1.1 — name the McDonald's items the linker cannot name for itself.
--
-- `nutrition/linker.py` attaches a chain's published nutrition to a stored
-- menu item by exact key, then by exact token-set equality. It refuses to
-- guess beyond that, because guessing at names is what put one USDA lookup
-- on sixteen different items.
--
-- Of the 115 items McDonald's publishes, 79 link on those rules. Most of
-- the remaining 36 are genuinely absent from our menu (refreshers, medium
-- sizes, the Caesar range) and stay absent. The rest are products we do
-- store, under a name that differs by more than word order:
--
--   published                          stored
--   Hamburger                          Hamburger — The Classic McDonald's Burger
--   McFlurry with Oreo Cookies         OREO McFlurry
--   Snack Wrap Mccrispy Ranch          Ranch Snack Wrap
--
-- No rule connects those without also connecting things that are not the
-- same product. So they are written down here instead, one row per
-- decision, each one reviewable in a diff — which is the difference
-- between a judgement someone made and a similarity score.
--
-- `menu_item_aliases` already exists and the linker already reads it; this
-- only fills it in. Reversible: DELETE the rows with this alias_type.
--
-- Two kinds of alias are deliberately NOT here:
--
--   * medium sizes ("Coffee (Medium)"). The stored rows carry one price
--     with no size attached, and the linker already assumes it is the
--     small. Claiming the medium too would put two published items on one
--     stored row, which the linker rejects — correctly.
--   * items we do not stock ("Caesar Dip Cup", "Egg and Cheese Biscuit").
--     Those want a menu scrape, not an alias.

WITH brand AS (
    SELECT id FROM brands WHERE slug = 'mcdonald_s'
),
mapping (published_name, stored_key, note) AS (
    VALUES
        -- Renames: the stored name carries marketing the chain has dropped.
        ('Hamburger', 'hamburger_the_classic_mcdonald_s_burger',
         'stored name keeps a tagline the chain no longer uses'),
        ('Baked Hot Apple Pie', 'baked_apple_pie',
         'chain added "Hot"'),
        ('Small French Fries', 'small_world_famous_fries',
         'chain dropped "World Famous"'),
        ('Espresso Americano Coffee (Small)', 'americano',
         'same drink, fuller published name'),

        -- Word order the token rules cannot reach, because a token differs.
        ('McFlurry with Oreo Cookies', 'oreo_mcflurry', 'stored name is shorter'),
        ('McFlurry with M&M''S Chocolate Candies', 'm_m_s_mcflurry',
         'stored name is shorter'),
        ('Snack Wrap Mccrispy Ranch', 'ranch_snack_wrap',
         'stored name predates the McCrispy branding'),
        ('Snack Wrap Mccrispy Spicy', 'spicy_snack_wrap',
         'stored name predates the McCrispy branding'),
        ('Mccrispy Strips (3 Piece)', 'mccrispy_strips',
         'stored row carries no piece count; 3 is the only size published'),
        ('Mccrispy Signature Creamy Chili Sauce', 'creamy_chili_mccrispy_strip_dip',
         'the same dip, renamed'),

        -- Soft drinks. The published pages are "(Small) No Ice"; the stored
        -- rows carry a single small price.
        ('Coca-Cola (Small) No Ice', 'coca_cola', 'small is the stored size'),
        ('Dr Pepper (Small) No Ice', 'dr_pepper', 'small is the stored size'),
        ('Sprite (Small) No Ice', 'sprite', 'small is the stored size'),
        ('Sweet Tea (Small) No Ice', 'sweet_tea', 'small is the stored size'),
        ('Hi-C Orange (Small) No Ice', 'hi_c_orange_lavaburst',
         'stored name keeps the "Lavaburst" suffix'),
        ('McDonald''s Lemonade (16 Oz.)', 'lemonade', 'same drink'),
        ('Honest Kids Appley Ever After (Box 6 fl oz drink box)',
         'honest_kids_appley_ever_after_organic_juice_drink',
         'same juice box, longer stored name'),

        -- McCafé drinks whose stored name adds a word the chain drops.
        ('Coffee (Small)', 'mccafe_premium_roast_coffee',
         'the drip coffee; stored name keeps "Premium Roast"'),
        ('Vanilla Cappuccino (Small)', 'mccafe_french_vanilla_cappuccino',
         'product URL is french-vanilla-cappuccino-small'),
        ('Mocha (small)', 'mccafe_mocha_latte',
         'product URL is mocha-latte-small'),
        ('Mocha Iced (small)', 'mccafe_iced_mocha_latte',
         'product URL is mccafe-iced-mocha-small')
)
INSERT INTO menu_item_aliases (
    brand_id, menu_item_id, alias_text, normalized_alias, alias_type,
    confidence, notes
)
SELECT
    brand.id,
    mi.id,
    mapping.published_name,
    lower(regexp_replace(mapping.published_name, '[^a-zA-Z0-9]+', ' ', 'g')),
    'manual',
    'confirmed',
    'phase 1.1 published-nutrition link: ' || mapping.note
FROM mapping
JOIN brand ON TRUE
JOIN menu_items mi
  ON mi.brand_id = brand.id
 AND mi.canonical_key = mapping.stored_key
ON CONFLICT (brand_id, normalized_alias, menu_item_id) DO UPDATE
    SET alias_text = EXCLUDED.alias_text,
        notes = EXCLUDED.notes,
        confidence = EXCLUDED.confidence,
        updated_at = NOW();
