"""
KFC — third-party-sourced nutrition, not the chain's own disclosure.

Same pattern as `wendys.py`/`burger_king.py`/`whataburger.py`/`dominos.py`/
`raising_canes.py`/`popeyes.py`/`panera_bread.py`/`panda_express.py`:
checked 2026-08-12 for a chain-published US nutrition route (kfc.com's own
nutrition guide is a downloadable PDF served behind a page that never
finishes rendering server-side; no per-product page) and found none, so
`iter_facts()` does not fetch anything live. It yields a fixed list of
`NutritionFact`s, hand-transcribed from `fastfoodnutrition.org/kfc/*`, at
`confidence = ESTIMATED`.

Every row below passed `4 * protein_g + 4 * carbs_g + 9 * fat_g ≈ calories`
within about 15%, this pipeline's usual tolerance (one row, Sweet Kernel
Corn, sits right at that line — see below).

## Why this brand's yield is low: 11 of 33 stored, priced items

KFC's stored menu is mostly named for how it's sold at the register
(buckets, baskets, fill-ups), not for a single product a nutrition source
can describe with one number — closer to Panera's "widest menu, messiest
match" shape than to Panda Express's clean one-scoop-per-entree menu.

- **Bundles and multi-component baskets have no single nutrition figure.**
  `1/2/3 Pc. Basket` (chicken + coleslaw + biscuit), `5 pc. Tenders with 2
  Sides` (which 2 sides is unstated), `$20 Fill Up`, `$30 Fill Up`, and the
  three rows already misclassified `is_food=False` (`8 Pc. Chicken, 2 Large
  Mashed Potatoes...`, etc.) are all left out — same reasoning as Popeyes'
  "Dinner" plates and Domino's assembled pizzas elsewhere in this package.
- **"N Pc. Chicken Only" has no defined recipe.** `8/12/16 Pc. Chicken
  Only` doesn't say breast, thigh, drumstick, or wing — each piece type has
  a different macro profile on the source, so there is no single number
  this could honestly be. Left out rather than averaged.
- **Two items are excluded specifically because the stored price looks
  wrong for the product the name names, not because the source is
  missing.** `Chicken Sandwich` at $1.75 would pair 34 g of protein (either
  the Spicy or Classic 620–650 kcal sandwich — the two are close enough in
  macros that picking between them wouldn't matter) against a price far
  too low for a full sandwich; `Kentucky Fried Wings` at $5.00 would pair
  a *single wing*'s 5 g of protein (all four sauce flavors agree on this)
  against a price that reads like it's for more than one wing. Neither
  stored row says a quantity, and this pipeline's stance elsewhere (the
  BOGO quantity bug, the Wendy's half/full salad bug — both fixed this
  same session) is that a price/nutrition pairing that doesn't add up
  doesn't get written on the hope it's close enough.
- **`Popcorn Nuggets` and `$10 Popcorn Nuggets` are both stored at the same
  $3.99 price** (the "$10" in the second name is very likely a leftover
  bundle label from wherever it was scraped, not today's a la carte
  price), and the source only offers two sizes — Kids (290 kcal/13 g) and
  Large (620 kcal/27 g) — neither of which a $3.99 side confidently
  matches (Kids is priced closer but is a kids-meal portion, not
  obviously what an adult a la carte order gets). Both left out.
- **`Chicken Tenders`** has no unqualified page either — the source only
  has 1/2/3-piece and a "go cup" size, same unqualified-piece-count gap as
  Popeyes' `Nuggets`.

## Two judgment calls, recorded rather than buried in a diff

- **`Mashed Potatoes` maps to the "with gravy" variant, not "without."**
  The source has both as separate pages under an unqualified stored name.
  KFC's mashed potatoes are served with gravy by default; "without gravy"
  is the special request. Documented here as a judgment call, the same way
  the roadmap already records the McDonald's alias table as one.
- **`Sweet Kernel Corn`'s Atwater check is 15.7%, just over this
  pipeline's usual ~15% line.** Kept rather than dropped: at 70 kcal total,
  a 1 g swing in any macro moves the percentage a lot on its own, and nothing
  else about the row looks wrong. Recorded here so it isn't mistaken for an
  oversight.

## One explicit, stated multiplier

`2 Biscuits` doubles the source's single `Biscuit` figure (180 kcal/4 g) —
the stored name states the count outright, the same "explicit stated-
fraction conversions are fine, guesses are not" rule Domino's `1/2
Sandwich` doubling already uses in this package, just multiplying instead
of dividing.
"""

from __future__ import annotations

from typing import Iterator

from .base import ESTIMATED, PER_SERVING, ChainNutritionSource, NutritionFact

SOURCE_BASE = "https://fastfoodnutrition.org"

# item_name (must canonicalize to the stored menu_items.canonical_key —
# see linker.canonical_key), calories, protein_g, fat_g, carbs_g,
# chain_item_id, source path.
_ROWS: list[tuple[str, float, float, float, float, str, str]] = [
    ("2 Biscuits", 360, 8, 16, 44,
     "biscuit-x2", "/kfc/biscuit"),
    ("Baked Beans", 190, 11, 1, 34,
     "bbq-baked-beans-individual", "/kfc/bbq-baked-beans/individual"),
    ("Cole Slaw", 170, 1, 12, 14,
     "cole-slaw-individual", "/kfc/cole-slaw/individual"),
    ("Cookies", 120, 1, 6, 17,
     "chocolate-chip-cookie", "/kfc/sweet-life-chocolate-chip-cookie"),
    ("Green Beans", 25, 1, 0, 5,
     "green-beans-individual", "/kfc/green-beans/individual"),
    ("KFC Famous Bowl", 740, 26, 35, 81,
     "famous-bowl-mashed-potato", "/kfc/kfc-famous-bowls-mashed-potato-with-gravy"),
    ("Mac & Cheese", 140, 5, 6, 17,
     "macaroni-and-cheese-individual", "/kfc/macaroni-and-cheese/individual"),
    ("Mashed Potatoes", 130, 3, 5, 20,
     "mashed-potatoes-with-gravy-individual", "/kfc/mashed-potatoes-with-gravy/individual"),
    ("Pot Pie", 720, 26, 41, 60,
     "chicken-pot-pie", "/kfc/chicken-pot-pie"),
    ("Secret Recipe Fries", 320, 5, 15, 41,
     "secret-recipe-fries", "/kfc/secret-recipe-fries"),
    ("Sweet Kernel Corn", 70, 2, 1, 16,
     "sweet-kernel-corn-individual", "/kfc/sweet-kernel-corn/individual"),
]


class KFCNutritionSource(ChainNutritionSource):
    chain_slug = "kfc"
    chain_name = "KFC"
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
