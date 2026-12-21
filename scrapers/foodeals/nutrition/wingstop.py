"""
Wingstop — third-party-sourced nutrition, not the chain's own disclosure.

Same pattern as `popeyes.py`/`raising_canes.py`: `iter_facts()` fetches
nothing live. It yields a fixed list of `NutritionFact`s, hand-transcribed
from `fastfoodnutrition.org`, at `confidence = ESTIMATED`.

## Wings

The source's "Plain Wings" page gives one serving as 2 wings: 140 cal,
15 g protein, 8 g fat, 1 g carbs. "10 Wings (Plain)" below is that times
five. Flavors are tossed on, so they change calories and fat but not
protein — every flavored-wing page on the source (Lemon Pepper 180 cal,
Original Hot 142 cal per 2 wings) still has 15 g. The menu scraper labels
the item "(Plain)" for that reason (see wingstop_menu.py).

## Left out, and why

- **Crispy Tenders.** The source's tender pages date from 2021, before
  Wingstop's current "Crispy Tenders"; nothing shows they are the same
  product, so no figure is better than a borrowed one.
- **Chicken Sandwich.** No page on the source.
- **Veggie Sticks.** Sold as carrots and celery together; the source has
  them only as separate 4-stick servings, and the mix isn't published.
- Drinks: not ranked.

## Sides

Each side has Regular and Large pages; the stored prices ($3.79 Seasoned
Fries, $4.39 Cajun Fried Corn) are the single price fastfoodmenuprices.com
lists, which matches Wingstop's regular size, so the Regular figures are
used.

The source's Wingstop pages were last updated in 2021. Every row passed
`4 * protein_g + 4 * carbs_g + 9 * fat_g ≈ calories` within 3%.
"""

from __future__ import annotations

from typing import Iterator

from .base import ESTIMATED, PER_SERVING, ChainNutritionSource, NutritionFact

SOURCE_BASE = "https://fastfoodnutrition.org"

# item_name (must canonicalize to the stored menu_items.canonical_key —
# see linker.canonical_key), calories, protein_g, fat_g, carbs_g,
# chain_item_id, source path.
_ROWS: list[tuple[str, float, float, float, float, str, str]] = [
    # 5 servings of the source's 2-wing figure — see module docstring.
    ("10 Wings (Plain)", 700, 75, 40, 5,
     "plain-wings-10", "/wingstop/plain-jumbo-wings"),
    ("Seasoned Fries", 390, 7, 17, 53,
     "seasoned-fries-regular", "/wingstop/seasoned-fries/regular"),
    ("Cajun Fried Corn", 300, 5, 17, 34,
     "cajun-fried-corn-regular", "/wingstop/cajun-fried-corn/regular"),
    ("Cheese Fries", 470, 8, 23, 58,
     "cheese-fries-regular", "/wingstop/cheese-fries/regular"),
    ("Louisiana Voodoo Fries", 520, 9, 29, 55,
     "louisiana-voodoo-fries-regular", "/wingstop/louisiana-voodoo-fries/regular"),
    ("Buffalo Ranch Fries", 450, 8, 23, 54,
     "buffalo-ranch-fries-regular", "/wingstop/buffalo-ranch-fries/regular"),
    ("Triple Chocolate Chunk Brownie", 430, 6, 24, 49,
     "brownie", "/wingstop/brownie"),
]


class WingstopNutritionSource(ChainNutritionSource):
    chain_slug = "wingstop"
    chain_name = "Wingstop"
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
