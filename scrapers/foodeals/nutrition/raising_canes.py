"""
Raising Cane's — third-party-sourced nutrition, not the chain's own
disclosure.

No chain-published US nutrition route was used. The figures come from
`fastfoodnutrition.org`, at `confidence = ESTIMATED`, through the reviewed
proposal file `data/ffn/raising_canes.json` (see `ffn.py`): written by
`cli ffn-propose --chain raising_canes --names data/ffn/names/raising_canes.txt`,
then reviewed. `iter_facts()` reads that file and fetches nothing live.

They were first transcribed here by hand; the proposer reproduced all nine
rows with identical numbers — seven matched automatically, "3 Finger Combo"
("3 Chicken Finger Combo") and "Sandwich" ("Chicken Sandwich") by review.

A small, simple menu — nine of the ten stored, priced, ranking-eligible
items are here; all nine passed the Atwater check
(4 * protein_g + 4 * carbs_g + 9 * fat_g ≈ calories) within about 3.5%.

## Combos: food only, no drink, sides vary by size

Every combo page on the source explicitly lists its contents and none
include a beverage, so these are food-only figures, consistent with the
standalone items alongside them. The three adult combos are not scaled
copies of each other — the 3 Finger Combo includes Texas toast but not
coleslaw; the Box and Caniac Combos include both; the Kids Combo includes
neither, just fingers, fries and sauce. Each combo's figure is taken as
published, not adjusted to a common side-count assumption.

## What is left out

"Tailgate" ($32.99 in our menu) is a multi-person party pack, not a
single serving — the same shape of exclusion as Wendy's "Family Size
Chili": no single-serving price to divide it by, so it is left out rather
than priced as if one person ordered it.
"""

from __future__ import annotations

from .ffn import FfnFileNutritionSource


class RaisingCanesNutritionSource(FfnFileNutritionSource):
    chain_slug = "raising_cane_s"
    chain_name = "Raising Cane's"
    ffn_chain = "raising_canes"
