"""
Popeyes — third-party-sourced nutrition, not the chain's own disclosure.

Same pattern as `wendys.py`/`burger_king.py`/`whataburger.py`/`dominos.py`/
`raising_canes.py`: no chain-published US nutrition route was used, so
`iter_facts()` does not fetch anything live. It yields a fixed list of
`NutritionFact`s, hand-transcribed from `fastfoodnutrition.org`, at
`confidence = ESTIMATED`.

## A smaller list than usual, for real reasons

Only 8 of the 24 stored, priced, ranking-eligible items are here. The rest
of Popeyes' menu, as scraped, is dominated by two shapes this source can't
answer cleanly:

- **Family packs.** "4 Sandwiches", "Big Family Feast", "Bigger Family
  Feast", "Handcrafted Tenders" and "Mixed Chicken" are all multi-person
  bulk orders ($19.80-$60.00) — no single-serving price to divide a
  per-person nutrition figure by, the same shape of exclusion as Wendy's
  "Family Size Chili" and Raising Cane's "Tailgate".
- **"Dinner" plates.** "Bonafide Chicken", "Ghost Pepper Wings", "Tenders"
  and "Wings" are each stored as a "Dinner" — chicken plus two sides plus
  a biscuit, as Popeyes sells it — but fastfoodnutrition.org has no
  matching bundled-plate page, only the individual piece/side pages.
  Assembling a plate's total from parts would mean guessing which sides
  and how many pieces are actually included, which is exactly the kind of
  invented number this pipeline refuses to write (the same reasoning that
  excluded Domino's pizza).

Two more items were found but still left out: "Green Beans" is flagged
discontinued on the source's own page; "Nuggets" is stored unqualified
(no piece count in our menu, unlike Wendy's "4 Pc."/"6 Pc." naming) while
the source only has 4/6/8-piece pages, so there is no way to tell which
one the stored price is for.

## Mild Tender

Popeyes doesn't sell a single tender à la carte — the source's smallest
unit is "Chicken Mild Tenders (3pcs)". The stored price ($3.39) is
consistent with a 3-piece order rather than one piece (roughly $1.13 a
tender, in line with other chains' per-piece pricing), so this row uses
the 3-piece figure rather than being left out.

Every row below passed `4 * protein_g + 4 * carbs_g + 9 * fat_g ≈
calories` within about 7%.
"""

from __future__ import annotations

from typing import Iterator

from .base import ESTIMATED, PER_SERVING, ChainNutritionSource, NutritionFact

SOURCE_BASE = "https://fastfoodnutrition.org"

# item_name (must canonicalize to the stored menu_items.canonical_key —
# see linker.canonical_key), calories, protein_g, fat_g, carbs_g,
# chain_item_id, source path.
_ROWS: list[tuple[str, float, float, float, float, str, str]] = [
    ("1/4 lb Popcorn Shrimp", 390, 14, 25, 28,
     "popcorn-shrimp", "/popeyes/popcorn-shrimp"),
    ("Biscuit", 260, 4, 15, 26,
     "biscuit", "/popeyes/biscuit"),
    ("Cajun Fries", 260, 3, 14, 30,
     "cajun-fries-regular", "/popeyes/cajun-fries/regular"),
    ("Cajun Rice", 170, 7, 5, 25,
     "cajun-rice-regular", "/popeyes/cajun-rice/regular"),
    ("Cole Slaw", 220, 1, 15, 19,
     "cole-slaw-regular", "/popeyes/cole-slaw/regular"),
    # Popeyes' 3-piece tenders, named as our menu stores them (added
    # 2026-12-30 for the reviewed "3 tenders for $5" deal). Mild is the
    # default; the source's 3-piece page is the exact product.
    ("3Pc Handcrafted Tenders", 340, 27, 14, 26,
     "chicken-mild-tenders-3pcs#3pc", "/popeyes/chicken-mild-tenders-3pcs"),
    ("Mild Leg", 160, 14, 9, 5,
     "bonafide-mild-chicken-leg", "/popeyes/bonafide-mild-chicken-leg"),
    # Popeyes' smallest tender unit — see module docstring.
    ("Mild Tender", 340, 27, 14, 26,
     "chicken-mild-tenders-3pcs", "/popeyes/chicken-mild-tenders-3pcs"),
    ("Red Beans & Rice", 230, 7, 14, 23,
     "red-beans-rice-regular", "/popeyes/red-beans-rice/regular"),
]


class PopeyesNutritionSource(ChainNutritionSource):
    chain_slug = "popeyes"
    chain_name = "Popeyes"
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
