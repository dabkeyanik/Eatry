"""
Panda Express — third-party-sourced nutrition, not the chain's own
disclosure.

Same pattern as `wendys.py`/`burger_king.py`/`whataburger.py`/`dominos.py`/
`raising_canes.py`/`popeyes.py`/`panera_bread.py`: checked 2026-08-12 for a
chain-published US nutrition route (pandaexpress.com's own nutrition page is
a client-rendered calculator with no fetchable data behind a plain request)
and found none, so `iter_facts()` does not fetch anything live. It yields a
fixed list of `NutritionFact`s, hand-transcribed from
`fastfoodnutrition.org/panda-express/*`, at `confidence = ESTIMATED`.

Every row below passed `4 * protein_g + 4 * carbs_g + 9 * fat_g ≈ calories`
(the same self-check every other source in this package uses) within about
11%, well inside the ~15% tolerance this pipeline already applies elsewhere.

Panda Express's own portioning makes this an easier brand than most: every
entree and side is served in one standard scoop size with no
half/full-style size split to get wrong (contrast Wendy's salads, Panera's
soups) and no combo-only pricing to strip out.

## What is and is not included

16 of 18 stored, priced, ranking-eligible items are here. Two have no
source counterpart under any name and are left out rather than guessed at:
`Firecracker Shrimp` (fastfoodnutrition.org lists a discontinued
"Firecracker Chicken Breast" but no shrimp version, ever, under this or any
other name found) and `Super Greens` (does not appear anywhere on the
source's Panda Express page, including its own discontinued-items list).
"""

from __future__ import annotations

from typing import Iterator

from .base import ESTIMATED, PER_SERVING, ChainNutritionSource, NutritionFact

SOURCE_BASE = "https://fastfoodnutrition.org"

# item_name (must canonicalize to the stored menu_items.canonical_key —
# see linker.canonical_key), calories, protein_g, fat_g, carbs_g,
# chain_item_id, source path.
_ROWS: list[tuple[str, float, float, float, float, str, str]] = [
    ("Beijing Beef", 470, 13, 26, 46,
     "beijing-beef", "/panda-express/beijing-beef"),
    ("Black Pepper Angus Steak", 180, 19, 7, 10,
     "black-pepper-angus-steak", "/panda-express/black-pepper-angus-steak"),
    ("Black Pepper Chicken", 280, 13, 19, 15,
     "black-pepper-chicken", "/panda-express/black-pepper-chicken"),
    ("Broccoli Beef", 150, 9, 7, 13,
     "broccoli-beef", "/panda-express/broccoli-beef"),
    ("Chicken Egg Roll", 200, 8, 12, 16,
     "chicken-egg-roll", "/panda-express/chicken-egg-roll"),
    ("Chow Mein", 510, 13, 20, 80,
     "chow-mein", "/panda-express/chow-mein"),
    ("Cream Cheese Rangoon", 190, 5, 8, 24,
     "cream-cheese-rangoon", "/panda-express/cream-cheese-rangoon"),
    ("Fried Rice", 520, 11, 16, 85,
     "fried-rice", "/panda-express/fried-rice"),
    ("Grilled Teriyaki Chicken", 300, 36, 13, 8,
     "grilled-teriyaki-chicken", "/panda-express/grilled-teriyaki-chicken"),
    ("Honey Walnut Shrimp", 360, 13, 23, 35,
     "honey-walnut-shrimp", "/panda-express/honey-walnut-shrimp"),
    ("Kung Pao Chicken", 290, 16, 19, 14,
     "kung-pao-chicken", "/panda-express/kung-pao-chicken"),
    ("Mushroom Chicken", 220, 12, 14, 11,
     "mushroom-chicken", "/panda-express/mushroom-chicken"),
    ("SweetFire Chicken Breast", 380, 13, 15, 47,
     "sweetfire-chicken-breast", "/panda-express/sweetfire-chicken-breast"),
    ("The Original Orange Chicken", 370, 19, 17, 38,
     "orange-chicken", "/panda-express/orange-chicken"),
    ("Veggie Spring Roll", 160, 4, 7, 22,
     "veggie-spring-roll", "/panda-express/veggie-spring-roll"),
    ("White Steamed Rice", 380, 7, 0, 86,
     "steamed-white-rice", "/panda-express/steamed-white-rice"),
]


class PandaExpressNutritionSource(ChainNutritionSource):
    chain_slug = "panda_express"
    chain_name = "Panda Express"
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
