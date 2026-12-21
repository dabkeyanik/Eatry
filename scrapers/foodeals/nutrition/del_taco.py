"""
Del Taco — third-party-sourced nutrition, not the chain's own disclosure.

Same pattern as `popeyes.py`/`wingstop.py`: a fixed list of
`NutritionFact`s hand-transcribed from `fastfoodnutrition.org`, at
`confidence = ESTIMATED`. The source's Del Taco pages were last updated in
2020-2021.

Where the source splits an item into variants, the stored name decides:
"The Del Taco" is the crunchy one ("(soft)" is its own row), "Del Combo
Burrito" is beef (the source's other option, turkey, is no longer sold),
the Epic burritos and chicken quesadillas name their protein or cheese.

## Left out, and why

- **Size or protein not in the stored name.** Queso Loaded Nachos (beef,
  chicken or carne asada; regular or large), Chips & Queso and Chips &
  Guac (two sizes each), Crinkle Cut Fries (four sizes), Caramel
  Cheesecake Bites (2 or 4 pieces), Mini Cinnamon Churros and Donut Bites
  (piece count unknown).
- **Possibly renamed.** "Fresh Guacamole" Epic burritos vs. the source's
  "Fresh Avocado"; "Del Classic Chicken Burrito" vs. "Grilled Chicken
  Burrito (Classic)"; "Snack Taco" vs. "Value Taco". Likely the same, not
  shown to be.
- **No page.** Big Fat Tacos, carnitas items, rollers, Del Cheeseburger,
  Epic Combo Beef & Bean, Crunchtada Tostada (no protein figure).
- **Grilled Chicken Street Taco** fails the calorie cross-check (+8%).

Every row below passed `4 * protein_g + 4 * carbs_g + 9 * fat_g ≈
calories` within 6%.
"""

from __future__ import annotations

from typing import Iterator

from .base import ESTIMATED, PER_SERVING, ChainNutritionSource, NutritionFact

SOURCE_BASE = "https://fastfoodnutrition.org"

# item_name (must canonicalize to the stored menu_items.canonical_key —
# see linker.canonical_key), calories, protein_g, fat_g, carbs_g,
# chain_item_id, source path.
_ROWS: list[tuple[str, float, float, float, float, str, str]] = [
    ("3 Layer Queso Nachos", 270, 9, 11, 36,
     "3-layer-queso-nachos", "/del-taco/3-layer-queso-nachos"),
    ("½ lb Bean & Cheese Red Burrito", 470, 21, 10, 69,
     "half-lb-bean-cheese-burrito-red", "/del-taco/12-lb-bean-cheese-burrito/with-red-sauce"),
    ("½ lb Bean & Cheese Green Burrito", 450, 21, 10, 70,
     "half-lb-bean-cheese-burrito-green", "/del-taco/12-lb-bean-cheese-burrito/with-green-sauce"),
    ("8 Layer Veggie Burrito", 530, 18, 18, 72,
     "8-layer-veggie-burrito", "/del-taco/8-layer-veggie-burrito"),
    ("Bacon Double Del Cheeseburger", 740, 33, 51, 35,
     "bacon-double-del-cheeseburger", "/del-taco/bacon-double-del-cheeseburger"),
    ("Double Del Cheeseburger", 690, 30, 47, 35,
     "double-del-cheeseburger", "/del-taco/double-del-cheeseburger"),
    ("Bean & Cheese Cup", 320, 20, 4, 52,
     "bean-cheese-cup", "/del-taco/bean-cheese-cup"),
    ("Del Beef Burrito", 500, 27, 24, 40,
     "beef-burrito", "/del-taco/beef-burrito"),
    ("Del Combo Burrito", 470, 23, 17, 54,
     "combo-burrito-beef", "/del-taco/combo-burrito/beef"),
    ("Beer Battered Fish Taco", 230, 7, 12, 26,
     "beer-battered-fish-taco", "/del-taco/beer-battered-fish-taco"),
    ("Carne Asada Steak Fries", 810, 24, 59, 46,
     "carne-asada-fries", "/del-taco/carne-asada-fries"),
    ("Chili Cheddar Fries", 570, 15, 35, 42,
     "chili-cheddar-fries", "/del-taco/chili-cheddar-fries"),
    ("Deluxe Chili Cheddar Fries", 610, 16, 37, 44,
     "deluxe-chili-cheddar-fries", "/del-taco/deluxe-chili-cheddar-fries"),
    ("Queso Loaded Fries", 650, 20, 42, 47,
     "queso-loaded-fries", "/del-taco/queso-loaded-fries"),
    ("Grilled Chicken Taco", 210, 12, 12, 16,
     "grilled-chicken-taco", "/del-taco/grilled-chicken-taco"),
    ("Carne Asada Steak Street Taco", 180, 11, 7, 20,
     "street-taco-carne-asada", "/del-taco/street-taco/carne-asada"),
    ("The Del Taco", 310, 17, 20, 14,
     "the-del-taco-crunchy", "/del-taco/the-del-taco/crunchy"),
    ("The Del Taco (soft)", 300, 18, 18, 17,
     "the-del-taco-soft", "/del-taco/the-del-taco/soft"),
    ("Mini Cheddar Quesadilla", 130, 5, 6, 14,
     "mini-quesadilla-cheddar", "/del-taco/mini-quesadilla/cheddar"),
    ("Epic Grilled Chicken Cali Bacon Burrito", 1030, 47, 60, 71,
     "epic-cali-bacon-burrito-chicken", "/del-taco/epic-cali-bacon-burrito/chicken"),
    ("Epic Carne Asada Steak Cali Bacon Burrito", 1060, 51, 60, 73,
     "epic-cali-bacon-burrito-carne-asada", "/del-taco/epic-cali-bacon-burrito/carne-asada"),
    ("Epic Grilled Chicken Loaded Queso Burrito", 880, 45, 45, 74,
     "epic-loaded-queso-burrito-chicken", "/del-taco/epic-loaded-queso-burrito/chicken"),
    ("Epic Carne Asada Steak Loaded Queso Burrito", 910, 48, 44, 76,
     "epic-loaded-queso-burrito-carne-asada", "/del-taco/epic-loaded-queso-burrito/carne-asada"),
    ("Chicken Cheddar Quesadilla", 550, 34, 31, 33,
     "chicken-quesadilla-cheddar", "/del-taco/chicken-quesadilla/cheddar"),
    ("Spicy Jack Chicken Quesadilla", 550, 34, 31, 36,
     "chicken-quesadilla-spicy-jack", "/del-taco/chicken-quesadilla/spicy-jack"),
]


class DelTacoNutritionSource(ChainNutritionSource):
    chain_slug = "del_taco"
    chain_name = "Del Taco"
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
