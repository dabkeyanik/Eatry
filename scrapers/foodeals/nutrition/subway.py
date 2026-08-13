"""
Subway — third-party-sourced nutrition, not the chain's own disclosure.

Same pattern as `wendys.py`/`burger_king.py`/`whataburger.py`/`dominos.py`/
`raising_canes.py`/`popeyes.py`/`panera_bread.py`/`panda_express.py`/
`kfc.py`/`sonic.py`/`carls_jr.py`/`hardees.py`: checked 2026-08-13 for a
chain-published US nutrition route (subway.com's own nutrition pages
timed out on every plain-request probe tried — the same bot-mitigation
signature already documented for McDonald's deals and subway.com in
general) and found none, so `iter_facts()` does not fetch anything live.
It yields a fixed list of `NutritionFact`s, hand-transcribed from
`fastfoodnutrition.org/subway/*`, at `confidence = ESTIMATED`.

Every row below passed `4 * protein_g + 4 * carbs_g + 9 * fat_g ≈ calories`
within about 14%.

## Why Subway, not Chipotle

Chipotle was checked first, as the more thematically obvious pick for a
protein-per-dollar app. Its price aggregator lists "Chicken", "Steak",
etc. as rows *within* each format (Burrito/Bowl/Tacos/Salad), each priced
for the whole assembled item ($10–13, a real burrito price) but with
"calories" that turn out to be for the protein portion alone (~150–210
kcal — nowhere close to a real ~900 kcal assembled burrito). Pairing that
price with that calorie figure would be the exact numerator/denominator
mismatch this pipeline exists to prevent, the same assembly problem
`dominos.py` already documents for pizza. Subway has no such gap — a
"Black Forest Ham" 6" sub is one product with one published total.

## Sizing: Six Inch is the size of record

`subway_menu.py` (the menu/price scraper added alongside this module)
prices every sandwich at Six Inch, not Footlong — the source publishes
Six Inch nutrition directly under a plain name (`black-forest-ham`, no
qualifier needed beyond drilling into its own `/6` size-selector page),
so pairing it with the Six Inch price keeps both sides of the ratio
describing the same product. This is the same Half/Full lesson from
`wendys.py`'s salad-price bug this session, applied from the start here
instead of needing a second pass to find it.

## What is and is not included: 40 of 81 stored, priced, food items

- **13 standard sandwiches** at Six Inch: Meatball Marinara, Spicy
  Italian, B.L.T., Black Forest Ham, Italian B.M.T., Roast Beef,
  Rotisserie-Style Chicken, Steak & Cheese, Subway Club, Sweet Onion
  Chicken Teriyaki, Tuna, Turkey Breast, Veggie Delite.
- **11 Chopped Salads**, matched to the source's own same-named salad
  page — a genuinely different product from its sandwich namesake (a
  Black Forest Ham salad is not "a ham sandwich without bread" in the
  source's own figures, so each was looked up on its own, not derived).
- **4 Subway Sliders**, **5 cookies**, **4 Flatizzas** — small, single-
  serving items with no size ambiguity.
- **1 melt** (`Sunrise Subway Melt`) and **2 of 18 stored "Signature
  Wrap" rows** — see below, this is the biggest single source of misses.

**Every other "Signature Wrap" row (16 of 18) has no dedicated page.**
The stored menu carries an "X Signature Wrap" row for nearly every
sandwich flavor, but the source only publishes specifically-named wraps
— `Rotisserie-Style Chicken *Caesar*`, `Turkey, Bacon & Guacamole`, a
`Chipotle Southwest Steak & Cheese` (not the same recipe as the plain
`Steak & Cheese Signature Wrap` stored here) — plus one generic `wrap`
page that reads like the empty tortilla shell alone, not an assembled
wrap. Assigning any of the 16 unmatched flavors to the wrong specifically
-flavored page, or to the empty-shell page, is exactly the kind of guess
this pipeline refuses; left out rather than approximated. The four
breakfast Signature Wraps (`Bacon, Egg & Cheese`, etc.) have the same
gap — only *flatbread* versions of those exist on the source
(`bacon-egg-cheese-on-6-flatbread`), a different bread, so the four
plain breakfast sandwiches stored without "flatbread" in the name are
also left out for the same reason.

**A few near-misses were checked and rejected rather than assumed
close enough:** `Chicken & Bacon Ranch Salad` only has a `Chicken Bacon
Ranch *Melt* Salad` on the source (melted cheese is a real recipe
difference, not a naming variation); `Apple Sauce` only has `Apple
*Slices*` (a different product); `Chips` has five different flavor
pages and the stored row names none of them (same unqualified-selection
gap as every other brand's unqualified nugget/tender/chip rows in this
package). `Ultimate Steak`, `Chicken Caesar Melt`, `Pizza Sub Melt`,
`Subway Melt`, and `Rotisserie-Style Chicken & Bacon Melt` have no
source page under any name at all.
"""

from __future__ import annotations

from typing import Iterator

from .base import ESTIMATED, PER_SERVING, ChainNutritionSource, NutritionFact

SOURCE_BASE = "https://fastfoodnutrition.org"

# item_name (must canonicalize to the stored menu_items.canonical_key —
# see linker.canonical_key), calories, protein_g, fat_g, carbs_g,
# chain_item_id, source path.
_ROWS: list[tuple[str, float, float, float, float, str, str]] = [
    ("Meatball Marinara", 410, 20, 18, 48,
     "meatball-marinara-6", "/subway/meatball-marinara/6"),
    ("Spicy Italian", 430, 19, 24, 39,
     "spicy-italian-6", "/subway/spicy-italian/6"),
    ("B.L.T", 330, 17, 14, 37,
     "blt-6", "/subway/blt/6"),
    ("Black Forest Ham", 270, 18, 4, 41,
     "black-forest-ham-6", "/subway/black-forest-ham/6"),
    ("Italian B.M.T.", 360, 19, 16, 39,
     "italian-bmt-6", "/subway/italian-bmt/6"),
    ("Roast Beef", 300, 22, 5, 41,
     "roast-beef-6", "/subway/roast-beef/6"),
    ("Rotisserie-Style Chicken", 300, 23, 6, 39,
     "rotisserie-style-chicken-6", "/subway/rotisserie-style-chicken/6"),
    ("Steak & Cheese", 320, 25, 10, 37,
     "steak-and-cheese-6", "/subway/steak-and-cheese/6"),
    ("Subway Club", 460, 29, 20, 41,
     "subway-club-6", "/subway/subway-club/6"),
    ("Sweet Onion Chicken Teriyaki", 340, 24, 4, 54,
     "sweet-onion-chicken-teriyaki-6", "/subway/sweet-onion-chicken-teriyaki/6"),
    ("Tuna", 430, 19, 25, 37,
     "tuna-6", "/subway/tuna/6"),
    ("Turkey Breast", 260, 20, 3, 39,
     "turkey-breast-6", "/subway/turkey-breast/6"),
    ("Veggie Delite", 200, 8, 2, 39,
     "veggie-delite-6", "/subway/veggie-delite/6"),
    ("Savory Rotisserie-Style Chicken Caesar Signature Wrap", 730, 55, 34, 53,
     "rotisserie-style-chicken-caesar-wrap", "/subway/rotisserie-style-chicken-caesar-wrap"),
    ("Turkey, Bacon & Guacamole Signature Wrap", 810, 43, 42, 62,
     "turkey-bacon-guacamole-wrap", "/subway/turkey-bacon-guacamole-wrap"),
    ("Sunrise Subway Melt", 470, 32, 17, 48,
     "6-sunrise-subway-melt", "/subway/6-sunrise-subway-melt"),
    ("B.L.T. Salad", 150, 10, 8, 10,
     "blt-salad", "/subway/blt-salad"),
    ("Black Forest Ham Salad", 110, 12, 3, 11,
     "black-forest-ham-salad", "/subway/black-forest-ham-salad"),
    ("Italian B.M.T. Salad", 230, 14, 15, 12,
     "italian-bmt-salad", "/subway/italian-bmt-salad"),
    ("Meatball Marinara Salad", 310, 16, 17, 25,
     "meatball-marinara-salad", "/subway/meatball-marinara-salad"),
    ("Roast Beef Salad", 140, 18, 4, 10,
     "roast-beef-salad", "/subway/roast-beef-salad"),
    ("Spicy Italian Salad", 310, 15, 23, 11,
     "spicy-italian-salad", "/subway/spicy-italian-salad"),
    ("Steak & Cheese Salad", 210, 20, 8, 14,
     "steak-cheese-salad", "/subway/steak-cheese-salad"),
    ("Sweet Onion Chicken Teriyaki Salad", 200, 20, 3, 24,
     "sweet-onion-chicken-teriyaki-salad", "/subway/sweet-onion-chicken-teriyaki-salad"),
    ("Tuna Salad", 310, 15, 24, 10,
     "tuna-salad", "/subway/tuna-salad"),
    ("Turkey Breast Salad", 110, 12, 2, 11,
     "turkey-breast-salad", "/subway/turkey-breast-salad"),
    ("Veggie Delite Salad", 50, 3, 1, 9,
     "veggie-delite-salad", "/subway/veggie-delite-salad"),
    ("Ham and Jack", 150, 8, 4.5, 17,
     "ham-jack-slider", "/subway/ham-jack-slider"),
    ("Italian Spice", 230, 8, 14, 18,
     "italian-spice-slider", "/subway/italian-spice-slider"),
    ("Little Cheesesteak", 180, 7, 7, 19,
     "little-cheesesteak-slider", "/subway/little-cheesesteak-slider"),
    ("Little Turkey", 200, 8, 10, 17,
     "little-turkey-slider", "/subway/little-turkey-slider"),
    ("Chocolate Chip Cookie", 220, 2, 10, 30,
     "chocolate-chip-cookie", "/subway/chocolate-chip-cookie"),
    ("Oatmeal Raisin Cookie", 200, 3, 8, 30,
     "oatmeal-raisin-cookie", "/subway/oatmeal-raisin-cookie"),
    ("Double Chocolate Cookie", 210, 2, 9, 30,
     "double-chocolate-cookie", "/subway/double-chocolate-cookie"),
    ("White Chip Macadamia Nut Cookie", 220, 2, 11, 29,
     "white-macadamia-nut-cookie", "/subway/white-macadamia-nut-cookie"),
    ("Dark Chocolate Cherry Cookie", 200, 2, 8, 33,
     "dark-chocolate-cherry-cookie", "/subway/dark-chocolate-cherry-cookie"),
    ("Cheese Flatizza", 390, 21, 16, 42,
     "cheese-flatizza", "/subway/cheese-flatizza"),
    ("Pepperoni Flatizza", 500, 26, 26, 43,
     "pepperoni-flatizza", "/subway/pepperoni-flatizza"),
    ("Spicy Italian Flatizza", 490, 25, 25, 43,
     "spicy-italian-flatizza", "/subway/spicy-italian-flatizza"),
    ("Veggie Flatizza", 410, 21, 17, 44,
     "veggie-flatizza", "/subway/veggie-flatizza"),
]


class SubwayNutritionSource(ChainNutritionSource):
    chain_slug = "subway"
    chain_name = "Subway"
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
