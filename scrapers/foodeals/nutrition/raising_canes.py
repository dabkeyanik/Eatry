"""
Raising Cane's — third-party-sourced nutrition, not the chain's own
disclosure.

Same pattern as `wendys.py`/`burger_king.py`/`whataburger.py`/`dominos.py`:
no chain-published US nutrition route was used, so `iter_facts()` does not
fetch anything live. It yields a fixed list of `NutritionFact`s, hand-
transcribed from `fastfoodnutrition.org`, at `confidence = ESTIMATED`.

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

from typing import Iterator

from .base import ESTIMATED, PER_SERVING, ChainNutritionSource, NutritionFact

SOURCE_BASE = "https://fastfoodnutrition.org"

# item_name (must canonicalize to the stored menu_items.canonical_key —
# see linker.canonical_key), calories, protein_g, fat_g, carbs_g,
# chain_item_id, source path.
_ROWS: list[tuple[str, float, float, float, float, str, str]] = [
    ("3 Finger Combo", 1020, 47, 56, 81,
     "3-chicken-finger-combo", "/raising-canes/3-chicken-finger-combo"),
    ("Box Combo", 1250, 61, 68, 97,
     "box-combo", "/raising-canes/box-combo"),
    ("Caniac Combo", 1790, 89, 104, 124,
     "caniac-combo", "/raising-canes/caniac-combo"),
    ("Chicken Finger", 130, 13, 6, 5,
     "chicken-fingers-single", "/raising-canes/chicken-fingers"),
    ("Coleslaw", 100, 1, 6, 11,
     "coleslaw", "/raising-canes/coleslaw"),
    ("Crinkle-Cut Fries", 390, 5, 19, 49,
     "crinkle-cut-fries", "/raising-canes/crinkle-cut-fries"),
    ("Kids Combo", 630, 29, 40, 38,
     "kids-combo", "/raising-canes/kids-combo"),
    ("Sandwich", 780, 48, 39, 66,
     "chicken-sandwich", "/raising-canes/chicken-sandwich"),
    ("Texas Toast", 140, 4, 4, 23,
     "texas-toast", "/raising-canes/texas-toast"),
]


class RaisingCanesNutritionSource(ChainNutritionSource):
    chain_slug = "raising_cane_s"
    chain_name = "Raising Cane's"
    confidence = ESTIMATED

    def __init__(self, *, limit: int | None = None) -> None:
        self.limit = limit

    def iter_facts(self) -> Iterator[NutritionFact]:
        rows = _ROWS[: self.limit] if self.limit else _ROWS
        for item_name, calories, protein_g, fat_g, carbs_g, chain_item_id, path in rows:
            yield NutritionFact(
                item_name=item_name,
                calories=calories,
                protein_g=protein_g,
                carbs_g=carbs_g,
                fat_g=fat_g,
                basis=PER_SERVING,
                source_url=SOURCE_BASE + path,
                chain_item_id=chain_item_id,
            )
