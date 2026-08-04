-- Phase 2.1 — take three condiments out of the item ranking.
--
-- `get_top_items` ranks anything `is_food AND protein_ranking_eligible`, and
-- those flags come from a classifier that reads the item's name. It has no
-- rule that finds the head noun, so it splits one shelf of identical products
-- down the middle:
--
--   Taco Bell, "Sauces & Extras"
--     Avocado Ranch Sauce      sauce    ineligible   <- name says "Sauce"
--     Chipotle Sauce           sauce    ineligible
--     Spicy Ranch              unknown  ELIGIBLE     <- name does not
--     Reduced-Fat Sour Cream   unknown  ELIGIBLE
--
--   McDonald's, "Sauces & Condiments"
--     Spicy Buffalo Sauce      sauce    ineligible
--     Honey                    unknown  ELIGIBLE
--
-- Spicy Ranch came 4th on calories per dollar in the first run of the new
-- ranking: 198 kcal for $0.80. That is a smaller version of the mayonnaise
-- packet that ranked #1 by protein per dollar for months.
--
-- ## Why this is three rows and not a rule
--
-- The obvious rule — category names a condiment, therefore the item is one —
-- is wrong in this data. Taco Bell files **Chicken Chipotle Melt** under
-- "Sauces & Extras" too, and that is a real
-- entree that should keep ranking. A category-based UPDATE would fix two rows
-- and break one, silently, in the same direction the classifier already
-- fails: plausibly.
--
-- The rule that *does* generalise went into `verification.py` as
-- `check_ranking_eligibility`, and it warns rather than changes anything —
-- including about Chicken Chipotle Melt, which is the correct thing to be
-- unsure about. This migration is the human answer to three of those warnings.
--
-- Each row was checked against what the item is, not against its category:
--
--   Spicy Ranch             Taco Bell's ranch dipping sauce. 1 g protein.
--   Reduced-Fat Sour Cream  an add-on, priced at $0.89 as a side of sour cream.
--   Honey                   McDonald's honey packet, sold as a nugget dip.
--
-- ## Why the column comes first
--
-- `db_writer` upserts `item_kind = EXCLUDED.item_kind` on every menu scrape,
-- so without somewhere to record that a human decided this, the next run of
-- the McDonald's or Taco Bell menu scraper puts all three straight back into
-- the ranking — quietly, and with no sign anything changed. A hand fix that
-- silently expires is worse than no fix, because it also stops anyone looking
-- at the problem again.
--
-- `classification_source` is the same device `nutrition_confidence =
-- 'confirmed'` already is for nutrition: a flag the automated path checks
-- before it overwrites. Default 'classifier', so every existing row and every
-- newly scraped row behaves exactly as before.
--
-- Reversible: set the three flags back and `classification_source` to
-- 'classifier'. Nothing is deleted, and the nutrition rows are untouched —
-- these items still appear on a brand page and in search, they just stop
-- competing with food for the top of a value ranking.

ALTER TABLE menu_items
    ADD COLUMN IF NOT EXISTS classification_source TEXT NOT NULL
        DEFAULT 'classifier';

DO $$
BEGIN
    ALTER TABLE menu_items
        ADD CONSTRAINT menu_items_classification_source_check
        CHECK (classification_source IN ('classifier', 'manual'));
EXCEPTION
    WHEN duplicate_object THEN NULL;
END $$;

WITH target (brand_slug, canonical_key, reason) AS (
    VALUES
        ('taco_bell', 'spicy_ranch',
         'dipping sauce; ranked #4 on calories/$ at 198 kcal for $0.80'),
        ('taco_bell', 'reduced_fat_sour_cream',
         'condiment add-on, not a dish'),
        ('mcdonald_s', 'honey',
         'honey packet sold as a nugget dip; siblings in the same category '
         'are already item_kind=sauce')
)
UPDATE menu_items mi
   SET item_kind = 'sauce',
       is_food = FALSE,
       protein_ranking_eligible = FALSE,
       classification_source = 'manual',
       updated_at = NOW()
  FROM target t
  JOIN brands b ON b.slug = t.brand_slug
 WHERE mi.brand_id = b.id
   AND mi.canonical_key = t.canonical_key;
