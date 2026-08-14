"""
`dominos_pizza.py`'s row extraction from the official nutrition guide.

The sheet lists "Regular Cheese" twice on the same page — once under
CHEESE ONLY PIZZA (the amount used when cheese is the only thing on the
pizza) and again under CHEESE PIZZA ALONG WITH OTHER TOPPINGS (a smaller
amount, since a topping is sharing the pizza with it). Using the wrong one
would overstate every topped pizza's cheese contribution; this is the
main thing worth a regression test here, since the two rows have
different numbers and the wrong one would silently produce a real-looking
but wrong total (the same shape of bug as the Wendy's half/full salad fix
elsewhere this session).
"""

from __future__ import annotations

from pathlib import Path

from foodeals.nutrition.dominos_pizza import parse_large_hand_tossed_page

FIXTURE = Path(__file__).parent / "fixtures" / "dominos_large_hand_tossed_page.txt"


def test_picks_the_shared_cheese_row_not_the_cheese_only_row() -> None:
    text = FIXTURE.read_text(encoding="utf-8")
    rows = parse_large_hand_tossed_page(text)

    # CHEESE ONLY PIZZA's Regular Cheese is 100 cal / 6 g protein;
    # CHEESE PIZZA ALONG WITH OTHER TOPPINGS' is 70 cal / 4 g protein.
    # Only the latter belongs in a topped pizza's total.
    cheese = rows["CHEESE PIZZA ALONG WITH OTHER TOPPINGS"]
    assert cheese[1] == 70.0  # CALORIES
    assert cheese[11] == 4.0  # PROTEIN


def test_all_four_wanted_rows_are_found() -> None:
    text = FIXTURE.read_text(encoding="utf-8")
    rows = parse_large_hand_tossed_page(text)

    assert set(rows) == {
        "CRUST", "SAUCE", "CHEESE PIZZA ALONG WITH OTHER TOPPINGS", "1 TOPPING PIZZA",
    }
    assert rows["CRUST"][1] == 160.0  # Hand Tossed calories
    assert rows["SAUCE"][1] == 10.0  # Pizza Sauce calories
    assert rows["1 TOPPING PIZZA"][1] == 40.0  # Pepperoni calories, not Bacon's 70
