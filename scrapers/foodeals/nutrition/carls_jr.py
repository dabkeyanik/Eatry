"""
Carl's Jr. — third-party-sourced nutrition, not the chain's own disclosure.

Same pattern as `wendys.py`/`burger_king.py`/`whataburger.py`/`dominos.py`/
`raising_canes.py`/`popeyes.py`/`panera_bread.py`/`panda_express.py`/
`kfc.py`/`sonic.py`: checked 2026-08-12 for a chain-published US nutrition
route (carlsjr.com's own nutrition page is a client-rendered PDF viewer, no
data in the plain HTML) and found none, so `iter_facts()` does not fetch
anything live. It yields a fixed list of `NutritionFact`s, hand-
transcribed from `fastfoodnutrition.org/carls-jr/*`, at `confidence =
ESTIMATED`.

Every row below passed `4 * protein_g + 4 * carbs_g + 9 * fat_g ≈ calories`
within about 4%.

## Why this brand's yield is very low: 9 of 46 stored, priced, food items

Carl's Jr. is the worst match of any brand covered so far, for two
distinct reasons found while checking it, not assumed going in.

**Fifteen stored rows name a Thickburger lineup the current source
doesn't have.** `1/2 lb.`/`1/3 lb.`/`1/4 lb.`/`2/3 lb.` "Original",
"Frisco", "Tex Mex", "Mushroom & Swiss", "Bacon Cheese", "Cheeseburger",
and "Monster" Thickburgers are all stored by weight tier + flavor — but
`fastfoodnutrition.org/carls-jr` names its current Thickburger line
entirely differently: `Original Six Dollar Thickburger`, `Guacamole Bacon
Thickburger`, `Monster Angus Thickburger`, `Steakhouse Angus Thickburger`,
`Low Carb Thickburger`, `Jalapeno Thickburger`. None of the fifteen stored
names appear on the source's *current* menu, and — checked before
assuming this was a settled question — none appear on its `discontinued`
page either, under any spelling. That means this isn't "the chain retired
these"; it's a genuinely different naming scheme, most likely a stale or
differently-sourced menu scrape from before Carl's Jr. restructured this
line. Guessing "1/2 lb. Original Thickburger" means today's "Original Six
Dollar Thickburger" is exactly the kind of unverifiable assumption this
pipeline refuses to make, so all fifteen are left out.

**A handful of other stored rows look like they leaked in from Hardee's,
Carl's Jr.'s sister CKE brand, not Carl's Jr. itself.** `Hash Rounds`,
`Crispy Curls`, `Hardee Breakfast Platter` (the last one names the sister
chain outright), `Grilled Pork Chop, Egg & Cheese Biscuit`, `Frisco
Breakfast Sandwich`, `Cinnamon 'N' Raisin Biscuit`, and `Country-Fried
Steak Biscuit` all have zero presence anywhere on
`fastfoodnutrition.org/carls-jr` — current or discontinued — while (see
`hardees.py`) most of these same names *do* exist on Hardee's page. Not
fixed here (that's a menu-scraper/data-quality question, a different
pipeline), just left unlinked rather than guessed at, and flagged so it
isn't rediscovered from scratch.

**Two more are confirmed discontinued** (`Sunrise Croissant`, `Sunrise
Croissant Sandwiches` — 530 kcal on the source's own discontinued list)
and **two more (`Double`/`Single All-Natural Burger`) are also
discontinued**, with the source's one remaining figure (760 kcal) not
even split by patty count.

**Two piece-count items are left unqualified on the source, same as
KFC's Chicken Tenders / Popeyes' Nuggets:** `Hand-Breaded Chicken Tenders`
(3/5-piece pages, stored row states no count) and `Jalapeno Poppers`
(6/9-piece pages, same gap).

## What's included, and the two judgment calls in it

- **`French Fries` and `Beer Battered Onion Rings`** get the source's
  Small-fries figure and its one Onion Rings page respectively — the
  onion rings page doesn't literally say "beer battered" in its title,
  but Carl's Jr.'s onion rings are beer-battered by recipe and there is
  only one onion rings product on the source, so there's nothing else it
  could be.
- **`Bacon Egg & Cheese` maps to the source's `Bacon, Egg & Cheese
  Biscuit`.** The stored name drops "Biscuit," but the item is
  `item_kind='breakfast'`, priced like a biscuit sandwich ($2.79), and
  nothing else on the source is a plainer bacon/egg/cheese breakfast item
  — recorded as a judgment call rather than an exact-name match, the same
  way the McDonald's alias table already records its own.
- **`Chocolate Chip Cookie` is the source's `Chocolate Chip Cookies (2)`
  halved.** The source states two cookies (240 kcal); the stored row is
  one cookie at $0.89, a single-cookie price. An explicit, stated 2x
  factor divided out is the same "explicit stated-fraction conversions
  are fine, guesses are not" rule Domino's `1/2 Sandwich` and KFC's `2
  Biscuits` already use in this package, just running in the opposite
  direction (dividing a stated multiple instead of multiplying a stated
  fraction).
"""

from __future__ import annotations

from typing import Iterator

from .base import ESTIMATED, PER_SERVING, ChainNutritionSource, NutritionFact

SOURCE_BASE = "https://fastfoodnutrition.org"

# item_name (must canonicalize to the stored menu_items.canonical_key —
# see linker.canonical_key), calories, protein_g, fat_g, carbs_g,
# chain_item_id, source path.
_ROWS: list[tuple[str, float, float, float, float, str, str]] = [
    ("Bacon Egg & Cheese", 590, 20, 37, 44,
     "bacon-egg-cheese-biscuit", "/carls-jr/bacon-egg-cheese-biscuit"),
    ("Beer Battered Onion Rings", 530, 8, 28, 61,
     "onion-rings", "/carls-jr/onion-rings"),
    ("Beer-Battered COD Fish Sandwich", 550, 21, 19, 74,
     "redhook-beer-battered-cod-fish-sandwich", "/carls-jr/redhook-beer-battered-cod-fish-sandwich"),
    ("Big Chicken Fillet Sandwich", 580, 36, 28, 46,
     "big-chicken-fillet-sandwich", "/carls-jr/big-chicken-fillet-sandwich"),
    ("Charbroiled Chicken Club", 580, 36, 27, 45,
     "charbroiled-chicken-club-sandwich", "/carls-jr/charbroiled-chicken-club-sandwich"),
    # Source states "Chocolate Chip Cookies (2)" at 240/2/10/36 — halved,
    # an explicit stated factor, not a guess. See module docstring.
    ("Chocolate Chip Cookie", 120, 1, 5, 18,
     "chocolate-chip-cookies-2-halved", "/carls-jr/chocolate-chip-cookies-2"),
    ("French Fries", 300, 3, 15, 39,
     "natural-cut-fries-small", "/carls-jr/natural-cut-fries/small"),
    ("Loaded Breakfast Burrito", 730, 34, 42, 51,
     "loaded-breakfast-burrito", "/carls-jr/loaded-breakfast-burrito"),
    ("Monster Biscuit", 850, 31, 61, 46,
     "monster-biscuit", "/carls-jr/monster-biscuit"),
]


class CarlsJrNutritionSource(ChainNutritionSource):
    chain_slug = "carl_s_jr"
    chain_name = "Carl's Jr."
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
