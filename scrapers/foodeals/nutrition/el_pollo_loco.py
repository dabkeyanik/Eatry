"""
El Pollo Loco — third-party-sourced nutrition, not the chain's own disclosure.

Same pattern as `popeyes.py`/`wingstop.py`: a fixed list of
`NutritionFact`s hand-transcribed from `fastfoodnutrition.org`, at
`confidence = ESTIMATED`. The source's El Pollo Loco pages were last
updated 2021-06-02.

The tostada salads are the source's "without dressing" figures; dressing is
sold separately (and skipped by the menu scraper as a condiment).

## Left out, and why

- **Sides.** fastfoodmenuprices.com lists every side at one price ($6.39)
  with no size; the source's small and large sides differ 2-3x (Pinto
  Beans 150 vs. 400 cal), so either figure could be badly wrong.
- **Chicken by the piece.** Only sold in meals and family packs, which the
  menu scraper skips; "Chicken A La Carte" doesn't say which piece.
- **Chicken Tortilla Soup.** The source's "Homemade Tortilla Soup" has no
  cup/bowl size to match the price to.
- **No page.** The newer quesadillas, burrito bowls, guacamole burritos,
  salads, Chicken Avocado Taco, Shredded Chicken Crunchy Taco.

Every row below passed `4 * protein_g + 4 * carbs_g + 9 * fat_g ≈
calories` within 4%.
"""

from __future__ import annotations

from typing import Iterator

from .base import ESTIMATED, PER_SERVING, ChainNutritionSource, NutritionFact

SOURCE_BASE = "https://fastfoodnutrition.org"

# item_name (must canonicalize to the stored menu_items.canonical_key —
# see linker.canonical_key), calories, protein_g, fat_g, carbs_g,
# chain_item_id, source path.
_ROWS: list[tuple[str, float, float, float, float, str, str]] = [
    ("Original Pollo Bowl", 530, 36, 7, 80,
     "original-pollo-bowl", "/el-pollo-loco/original-pollo-bowl"),
    ("Double Chicken Bowl", 860, 65, 27, 86,
     "double-chicken-bowl", "/el-pollo-loco/double-chicken-bowl"),
    ("Grande Chicken Avocado Bowl", 780, 45, 26, 89,
     "grande-avocado-chicken-bowl", "/el-pollo-loco/grande-avocado-chicken-bowl"),
    ("BRC Burrito", 410, 14, 11, 61,
     "original-brc-burrito", "/el-pollo-loco/original-brc-burrito"),
    ("Classic Chicken Burrito", 510, 26, 15, 65,
     "classic-chicken-burrito", "/el-pollo-loco/classic-chicken-burrito"),
    ("Chicken Taco al Carbon", 160, 10, 6, 18,
     "chicken-taco-al-carbon", "/el-pollo-loco/chicken-taco-al-carbon"),
    ("Double Chicken Tostada", 1000, 61, 49, 79,
     "double-chicken-tostada-salad", "/el-pollo-loco/double-chicken-tostada-salad"),
    ("Classic Tostada", 830, 39, 41, 75,
     "classic-tostada-salad-with-chicken", "/el-pollo-loco/classic-tostada-salad-with-chicken"),
    ("Chips", 200, 2, 11, 22,
     "tortilla-chips", "/el-pollo-loco/tortilla-chips"),
    ("2 Churros", 320, 3, 22, 30,
     "cinnamon-churros-2", "/el-pollo-loco/cinnamon-churros"),
]


class ElPolloLocoNutritionSource(ChainNutritionSource):
    chain_slug = "el_pollo_loco"
    chain_name = "El Pollo Loco"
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
