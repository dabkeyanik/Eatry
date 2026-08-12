"""
Panera Bread — third-party-sourced nutrition, not the chain's own
disclosure.

Same pattern as `wendys.py`/`burger_king.py`/`whataburger.py`/`dominos.py`/
`raising_canes.py`/`popeyes.py`: no chain-published US nutrition route was
used (Panera's own site and PDF nutrition guide are image-based — a
scanned poster with no text layer, not scrapeable), so `iter_facts()` does
not fetch anything live. It yields a fixed list of `NutritionFact`s, cross-
referenced against every one of the ~213 pages under
`fastfoodnutrition.org/panera-bread`, at `confidence = ESTIMATED`.

## A small list against a very large stored menu, for real reasons

30 of the 151 stored, priced, ranking-eligible items are here. Panera's
stored menu is the widest of any brand in this pipeline, and also the
messiest match against a live source, for three distinct reasons:

- **Most of the real menu is sized, and the stored rows aren't.** Nearly
  every salad, soup, sandwich, and the mac & cheese comes in Half/Full,
  Cup/Bowl/Bread Bowl, or Regular/Large on the source, with no single
  number for "the item." The stored rows carry one name and one price with
  no size in either — "Caesar Salad", "Broccoli Cheddar Soup", "Bacon
  Turkey Bravo" — so there is no way to tell which size the stored price
  paid for. Guessing "Full" because it's a plausible default is exactly
  the kind of invented number this pipeline refuses to write; these stay
  unlinked (BBQ Chicken Salad, Baked Potato Soup, Bistro French Onion
  Soup, Broccoli Cheddar Soup, Caesar Salad, Caramel Latte, Chicken
  Caesar Salad, Classic Grilled Cheese, Fuji Apple Chicken Salad, Green
  Goddess Cobb with Chicken Salad, All-Natural Turkey Chili, Bacon Turkey
  Bravo, Frontega Chicken, Napa Almond Chicken Salad, and more).

- **A real basis trap: bread sold by the loaf, nutrition given by the
  slice.** Ciabatta, French Baguette, and Sourdough Bread all matched the
  source by name, but the source states their numbers per "2 oz" — a
  slice, not the loaf the stored price looks like it's for. Pairing a
  per-slice protein figure with a per-loaf price is the same shape of bug
  that started this whole pipeline (per-100 g nutrition against a
  per-item price), so these three are deliberately left out rather than
  linked on a name match alone.

- **Menu drift.** A chunk of the stored menu has no source counterpart at
  all under any name: the stored "Flatbread" sandwiches (Chicken Ham &
  Swiss, Roasted Turkey Cranberry, Southwestern Chicken, Tomato
  Mozzarella) don't exist on the source, which instead has an entirely
  different flatbread *pizza* line (Margherita, Pepperoni, Four Cheese);
  "Ricotta Sacchettini with Chicken Broth" and "Thai Garden Chicken
  Wonton Broth" have no source match under any name; "Vegetarian Creamy
  Tomato Soup" only exists on the source as "Creamy Tomato Soup" (a
  sized item, so excluded anyway). Most of the "Kid's ..." rows likewise
  have no distinct kids-portion source entry. Consistent with this
  pipeline's stance elsewhere: a stored row with no current source match
  is either discontinued or renamed beyond recognition, and neither is
  something to paper over with a guess.

## Four rows kept despite a source title that doesn't literally match

Where the source's title differs from the stored name only by a
descriptor that is *inherent to the one product Panera sells under that
generic name* — not a sign of a different recipe or a size choice — the
row is kept, same as Popeyes' "Mild Tender" (stored unqualified, sourced
from the smallest actual unit) or Chick-fil-A's default-variant parents:

- **Butter Croissant** → the source's "Regular" Croissant, one of three
  flavors (Regular/Chocolate/Almond) on a *sized* page — but "Butter" is
  how a plain croissant is generally described, so this is the
  unambiguous match, not a guess between differently-priced sizes.
- **Chocolate Brownie** → the source's plain "Brownie" — Panera has one
  brownie and it is chocolate; there is no separate unflavored brownie on
  the source to confuse it with.
- **Cinnamon Roll** → the source's "Vanilla Cinnamon Roll" — Panera has
  one cinnamon roll; "Vanilla" describes its icing, not a second product.
- **Chips** → the source's "Panera potato chips" (its own title
  duplicates the brand name — a source-side formatting quirk, not two
  different chip products; matched against the stored "Chips" row, not
  "Baked Chips", which is a genuinely different item and has no source
  match).

Every row below passed `4 * protein_g + 4 * carbs_g + 9 * fat_g ≈
calories` within about 8%.
"""

from __future__ import annotations

from typing import Iterator

from .base import ESTIMATED, PER_SERVING, ChainNutritionSource, NutritionFact

SOURCE_BASE = "https://fastfoodnutrition.org"

# item_name (must canonicalize to the stored menu_items.canonical_key —
# see linker.canonical_key), calories, protein_g, fat_g, carbs_g,
# chain_item_id, source path.
_ROWS: list[tuple[str, float, float, float, float, str, str]] = [
    ("Apple", 80, 0, 0, 21,
     "apple", "/panera-bread/apple"),
    ("Bear Claw", 500, 9, 23, 66,
     "bear-claw", "/panera-bread/bear-claw"),
    ("Blueberry Bagel", 330, 11, 2, 68,
     "blueberry-bagel", "/panera-bread/blueberry-bagel"),
    ("Butter Croissant", 260, 6, 16, 27,
     "french-croissant-regular", "/panera-bread/french-croissant/regular"),
    ("Candy Cookie", 410, 5, 19, 59,
     "candy-cookie", "/panera-bread/candy-cookie"),
    ("Chicken Tortellini Alfredo", 750, 31, 39, 68,
     "chicken-tortellini-alfredo", "/panera-bread/chicken-tortellini-alfredo"),
    ("Chips", 150, 2, 8, 17,
     "panera-potato-chips", "/panera-bread/panera-potato-chips"),
    ("Chive and Onion Cream Cheese", 130, 6, 10, 2,
     "chive-onion-cream-cheese", "/panera-bread/chive-onion-cream-cheese"),
    ("Chocolate Brownie", 400, 6, 13, 68,
     "brownie", "/panera-bread/brownie"),
    ("Chocolate Chip Bagel", 360, 11, 5, 69,
     "chocolate-chip-bagel", "/panera-bread/chocolate-chip-bagel"),
    ("Chocolate Chip Muffie", 320, 4, 14, 46,
     "chocolate-chip-muffie", "/panera-bread/chocolate-chip-muffie"),
    ("Chocolate Chipper Cookie", 390, 4, 19, 52,
     "chocolate-chipper-cookie", "/panera-bread/chocolate-chipper-cookie"),
    ("Cinnamon Crunch Bagel", 420, 10, 6, 82,
     "cinnamon-crunch-bagel", "/panera-bread/cinnamon-crunch-bagel"),
    ("Cinnamon Roll", 620, 8, 18, 109,
     "cinnamon-roll", "/panera-bread/cinnamon-roll"),
    ("Cranberry Orange Muffin", 480, 6, 19, 71,
     "cranberry-orange-muffin", "/panera-bread/cranberry-orange-muffin"),
    ("Everything Bagel", 290, 10, 1.5, 58,
     "everything-bagel", "/panera-bread/everything-bagel"),
    ("Honey Walnut Cream Cheese", 140, 3, 10, 8,
     "honey-walnut-cream-cheese", "/panera-bread/honey-walnut-cream-cheese"),
    ("Iced Caffe Latté", 160, 10, 6, 16,
     "iced-caffe-latte", "/panera-bread/iced-caffe-latte"),
    ("Iced Caramel Latté", 430, 13, 16, 57,
     "iced-caramel-latte", "/panera-bread/iced-caramel-latte"),
    ("Kids Baked Potato Soup", 260, 6, 14, 29,
     "kids-baked-potato-soup", "/panera-bread/kids-baked-potato-soup"),
    ("Orange Scone", 540, 8, 20, 80,
     "orange-scone", "/panera-bread/orange-scone"),
    ("Pecan Braid", 490, 8, 28, 52,
     "pecan-braid", "/panera-bread/pecan-braid"),
    ("Plain Bagel", 280, 10, 1, 57,
     "plain-bagel", "/panera-bread/plain-bagel"),
    ("Plain Cream Cheese", 180, 2, 17, 4,
     "plain-cream-cheese", "/panera-bread/plain-cream-cheese"),
    ("Pumpkin Muffin", 570, 7, 21, 87,
     "pumpkin-muffin", "/panera-bread/pumpkin-muffin"),
    ("Sesame Bagel", 290, 11, 3, 57,
     "sesame-bagel", "/panera-bread/sesame-bagel"),
    ("Sprouted Grain Bagel Flat", 180, 7, 2, 34,
     "sprouted-grain-bagel-flat", "/panera-bread/sprouted-grain-bagel-flat"),
    ("Sprouted Whole Grain Roll", 170, 6, 1, 32,
     "sprouted-grain-roll", "/panera-bread/sprouted-grain-roll"),
    ("Tulip Cookie", 440, 4, 21, 58,
     "tulip-cookie", "/panera-bread/tulip-cookie"),
    ("Wild Blueberry Scone", 470, 8, 19, 67,
     "wild-blueberry-scone", "/panera-bread/wild-blueberry-scone"),
]


class PaneraBreadNutritionSource(ChainNutritionSource):
    chain_slug = "panera_bread"
    chain_name = "Panera Bread"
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
