"""
Whataburger — third-party-sourced nutrition, not the chain's own disclosure.

Same pattern as `wendys.py`/`burger_king.py`: no chain-published US nutrition
route was found reachable on the open web, so `iter_facts()` does not fetch
anything live. It yields a fixed list of `NutritionFact`s, hand-transcribed
from `fastfoodnutrition.org`, at `confidence = ESTIMATED` rather than
`CONFIRMED`.

## What is and is not included

Every row below passed `4 * protein_g + 4 * carbs_g + 9 * fat_g ≈ calories`
within about 6.5%, with one exception: "Jalapeño & Cheese Whataburger" is
left out entirely. Its sourced figures compute to roughly 955 kcal against
a stated 680 — a 40% gap, far outside tolerance — and the mismatch was
checked twice (re-fetched, and cross-checked against the %DV figures
printed on the same page, which agree with the fat/carb numbers rather than
the calorie total). That means the error is on the source page itself, not
a one-off fetch problem, and there is no way to tell from here whether the
calories, the fat, or the carbs is the wrong number — so the whole row is
dropped rather than guessed at.

"Breakfast Platter" and "Biscuit Sandwich" have no single unqualified
listing on the source (only "with Bacon"/"with Sausage" variants); the
first meat variant found (bacon and sausage respectively) was used, the
same kind of judgment call already recorded for Wendy's/Burger King's
salad and cheese variants.
"""

from __future__ import annotations

from typing import Iterator

from .base import ESTIMATED, PER_SERVING, ChainNutritionSource, NutritionFact

SOURCE_BASE = "https://fastfoodnutrition.org"

# item_name (must canonicalize to the stored menu_items.canonical_key —
# see linker.canonical_key), calories, protein_g, fat_g, carbs_g,
# chain_item_id, source path.
_ROWS: list[tuple[str, float, float, float, float, str, str]] = [
    ("A.1. Thick & Hearty Burger", 1050, 55, 64, 65,
     "a1-thick-hearty-burger", "/whataburger/a1-thick-hearty-burger"),
    ("Apple & Cranberry Chicken Salad", 385, 33, 12, 38,
     "apple-cranberry-chicken-salad-grilled", "/whataburger/apple-cranberry-chicken-salad/w-grilled-chicken"),
    ("Bacon & Cheese Whataburger", 750, 39, 37, 62,
     "bacon-cheese-whataburger", "/whataburger/bacon-cheese-whataburger"),
    ("Biscuit Sandwich", 690, 26, 49, 34,
     "biscuit-sandwich-sausage", "/whataburger/biscuit-sandwich-with-sausage"),
    ("Biscuit Sandwich (Egg & Cheese)", 425, 14, 26, 32,
     "egg-and-cheese-biscuit", "/whataburger/egg-and-cheese-biscuit"),
    ("Breakfast Platter", 640, 29, 41, 34,
     "breakfast-platter-bacon", "/whataburger/breakfast-platter-with-bacon"),
    ("Chicken Fajita Taco", 345, 29, 12, 31,
     "chicken-fajita-taco", "/whataburger/chicken-fajita-taco"),
    ("Chop House Cheddar Burger", 1160, 60, 75, 59,
     "chop-house-cheddar-burger", "/whataburger/chop-house-cheddar-burger"),
    ("Double Meat Whataburger", 835, 47, 44, 62,
     "double-meat-whataburger", "/whataburger/double-meat-whataburger"),
    ("Double Meat Whataburger Jr.", 420, 23, 20, 36,
     "double-meat-whataburger-jr", "/whataburger/double-meat-whataburger-jr"),
    ("Egg Sandwich", 310, 15, 12, 34,
     "egg-sandwich", "/whataburger/egg-sandwich"),
    ("Garden Salad with Chicken", 290, 33, 12, 12,
     "chicken-garden-salad-grilled", "/whataburger/chicken-garden-salad/w-grilled-chicken"),
    ("Grilled Chicken Melt", 395, 33, 12, 39,
     "grilled-chicken-melt", "/whataburger/grilled-chicken-melt"),
    ("Grilled Chicken Sandwich", 405, 32, 11, 46,
     "grilled-chicken-sandwich", "/whataburger/grilled-chicken-sandwich"),
    ("Honey BBQ Chicken Strip Sandwich", 910, 38, 42, 87,
     "honey-bbq-chicken-strip-sandwich", "/whataburger/honey-bbq-chicken-strip-sandwich"),
    ("Honey Butter Chicken Biscuit", 755, 16, 46, 71,
     "honey-butter-chicken-biscuit", "/whataburger/honey-butter-chicken-biscuit"),
    ("Justaburger", 290, 13, 15, 25,
     "justaburger", "/whataburger/justaburger"),
    ("Monterey Melt", 1115, 54, 71, 62,
     "monterey-melt", "/whataburger/monterey-melt"),
    ("Taquito", 330, 14, 18, 27,
     "taquito-no-cheese", "/whataburger/taquito-no-cheese"),
    ("Triple Meat Whataburger", 1075, 65, 63, 62,
     "triple-meat-whataburger", "/whataburger/triple-meat-whataburger"),
    ("Whataburger", 590, 29, 25, 62,
     "whataburger", "/whataburger/whataburger"),
    ("Whataburger Jr.", 310, 14, 11, 36,
     "whataburger-jr", "/whataburger/whataburger-jr"),
    ("Whataburger Patty Melt", 950, 49, 61, 45,
     "whataburger-patty-melt", "/whataburger/whataburger-patty-melt"),
    ("Whatacatch Sandwich", 495, 19, 20, 59,
     "whatacatch-sandwich", "/whataburger/whatacatch-sandwich"),
    ("Whatachick'n Bites", 450, 30, 22, 33,
     "whatachickn-bites-6pc", "/whataburger/whatachickn-bites/6-piece"),
    ("Whatachick'n Sandwich", 570, 27, 27, 64,
     "whatachickn-sandwich", "/whataburger/whatachickn-sandwich"),
    ("Whatachick'n Strips", 550, 25, 32, 40,
     "whatachickn-strips-3pc", "/whataburger/whatachickn-strips-3-piece"),
]


class WhataburgerNutritionSource(ChainNutritionSource):
    chain_slug = "whataburger"
    chain_name = "Whataburger"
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
