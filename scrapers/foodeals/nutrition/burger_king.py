"""
Burger King — third-party-sourced nutrition, not the chain's own disclosure.

Burger King's own public data is a documented trap, not just an absence:
its parent's only dataset that looks like a US menu (`prod_bk_us` on a
public Sanity endpoint) is actually the UK menu under a US-looking name —
"Semi-skimmed Milk", a `salt` field in grams next to sodium in milligrams,
no Impossible Whopper or Croissan'wich anywhere in it (see the roadmap's
§2.5 for how that was caught). Re-attempting bk.com is not "try harder,"
it is walking back into the same trap, so this brand goes straight to the
same pattern `wendys.py` established: a third-party aggregator, written at
`confidence = ESTIMATED` rather than `CONFIRMED`, so the ranking gate can
admit it while the app still tells the two tiers apart.

`iter_facts()` does not fetch anything live. It yields a fixed list of
`NutritionFact`s, hand-transcribed from `fastfoodnutrition.org`, checked
one extra way beyond what `wendys.py` needed: every fetched page was read
for UK tells specifically (a `salt` field instead of sodium in mg, British
item names) given this chain's own history, and none showed any.

## What is and is not included

Every row below passed `4 * protein_g + 4 * carbs_g + 9 * fat_g ≈ calories`
within about 6.5%.

"MorningStar Veggie Burger" does not exist on fastfoodnutrition.org under
that name — the site's only current veggie burger is a differently-named,
unconfirmed-as-the-same-recipe product, so it is left out rather than
substituted.

"Spicy Chicken Nuggets" is left out despite a clean Atwater check: the
source page itself notes it "has been replaced by the Fiery Nuggets" —
the same reasoning `wendys.py` already used to drop two of its own
internally-consistent-but-flagged-stale rows.

"Crispy Chicken Garden Salad" is left out on suspicion rather than a
confirmed problem: its sourced figure is 71 g of fat in a 870-calorie
"garden" salad (74% of calories from fat, well above the chain's own
"Crispy Chicken *Club*" salad, which has bacon/cheese/extra dressing and
is still only 65%), and the URL fastfoodnutrition.org resolved it to is
filed under the *grilled* chicken salad's slug family, not a crispy one —
which reads like the aggregator itself mixed up two pages. Nothing here
proves that; it just is not confident enough to write down as an estimate.

Several Whopper-family items (Whopper, Double Whopper, Triple Whopper,
Whopper Jr.) only exist on the source as a with-cheese/without-cheese
chooser with no single default page; the without-cheese figure was used
for each, matching Burger King's own base menu (cheese is an add-on, not
part of the standard sandwich).
"""

from __future__ import annotations

from typing import Iterator

from .base import ESTIMATED, PER_SERVING, ChainNutritionSource, NutritionFact

SOURCE_BASE = "https://fastfoodnutrition.org"

# item_name (must canonicalize to the stored menu_items.canonical_key —
# see linker.canonical_key), calories, protein_g, fat_g, carbs_g,
# chain_item_id, source path.
_ROWS: list[tuple[str, float, float, float, float, str, str]] = [
    ("Bacon Cheeseburger", 340, 18, 16, 31,
     "bacon-cheeseburger", "/burger-king/bacon-cheeseburger"),
    ("Bacon Cheeseburger Deluxe", 290, 12, 14, 28,
     "bacon-cheeseburger-deluxe", "/burger-king/bacon-cheeseburger-deluxe"),
    ("Bacon Double Cheeseburger", 440, 27, 24, 32,
     "double-bacon-cheeseburger", "/burger-king/double-bacon-cheeseburger"),
    ("Big Fish Sandwich", 570, 19, 30, 58,
     "big-fish-sandwich", "/burger-king/big-fish-sandwich"),
    ("Cheeseburger", 290, 15, 13, 31,
     "cheeseburger", "/burger-king/cheeseburger"),
    ("Chicken Fries", 220, 13, 12, 16,
     "chicken-fries-8pc", "/burger-king/chicken-fries/8-piece"),
    ("Chicken Nuggets", 482, 20, 27, 39,
     "chicken-nuggets-10pc", "/burger-king/chicken-nuggets-10pc"),
    ("Crispy Chicken Club Salad", 710, 32, 51, 33,
     "chicken-club-salad-crispy", "/burger-king/chicken-club-salad/crispy"),
    ("Crispy Chicken Jr.", 440, 13, 27, 39,
     "crispy-chicken-jr", "/burger-king/crispy-chicken-jr"),
    ("Crispy Chicken Sandwich", 670, 23, 41, 54,
     "crispy-chicken-sandwich", "/burger-king/crispy-chicken-sandwich"),
    ("Double Cheeseburger", 400, 24, 21, 32,
     "double-cheeseburger", "/burger-king/double-cheeseburger"),
    ("Double Whopper", 920, 53, 60, 54,
     "double-whopper-wo-cheese", "/burger-king/double-whopper/wo-cheese"),
    ("Garden Grilled Chicken Salad", 320, 36, 14, 16,
     "garden-grilled-chicken-salad", "/burger-king/garden-grilled-chicken-salad/w-grilled-chicken-no-dressing"),
    ("Hamburger", 250, 13, 10, 29,
     "hamburger", "/burger-king/hamburger"),
    ("Impossible Whopper", 630, 29, 34, 62,
     "impossible-whopper", "/burger-king/impossible-whopper"),
    ("Rodeo Burger", 410, 16, 17, 51,
     "rodeo-burger", "/burger-king/rodeo-burger"),
    ("Rodeo Crispy Chicken", 410, 12, 17, 53,
     "rodeo-crispy-chicken-sandwich", "/burger-king/rodeo-crispy-chicken-sandwich"),
    ("Spicy Crispy Chicken Jr.", 387, 12, 21, 37,
     "spicy-crispy-chicken-jr", "/burger-king/spicy-crispy-chicken-jr"),
    ("Spicy Crispy Chicken Sandwich", 699, 25, 42, 57,
     "spicy-crispy-chicken-sandwich", "/burger-king/spicy-crispy-chicken-sandwich"),
    ("Triple Whopper", 1355, 73, 97, 63,
     "triple-whopper-wo-cheese", "/burger-king/triple-whopper/wo-cheese"),
    ("Whopper", 670, 32, 41, 54,
     "whopper-wo-cheese", "/burger-king/whopper/wo-cheese"),
    ("Whopper Jr.", 330, 15, 19, 30,
     "whopper-jr-wo-cheese", "/burger-king/whopper-jr/wo-cheese"),
]


class BurgerKingNutritionSource(ChainNutritionSource):
    chain_slug = "burger_king"
    chain_name = "Burger King"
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
