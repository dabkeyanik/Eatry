"""
Sonic Drive-In — third-party-sourced nutrition, not the chain's own
disclosure.

Same pattern as `wendys.py`/`burger_king.py`/`whataburger.py`/`dominos.py`/
`raising_canes.py`/`popeyes.py`/`panera_bread.py`/`panda_express.py`/
`kfc.py`: checked 2026-08-12 for a chain-published US nutrition route
(sonicdrivein.com's own nutrition page renders its table client-side, no
data in the plain HTML) and found none, so `iter_facts()` does not fetch
anything live. It yields a fixed list of `NutritionFact`s, hand-
transcribed from `fastfoodnutrition.org/sonic/*`, at `confidence =
ESTIMATED`.

Every row below passed `4 * protein_g + 4 * carbs_g + 9 * fat_g ≈ calories`
within about 15%.

## Why this brand's yield is low: 24 of 49 stored, priced, food items

Sonic's stored menu names are the messiest of any brand covered so far —
worse than Panera. Almost every source page turned out to be a size or
flavor *selector* (a stub-list page with several priced variants behind
it, e.g. `/sonic/onion-rings` links to Small/Medium/Large), and several
stored names bake an explicit "or" choice into the item itself.

- **Size-selector items got the Small variant**, the same judgment call
  the price scrapers already make implicitly by stripping a "Medium"/
  "Large" prefix and keeping the base price: `Handmade Onion Rings`,
  `Jumbo Popcorn Chicken`, `Mozzarella Sticks with Marinara`, `Chili
  Cheese Tots or Fries` (only a Fries line exists on the source under any
  size — "Tots" isn't offered as chili-cheese, so this also resolves the
  tots/fries choice below by there being nothing else to pick), and `Tots
  or Fries` (Small Tots and Small Fries are 220 vs 200 kcal but both
  exactly 2 g protein — since `protein_per_dollar` is what this pipeline
  ranks by default, the tots/fries half of the name genuinely doesn't
  matter here, and Small resolves the size half).
- **Condiment-selector items got the first-listed condiment.** `SONIC
  Cheeseburger` and `SuperSONIC Double Cheeseburger` are each sold
  W/Mustard, W/Ketchup, or W/Mayonnaise on the source; checked all three
  for the plain cheeseburger first — 31/30/(mayo not checked) g protein,
  a 1 g spread — before picking W/Mustard for both, Sonic's own default
  condiment.
- **Flavor-selector items with a materially different number per flavor
  are left out, not guessed.** `Classic Chicken Sandwich (Grilled or
  Crispy)` names the choice outright, and it isn't cosmetic — Grilled is
  30 g protein, Crispy is 21 g, a 30% spread. `Boneless Wings` compounds a
  flavor choice (Asian Sweet Chili/Buffalo/Honey BBQ) with a size choice
  (6/12/24 piece) and has no default on either axis. `Breakfast Burrito`
  and `Breakfast TOASTER` each come Bacon/Ham/Sausage with a real spread
  in both calories and protein. `Ultimate Chicken Sandwich — Traditional
  or Classic` has no current source page at all under either name (only a
  now-discontinued "Deluxe Ultimate Chicken Sandwich" — see below).
- **Three rows are flagged discontinued on the source despite being
  active, priced rows in our own menu scrape** — `Jr. Deluxe Burger`,
  `Jr. Deluxe Cheeseburger`, `Jr. Double Cheeseburger` — the same shape as
  Wendy's Homestyle Chicken/Ultimate Chicken Grill in that module: a
  number that would reconcile arithmetically is not evidence it is still
  what the chain currently sells.
- **`Ched 'R' Bites with Ranch` failed its own Atwater check by ~40%**
  (280 kcal against fat alone implying 243 of it) — the worse-mismatch
  case this pipeline drops entirely rather than keeps with a caveat, same
  as Whataburger's Jalapeño & Cheese burger.
- **No source page exists at all, under any name**, for: `Apple Slices`,
  `CreamSlush Treats`, `Jr. Burger` (only flavor-qualified "Jr." burgers
  exist, e.g. `jr.-garlic-butter-bacon-burger`), `Master Blast`, `Real Ice
  Cream Sundae`, `Sonic Splash`, `Super Crunch Chicken Strips`, `Vanilla
  Cone`, `Vanilla Dish`, `Vanilla Waffle Cone`, `Waffle Cone Sundae`. Two
  more are on the source's own discontinued list: `Molten Cake Sundae`,
  `Old School Floats`, plus the generic (unflavored) `Sonic Blast`.
- **Unqualified piece-counts and bundles, same rule as every other brand
  here:** `Chicken Strips` (no stated count, `item_kind='combo'`), `Super
  Crunch Chicken Strip Dinner (Medium Combo)` and its `(Without Drink)`
  sibling (multi-component baskets, the second one is also
  `is_food=False` already).
"""

from __future__ import annotations

from typing import Iterator

from .base import ESTIMATED, PER_SERVING, ChainNutritionSource, NutritionFact

SOURCE_BASE = "https://fastfoodnutrition.org"

# item_name (must canonicalize to the stored menu_items.canonical_key —
# see linker.canonical_key), calories, protein_g, fat_g, carbs_g,
# chain_item_id, source path.
_ROWS: list[tuple[str, float, float, float, float, str, str]] = [
    ("All-American Dog", 410, 13, 21, 41,
     "all-beef-all-american-style-dog", "/sonic/all-beef-all-american-style-dog-6"),
    ("Bacon Cheeseburger TOASTER", 760, 37, 38, 68,
     "bacon-cheeseburger-toaster", "/sonic/bacon-cheeseburger-toaster"),
    ("Beef Hot Dog", 320, 11, 18, 27,
     "all-beef-regular-hot-dog", "/sonic/all-beef-regular-hot-dog-6"),
    ("Cheesy Bacon Pretzel Dog", 430, 15, 29, 27,
     "cheesy-bacon-pretzel-dog", "/sonic/cheesy-bacon-pretzel-dog-6-in"),
    ("Chicago Dog", 400, 11, 20, 41,
     "all-beef-chicago-dog", "/sonic/all-beef-chicago-dog-6"),
    ("Chicken Club TOASTER", 770, 32, 43, 63,
     "chicken-club-toaster-sandwich", "/sonic/chicken-club-toaster-sandwich"),
    ("Chicken Strip Sandwich", 440, 19, 22, 41,
     "chicken-strip-sandwich", "/sonic/chicken-strip-sandwich"),
    ("Chili Cheese Coney", 470, 18, 29, 34,
     "all-beef-chili-cheese-coney", "/sonic/all-beef-chili-cheese-coney-6"),
    ("Chili Cheese Tots or Fries", 350, 8, 19, 36,
     "chili-cheese-fries-small", "/sonic/chili-cheese-fries/small"),
    ("Cinnasnacks", 540, 6, 32, 55,
     "cinnasnacks-3pc-w-frosting", "/sonic/cinnasnacks/3-piece-w-frosting"),
    ("Corn Dog", 230, 6, 13, 23,
     "corn-dog", "/sonic/corn-dog"),
    ("Footlong Quarter Pound Coney", 790, 31, 49, 55,
     "footlong-quarter-pound-coney", "/sonic/footlong-quarter-pound-coney"),
    ("Grilled Cheese", 430, 14, 19, 51,
     "cheese-sandwich-grilled", "/sonic/cheese-sandwich-grilled"),
    ("Handmade Onion Rings", 440, 6, 21, 55,
     "onion-rings-small", "/sonic/onion-rings/small"),
    ("Jr. Breakfast Burrito", 290, 12, 17, 22,
     "jr-breakfast-burrito", "/sonic/jr-breakfast-burrito"),
    ("Jumbo Popcorn Chicken", 330, 16, 19, 24,
     "jumbo-popcorn-chicken-small", "/sonic/jumbo-popcorn-chicken/small"),
    ("Mozzarella Sticks with Marinara", 370, 15, 19, 40,
     "mozzarella-sticks-small", "/sonic/mozzarella-sticks-5/small"),
    ("New York Dog", 400, 13, 23, 35,
     "all-beef-new-york-dog", "/sonic/all-beef-new-york-dog-6"),
    ("SONIC Cheeseburger", 590, 31, 28, 54,
     "sonic-cheeseburger-w-mustard", "/sonic/sonic-cheeseburger/w-mustard"),
    ("SuperSONIC Bacon Double Cheeseburger", 1030, 58, 65, 54,
     "super-sonic-bacon-double-cheeseburger-wmayo", "/sonic/super-sonic-bacon-double-cheeseburger-wmayo"),
    ("SuperSONIC Breakfast Burrito", 610, 24, 35, 49,
     "supersonic-breakfast-burrito", "/sonic/supersonic-breakfast-burrito"),
    ("SuperSONIC Double Cheeseburger", 860, 52, 48, 55,
     "super-sonic-double-cheeseburger-w-mustard", "/sonic/super-sonic-double-cheeseburger/w-mustard"),
    ("The Original Pretzel Dog", 320, 11, 20, 23,
     "the-original-pretzel-dog", "/sonic/the-original-pretzel-dog"),
    ("Tots or Fries", 220, 2, 12, 27,
     "tots-small", "/sonic/tots/small"),
]


class SonicNutritionSource(ChainNutritionSource):
    chain_slug = "sonic_drive_in"
    chain_name = "Sonic Drive-In"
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
