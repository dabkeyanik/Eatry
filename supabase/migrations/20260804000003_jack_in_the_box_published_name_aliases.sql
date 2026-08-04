-- Phase 1.1 — link Jack in the Box's sheet to the five items it can reach.
--
-- Jack in the Box publishes one row per *size*; our menu stores one row per
-- *product*, scraped in April from a price list that quotes a single price
-- with no size attached:
--
--   stored                    published
--   french_fries              French Fries (Kid's | Small | Medium | Large)
--   chicken_nuggets           Chicken Nuggets (4 pc. | 8 pc.)
--   crispy_chicken_strips     Crispy Chicken Strips (2 | 3 | 5 pc.)
--
-- Choosing among those means deciding which size the stored price was for,
-- which nobody knows. The linker already refuses them — several published
-- items normalise onto one stored row, and it writes none of them. That is
-- the correct outcome and this migration does not override it.
--
-- What it does add is the handful where the sheet has exactly ONE row that
-- could be the stored product. Each was checked against the whole sheet
-- rather than against the stored name alone, which is how two candidates
-- from a first pass got dropped:
--
--   2_tacos       -> "Tacos, Regular (2 Tacos)" 340 kcal AND "Two Tacos"
--                    350 kcal are both on the sheet. Two rows, one stored
--                    item, no way to choose. Left unlinked.
--   french_fries  -> five sizes. Aliasing it to "Value French Fries"
--                    because that one happens not to carry a size word
--                    would be picking a size by accident of naming.
--
-- Reversible: DELETE the rows carrying this note.

WITH brand AS (
    SELECT id FROM brands WHERE slug = 'jack_in_the_box'
),
mapping (published_name, stored_key, note) AS (
    VALUES
        ('New York Style Cheesecake', 'cheesecake',
         'the only cheesecake on the sheet'),
        ('Mini Churros (5 pc.)', 'mini_churros',
         'the only churros on the sheet; 5 pc. is the only size'),
        ('Simply Orange Juice', 'orange_juice',
         'the only orange juice; the apple juice is a separate row'),
        ('Ultimate Breakfast Sandwich', 'ultimate_breakfast',
         'stored name drops "Sandwich"; no other Ultimate Breakfast row'),
        ('Value French Fries', 'value_fries',
         'its own row on the sheet, distinct from the four fry sizes')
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
