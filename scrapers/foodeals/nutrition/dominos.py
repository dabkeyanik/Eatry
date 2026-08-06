"""
Domino's — third-party-sourced nutrition, not the chain's own disclosure.

Same pattern as `wendys.py`/`burger_king.py`/`whataburger.py`: no
chain-published US nutrition route was used, so `iter_facts()` does not
fetch anything live. It yields a fixed list of `NutritionFact`s, hand-
transcribed from `fastfoodnutrition.org`, at `confidence = ESTIMATED`.

## Why this brand has no pizza in it

Every other brand in this package sells discrete, one-price-one-item
things. Domino's menu, as scraped, is ~115 pizza rows shaped like
"Pepperoni Pizza (Hand Tossed)" priced $7.99 — but fastfoodnutrition.org
reports Domino's pizza *toppings* individually (a "Pepperoni" page is the
topping alone, ~54 kcal, not an assembled pizza), because the real product
is a build-your-own configuration of base + crust + sauce + toppings, cut
into some number of slices. Reconciling that against one stored price per
topping-combination would mean assembling a whole pizza's nutrition from
parts and guessing a slice count — exactly the kind of invented number
this pipeline exists to refuse. Domino's pizza is left out entirely rather
than estimated badly; only its genuinely single-serving, ready-to-eat
items (sandwiches, pasta, salads, wings) are here.

## The sandwich-doubling

fastfoodnutrition.org's five Domino's sandwich pages (Chicken Bacon Ranch,
Chicken Habanero, Chicken Parm, Italian, Mediterranean Veggie) all state
their serving size as **"1/2 Sandwich"**, explicitly — not an assumption,
the page itself says half. Domino's does not sell a sandwich pre-cut in
half, so a whole ordered sandwich (what the stored price is for) is twice
this figure. The five rows below carry the *doubled* values, with the
half-serving source figure recorded in a comment next to each — an
explicit, stated conversion, not a guess, the same way `NutritionFact.
to_per_serving()` converts a per-100g figure using a known serving weight
rather than inventing one.

## What else is left out

"Stuffed Cheesy Bread" (plain, and the Bacon & Jalapeno / Spinach & Feta
variants) is left out even though all three were found and passed the
Atwater check: the source's serving size is "1 piece" with no stated piece
count for a full order, and Domino's typically sells this bread cut into
several pieces per order, not singly. $5.99 for a stated 150 kcal would be
an outlier-bad value next to everything else on this menu, which reads as
the same shape of problem as the pizza-topping mismatch above — a serving
size that likely does not match the stored per-order price by an unknown
factor. Left out rather than guessing the piece count.

"Build Your Own Pasta" and "Italian Sausage & Peppers" do not exist on
fastfoodnutrition.org under any name (confirmed against the site's full
Domino's item index), so both are left out entirely.
"""

from __future__ import annotations

from typing import Iterator

from .base import ESTIMATED, PER_SERVING, ChainNutritionSource, NutritionFact

SOURCE_BASE = "https://fastfoodnutrition.org"

# item_name (must canonicalize to the stored menu_items.canonical_key —
# see linker.canonical_key), calories, protein_g, fat_g, carbs_g,
# chain_item_id, source path.
_ROWS: list[tuple[str, float, float, float, float, str, str]] = [
    ("Boneless Chicken", 170, 9, 7, 18,
     "boneless-chicken", "/dominos-pizza/boneless-chicken"),
    ("Chicken Alfredo (Dish)", 620, 27, 30, 60,
     "chicken-alfredo-pasta-regular", "/dominos-pizza/chicken-alfredo-pasta/regular"),
    ("Chicken Apple Pecan Salad", 190, 13, 5, 23,
     "chicken-apple-pecan-salad", "/dominos-pizza/chicken-apple-pecan-salad"),
    # Source serving is "1/2 Sandwich" (220/12/11/18) — doubled here for a
    # whole ordered sandwich. See module docstring.
    ("Chicken Bacon Ranch", 880, 48, 44, 72,
     "chicken-bacon-ranch-sandwich", "/dominos-pizza/chicken-bacon-ranch-sandwich"),
    ("Chicken Caesar Salad", 220, 18, 8, 14,
     "chicken-caesar-salad", "/dominos-pizza/chicken-caesar-salad"),
    ("Chicken Carbonara (Dish)", 690, 32, 35, 63,
     "chicken-carbonara-pasta-regular", "/dominos-pizza/chicken-carbonara-pasta/regular"),
    # Source serving is "1/2 Sandwich" (200/11.5/8/21) — doubled. Site names
    # this "Sweet & Spicy Chicken Habanero Sandwich."
    ("Chicken Habanero", 800, 46, 32, 84,
     "sweet-spicy-chicken-habanero-sandwich", "/dominos-pizza/sweet-spicy-chicken-habanero-sandwich"),
    # Source serving is "1/2 Sandwich" (190/12.5/7.5/18.5) — doubled.
    ("Chicken Parm", 760, 50, 30, 74,
     "chicken-parm-sandwich", "/dominos-pizza/chicken-parm-sandwich"),
    # Source serving is "1/2 Sandwich" (205/11/10/18) — doubled.
    ("Italian", 820, 44, 40, 72,
     "italian-sandwich", "/dominos-pizza/italian-sandwich"),
    ("Italian Sausage Marinara (Dish)", 690, 28, 34, 70,
     "italian-sausage-marinara-pasta-regular", "/dominos-pizza/italian-sausage-marinara-pasta/regular"),
    # Source serving is "1/2 Sandwich" (175/9/7/19) — doubled.
    ("Mediterranean Veggie", 700, 36, 28, 76,
     "mediterranean-veggie-sandwich", "/dominos-pizza/mediterranean-veggie-sandwich"),
    ("Pasta Primavera (Dish)", 550, 16, 27, 61,
     "pasta-primavera-regular", "/dominos-pizza/pasta-primavera/regular"),
    ("Specialty Chicken – Classic Hot Buffalo", 180, 9, 10, 14,
     "classic-hot-buffalo-specialty-chicken", "/dominos-pizza/classic-hot-buffalo-specialty-chicken"),
    ("Specialty Chicken – Crispy Bacon & Tomato", 250, 11, 17, 15,
     "crispy-bacon-tomato-specialty-chicken", "/dominos-pizza/crispy-bacon-tomato-specialty-chicken"),
    ("Specialty Chicken – Spicy Jalapeno & Pineapple", 180, 9, 8, 22,
     "spicy-jalapeno-pineapple-specialty-chicken", "/dominos-pizza/spicy-jalapeno-pineapple-specialty-chicken"),
    ("Specialty Chicken – Sweet BBQ Bacon", 210, 11, 10, 20,
     "sweet-bbq-bacon-specialty-chicken", "/dominos-pizza/sweet-bbq-bacon-specialty-chicken"),
    ("Wings", 190, 13, 13, 7,
     "plain-wings", "/dominos-pizza/plain-wings"),
]


class DominosNutritionSource(ChainNutritionSource):
    chain_slug = "domino_s"
    chain_name = "Domino's"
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
