"""
Wendy's — third-party-sourced nutrition, not the chain's own disclosure.

Every other source in this package is the chain's own FDA-mandated
disclosure, read straight off a page or API the chain itself serves.
Wendy's has none reachable on the open web — confirmed again 2026-08-06,
after `wendys.com/nutrition*` all 404 or render client-side, and every
"Wendy's nutrition calculator" result online is a third party's tool, not
Wendy's own (see the roadmap's §2.5/§8 for what had already been tried
before this).

So this module is deliberately different from every sibling here:
`iter_facts()` does not fetch anything live. It yields a fixed list of
`NutritionFact`s, hand-transcribed from `fastfoodnutrition.org` — a
third-party aggregator whose own item pages state "Nutritional information
source: Wendy's", which is plausible but not something this project can
verify back to a live Wendy's page the way McDonald's/Taco Bell/Jack in the
Box's figures are. That gap is the whole reason `confidence = ESTIMATED`
here instead of the `CONFIRMED` every other source in this package uses:
`get_top_items`'s ranking gate admits both tiers, but the app labels this
one "estimated" rather than presenting it as equally authoritative.

## What is and is not included

Every row below passed `4 * protein_g + 4 * carbs_g + 9 * fat_g ≈ calories`
(the same self-check the Jack in the Box PDF source uses) within about 5%.

Two of the 27 stored, priced, ranking-eligible items with no "Jr." or
"Dave's" qualifier — a plain "Cheeseburger" and a plain "Hamburger" — do not
exist as their own product on fastfoodnutrition.org at all (checked both by
guessed URL and by reading the whole Wendy's burger category); rather than
guess which existing product they might mean, they are left out.

Two more — "Homestyle Chicken" and "Ultimate Chicken Grill" — the source
itself flags as discontinued/replaced on its own page, even though both are
still active, priced rows in our own menu scrape and both pass the Atwater
check cleanly. A number that reconciles arithmetically is not evidence it is
still what the chain currently sells, and this project's own history (the
roadmap's §1.3, a scraper quietly serving the wrong country's data because
it "looked" fine) is exactly the shape of mistake a discontinued-but-tidy
number would be. Left out rather than guessed at.
"""

from __future__ import annotations

from typing import Iterator

from .base import ESTIMATED, PER_SERVING, ChainNutritionSource, NutritionFact

SOURCE_BASE = "https://fastfoodnutrition.org"

# item_name (must canonicalize to the stored menu_items.canonical_key —
# see linker.canonical_key), calories, protein_g, fat_g, carbs_g,
# chain_item_id, source path.
_ROWS: list[tuple[str, float, float, float, float, str, str]] = [
    ("4 Pc. Chicken Nuggets", 170, 9, 11, 10,
     "chicken-nuggets-4pc", "/wendys/chicken-nuggets/4-piece"),
    # Same real product/page as the row above — two stored menu items from
    # different scrape eras, kept distinct here (own chain_item_id) so both
    # rows link.
    ("4 Pc. Regular or Spicy Chicken Nuggets", 170, 9, 11, 10,
     "chicken-nuggets-4pc-regular-or-spicy", "/wendys/chicken-nuggets/4-piece"),
    ("6 Pc. Regular or Spicy Chicken Nuggets", 250, 13, 16, 14,
     "chicken-nuggets-6pc", "/wendys/chicken-nuggets/6-piece"),
    ("Apple Pecan Chicken", 520, 39, 23, 41,
     "apple-pecan-chicken-salad-full", "/wendys/apple-pecan-chicken-salad/full"),
    ("Asiago Ranch Chicken Club", 500, 42, 22, 34,
     "asiago-ranch-club-grilled", "/wendys/asiago-ranch-club/w-grilled-chicken"),
    ("Asian Cashew Chicken", 210, 33, 4, 13,
     "asian-cashew-chicken-salad-whole", "/wendys/asian-cashew-chicken-salad/whole"),
    ("Bacon & Cheese Baked Potato", 440, 17, 13, 64,
     "bacon-cheese-baked-potato", "/wendys/bacon-cheese-baked-potato"),
    ("Baconator", 920, 57, 60, 38,
     "baconator-single", "/wendys/baconator-single"),
    ("BBQ Ranch Chicken", 390, 40, 15, 28,
     "bbq-ranch-chicken-salad-whole", "/wendys/bbq-ranch-chicken-salad/whole"),
    ("Chicken Go Wrap (Spicy or Grilled)", 260, 19, 10, 25,
     "chicken-go-wrap-grilled", "/wendys/chicken-go-wrap/w-grilled-chicken"),
    ("Chili", 240, 16, 11, 21,
     "chili-small", "/wendys/chili/small"),
    ("Crispy Chicken Sandwich", 330, 14, 16, 32,
     "crispy-chicken-sandwich", "/wendys/crispy-chicken-sandwich"),
    ("Dave's Hot 'n Juicy 1/2 lb Double with Cheese", 810, 49, 51, 39,
     "daves-double-cheeseburger", "/wendys/daves-double-cheeseburger"),
    ("Dave's Hot 'n Juicy 1/4 lb Single with Cheese", 570, 29, 34, 38,
     "daves-single-cheeseburger", "/wendys/daves-single-cheeseburger"),
    ("Dave's Hot 'n Juicy 3/4 lb Triple with Cheese", 1090, 70, 73, 41,
     "daves-triple-cheeseburger", "/wendys/daves-triple-cheeseburger"),
    ("Double Stack", 440, 26, 27, 26,
     "double-stack", "/wendys/double-stack"),
    ("Gouda Bacon Cheeseburger", 640, 37, 38, 37,
     "gouda-bacon-cheeseburger", "/wendys/gouda-bacon-cheeseburger"),
    ("Grilled Chicken Wrap", 420, 27, 16, 41,
     "grilled-chicken-ranch-wrap", "/wendys/grilled-chicken-ranch-wrap"),
    ("Jr. Bacon Cheeseburger", 390, 19, 24, 25,
     "jr-bacon-cheeseburger", "/wendys/jr-bacon-cheeseburger-jbc"),
    ("Jr. Cheeseburger", 310, 16, 16, 26,
     "jr-cheeseburger", "/wendys/jr-cheeseburger"),
    ("Jr. Cheeseburger Deluxe", 360, 16, 21, 27,
     "jr-cheeseburger-deluxe", "/wendys/jr-cheeseburger-deluxe"),
    # Same page as "Chili" above — Wendy's renamed the same soup at some
    # point, and both names exist as separate stored rows.
    ("Rich & Meaty Chili", 240, 16, 11, 21,
     "chili-small-rich-meaty", "/wendys/chili/small"),
    ("Son of Baconator", 690, 36, 45, 35,
     "son-of-baconator", "/wendys/son-of-baconator"),
    ("Spicy Chicken", 500, 28, 19, 51,
     "spicy-chicken-fillet-sandwich", "/wendys/spicy-chicken-fillet-sandwich"),
    ("Spicy Chicken Caesar", 470, 37, 25, 26,
     "spicy-chicken-caesar-salad-whole", "/wendys/spicy-chicken-caesar-salad/whole"),
]


class WendysNutritionSource(ChainNutritionSource):
    chain_slug = "wendy_s"
    chain_name = "Wendy's"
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
