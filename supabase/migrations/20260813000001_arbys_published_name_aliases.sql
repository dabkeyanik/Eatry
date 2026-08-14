-- Link Arby's own nutrition PDF (nutrition/arbys.py) to the handful of
-- stored items whose published name doesn't exact-key match the name our
-- price scraper gave them.
--
-- The sheet publishes 111 rows; only 13 exact-key linked on the first
-- pass (foodeals.cli nutrition --chain arbys --verbose). Most of the
-- other 98 are genuinely not on our stored menu at all (breakfast,
-- condiments, off-menu regional items, drink sizes) and stay unlinked,
-- correctly. These nine are real, unambiguous renames, checked against
-- the live sheet before writing:
--
--   Chicken Tenders (3) / (5)    -> stored "Chicken Tenders 3PC" / "5PC":
--                                    same piece counts, different notation
--   Crispy Chicken                -> stored "Classic Crispy Chicken
--                                    Sandwich": the sheet's plain name for
--                                    the same product our price scraper
--                                    labelled "Classic"
--   Buffalo Chicken                -> stored "Buffalo Crispy Chicken
--                                    Sandwich": same pattern
--   Chicken Bacon Swiss            -> stored "Chicken Bacon Swiss
--                                    Sandwich": stored name adds "Sandwich"
--   Classic French Dip & Swiss/Au
--   Jus                            -> stored "Classic French Dip &
--                                    Swiss": sheet appends the au jus cup
--                                    it's served with, same sandwich
--   Chocolate/Jamocha/Vanilla
--   Shake - Small                  -> stored "Chocolate/Jamocha/Vanilla
--                                    Shake": stored rows carry no size;
--                                    Small is the a la carte default, the
--                                    same judgment call this pipeline
--                                    already makes for other brands'
--                                    unqualified size-selector items
--                                    (documented in nutrition/arbys.py)
--
-- Reversible: DELETE the rows carrying this note.

WITH brand AS (
    SELECT id FROM brands WHERE slug = 'arby_s'
),
mapping (published_name, stored_key, note) AS (
    VALUES
        ('Chicken Tenders (3)', 'chicken_tenders_3pc', 'piece count notation'),
        ('Chicken Tenders (5)', 'chicken_tenders_5pc', 'piece count notation'),
        ('Crispy Chicken', 'classic_crispy_chicken_sandwich', 'sheet drops "Classic"/"Sandwich"'),
        ('Buffalo Chicken', 'buffalo_crispy_chicken_sandwich', 'sheet drops "Crispy"/"Sandwich"'),
        ('Chicken Bacon Swiss', 'chicken_bacon_swiss_sandwich', 'sheet drops "Sandwich"'),
        ('Classic French Dip & Swiss/Au Jus', 'classic_french_dip_swiss', 'sheet appends the au jus cup'),
        ('Chocolate Shake Small', 'chocolate_shake', 'stored row carries no size; Small is the a la carte default'),
        ('Jamocha Shake Small', 'jamocha_shake', 'stored row carries no size; Small is the a la carte default'),
        ('Vanilla Shake Small', 'vanilla_shake', 'stored row carries no size; Small is the a la carte default')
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
    'arbys.py published-nutrition link: ' || mapping.note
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
