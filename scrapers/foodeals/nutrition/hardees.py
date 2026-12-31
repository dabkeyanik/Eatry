"""
Hardee's — third-party-sourced nutrition, not the chain's own disclosure.

Same pattern as `wendys.py`/`burger_king.py`/`whataburger.py`/`dominos.py`/
`raising_canes.py`/`popeyes.py`/`panera_bread.py`/`panda_express.py`/
`kfc.py`/`sonic.py`/`carls_jr.py`: checked 2026-08-12 for a chain-published
US nutrition route (hardees.com's own nutrition page is a client-rendered
PDF viewer, no data in the plain HTML) and found none, so `iter_facts()`
does not fetch anything live. It yields a fixed list of `NutritionFact`s,
hand-transcribed from `fastfoodnutrition.org/hardees/*`, at `confidence =
ESTIMATED`.

Every row below passed `4 * protein_g + 4 * carbs_g + 9 * fat_g ≈ calories`
within about 10% (one row, Hash Rounds, sits at 9.2%, still inside this
pipeline's usual ~15% line).

## This confirms a real, separate data-quality bug: Carl's Jr. and
## Hardee's share one identical stored menu, and it's Hardee's menu

`carls_jr.py` (this package, same session) found 15 Thickburger rows —
`1/2 lb.`/`1/3 lb.` "Original"/"Frisco"/"Tex Mex"/"Mushroom & Swiss"/
"Bacon Cheese" Thickburgers, plus several breakfast items like `Hash
Rounds`, `Crispy Curls`, and a literal `Hardee Breakfast Platter` — that
don't exist anywhere on Carl's Jr.'s current *or* discontinued source
pages. Checked here, on Hardee's own page, before writing anything: every
one of those names has a real, current Hardee's product behind it —
`original-thickburger`, `frisco-thickburger`, `hash-rounds`,
`crispy-curls`, `hardee-breakfast-platter-bacon`, all of it. `Hardee
Breakfast Platter` even names the chain outright. **`menu_items` for
`carl_s_jr` and `hardee_s` hold byte-for-byte identical item names and
prices** — checked directly against the live database, not assumed —
which is the menu-scraper writing one CKE-brand menu into both sister
brands rather than reading each one from its own source. That's a
scraper bug, a different pipeline from this one, and out of scope to fix
here; recorded in both this module and `carls_jr.py` so it doesn't get
rediscovered from zero, and left for whoever next touches the CKE menu
scrapers.

The practical effect for this module: the same 52 stored rows that
yielded only 9 links for Carl's Jr. yield 25 here, because they are
actually Hardee's names.

## Where this brand's own real gaps are

- **The Thickburger weight tiers only partly resolve.** The source's
  Thickburger pages split by patty count — Single/Double — not by the
  three weight labels the stored rows use (`1/4 lb.` "Little", `1/3 lb.`,
  `1/2 lb.`). `1/3 lb.` Original/Frisco/Mushroom & Swiss/Bacon Cheese map
  cleanly to "Single" (a one-patty burger is what "1/3 lb." describes),
  and `2/3 lb. Monster Thickburger` matches the source's own
  `23-lb-monster-thickburger` slug outright — the weight is spelled into
  the URL. But nothing on the source is a `1/2 lb.` burger under any of
  these flavors, and `Tex Mex Thickburger` doesn't exist on Hardee's
  source at all (checked the discontinued page too — never listed, not a
  case of "removed"). All six `1/2 lb.` rows and both `Tex Mex` rows are
  left out rather than assigned to "Single" or "Double" on a guess.
  `1/3 lb.`/`1/2 lb. Cheeseburger` (not a Thickburger — a separate stored
  pair) has the same problem against the source's unrelated
  Small/Big/Double Cheeseburger tier, and `1/4 lb. Little Thickburger`/
  `1/4 lb. Little Thick Cheeseburger` have no "Little"-branded Thickburger
  on the source at all — `Small Hamburger`/`Small Cheeseburger` exist, but
  those are a plain, thin-patty product line, not the thick-patty one the
  stored name claims. All left out.
- **`Grilled Pork Chop, Egg & Cheese Biscuit` doesn't match the source's
  only pork chop biscuit.** The stored name says egg and cheese; the
  source's `Pork Chop 'n Gravy Biscuit` says gravy, no egg or cheese
  mentioned. A different ingredient list is a different product, not a
  naming variation — left unlinked, same as `carls_jr.py`'s
  cheese-vs-no-cheese sausage biscuit gap.
- **`Sausage & Egg` (no "Biscuit" in the name) has no plain match** — the
  only source item is `Sausage & Egg Biscuit`, and `Sausage & Egg
  Biscuits` (plural, a *separate* stored row) already claims that link.
  `Sunrise Croissant Sandwiches` (plural) is left out for the same
  reason its singular sibling below already claims the source's one
  croissant product.
- **`Chicken Fillet`, `Bacon Swiss Chicken & Egg Biscuit`, `Bacon Swiss
  Chicken Biscuit`, `Cinnamon Swirl French Toast Breakfast Sandwich`,
  `Double`/`Single All-Natural Burger`, `Jalapeno Poppers`** have no
  source page under any name, current or discontinued.
- **`Hand-Breaded Chicken Tenders`** is left unqualified on the source
  (3/5-piece pages only), the same unqualified-piece-count gap as KFC's
  Chicken Tenders and Popeyes' Nuggets.

## Judgment calls, recorded rather than buried in a diff

- **`Sunrise Croissant` maps to the source's Ham variant.** The source's
  own base URL for this product is `sunrise-croissant-with-ham`, with
  Bacon and Sausage as named departures from that base — ham is the
  product the other two are variations *of*.
- **`Hardee Breakfast Platter` maps to the source's Bacon variant**, for
  the identical reason — the base URL is
  `hardee-breakfast-platter-bacon`, with Country Steak/Chicken
  Fillet/Country Ham/Pork Chop/Smoked Sausage/Sausage all named as
  departures from it.
"""

from __future__ import annotations

from typing import Iterator

from .base import ESTIMATED, PER_SERVING, ChainNutritionSource, NutritionFact

SOURCE_BASE = "https://fastfoodnutrition.org"

# item_name (must canonicalize to the stored menu_items.canonical_key —
# see linker.canonical_key), calories, protein_g, fat_g, carbs_g,
# chain_item_id, source path.
_ROWS: list[tuple[str, float, float, float, float, str, str]] = [
    ("1/3 lb. Original Thickburger", 820, 39, 51, 56,
     "original-thickburger-single", "/hardees/original-thickburger/single"),
    ("1/3 lb. Frisco Thickburger", 760, 38, 50, 43,
     "frisco-thickburger-single", "/hardees/frisco-thickburger/single"),
    ("1/3 lb. Mushroom & Swiss Thickburger", 620, 31, 33, 52,
     "mushroom-swiss-thickburger-single", "/hardees/mushroom-swiss-thickburger/single"),
    ("1/3 lb. Bacon Cheese Thickburger", 790, 38, 49, 54,
     "bacon-cheese-thickburger-single", "/hardees/bacon-cheese-thickburger/single"),
    ("2/3 lb. Monster Thickburger", 1400, 86, 97, 53,
     "23-lb-monster-thickburger", "/hardees/23-lb-monster-thickburger"),
    ("Bacon Egg & Cheese", 620, 20, 40, 44,
     "bacon-egg-cheese-biscuit", "/hardees/bacon-egg-cheese-biscuit"),
    # Added 2026-12-30 so the reviewed "2 for $5" biscuit deal can rank. Our
    # menu stores this one product under two names: "Bacon Egg & Cheese"
    # (priced) and "Bacon Egg & Cheese Biscuit" (the name the deal uses, no
    # menu price). Same source page, so a suffixed chain_item_id: the
    # duplicate-id check is there to catch a fetch bug, not two stored names.
    ("Bacon Egg & Cheese Biscuit", 620, 20, 40, 44,
     "bacon-egg-cheese-biscuit#biscuit-name", "/hardees/bacon-egg-cheese-biscuit"),
    # Judgment call, 2026-12-30: Hardee's now sells its chicken fillet
    # biscuit as the "Hand-Breaded Chicken Biscuit"; the source's page still
    # uses the older name (and is dated 2020). One plain chicken biscuit,
    # 1 biscuit serving, no variants.
    ("Hand-Breaded Chicken Biscuit", 660, 19, 43, 50,
     "chicken-fillet-biscuit", "/hardees/chicken-fillet-biscuit"),
    ("Beer Battered Onion Rings", 670, 10, 35, 77,
     "beer-battered-onion-rings", "/hardees/beer-battered-onion-rings"),
    ("Beer-Battered COD Fish Sandwich", 530, 20, 28, 50,
     "redhook-beer-battered-cod-fish-sandwich", "/hardees/redhook-beer-battered-cod-fish-sandwich"),
    ("Big Chicken Fillet Sandwich", 590, 21, 29, 61,
     "big-chicken-fillet-sandwich", "/hardees/big-chicken-fillet-sandwich"),
    ("Big Hot Ham ’n’ Cheese", 530, 34, 20, 51,
     "big-hot-ham-n-cheese", "/hardees/big-hot-ham-n-cheese"),
    ("Charbroiled Chicken Club", 650, 43, 29, 53,
     "charbroiled-chicken-club-sandwich", "/hardees/charbroiled-chicken-club-sandwich"),
    ("Chocolate Chip Cookie", 200, 2, 10, 26,
     "chocolate-chip-cookie", "/hardees/chocolate-chip-cookie"),
    ("Cinnamon ’N’ Raisin Biscuit", 320, 3, 14, 46,
     "cinnamon-n-raisin-biscuit", "/hardees/cinnamon-n-raisin-biscuit"),
    ("Country-Fried Steak Biscuit", 650, 14, 44, 49,
     "country-fried-steak-biscuit", "/hardees/country-fried-steak-biscuit"),
    ("Crispy Curls", 310, 4, 15, 39,
     "crispy-curls-small", "/hardees/crispy-curls/small"),
    ("French Fries", 300, 3, 15, 39,
     "natural-cut-french-fries-small", "/hardees/natural-cut-french-fries/small"),
    ("Frisco Breakfast Sandwich", 430, 24, 19, 42,
     "frisco-breakfast-sandwich", "/hardees/frisco-breakfast-sandwich"),
    ("Hardee Breakfast Platter", 1050, 31, 68, 76,
     "hardee-breakfast-platter-bacon", "/hardees/hardee-breakfast-platter-bacon/bacon"),
    ("Hash Rounds", 240, 2, 14, 21,
     "hash-rounds-small", "/hardees/hash-rounds/small"),
    ("Loaded Breakfast Burrito", 580, 30, 30, 46,
     "loaded-breakfast-burrito", "/hardees/loaded-breakfast-burrito"),
    ("Loaded Omelet Biscuit", 630, 19, 41, 46,
     "loaded-omelet-biscuit", "/hardees/loaded-omelet-biscuit"),
    ("Monster Biscuit", 890, 35, 63, 45,
     "monster-biscuit", "/hardees/monster-biscuit"),
    ("Sausage & Egg Biscuits", 700, 19, 50, 44,
     "sausage-egg-biscuit", "/hardees/sausage-egg-biscuit"),
    ("Sausage Biscuit", 630, 13, 45, 42,
     "sausage-biscuit", "/hardees/sausage-biscuit"),
    ("Sunrise Croissant", 390, 18, 23, 29,
     "sunrise-croissant-with-ham", "/hardees/sunrise-croissant-with-ham/ham"),
]


class HardeesNutritionSource(ChainNutritionSource):
    chain_slug = "hardee_s"
    chain_name = "Hardee's"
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
