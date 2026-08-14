"""
`dominos_pizza.py`'s row extraction from the official nutrition guide --
both the pizza pages (Large, Medium) and the sides page (Parmesan Bread
Bites, Cinnamon Bread Twists, added 2026-08-14 for the Perfect Combo deal).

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

from foodeals.nutrition.dominos_pizza import (
    parse_large_hand_tossed_page,
    parse_hand_tossed_pizza_page,
    parse_sides_page,
)

FIXTURE = Path(__file__).parent / "fixtures" / "dominos_large_hand_tossed_page.txt"
MEDIUM_FIXTURE = Path(__file__).parent / "fixtures" / "dominos_medium_hand_tossed_page.txt"
SIDES_FIXTURE = Path(__file__).parent / "fixtures" / "dominos_sides_page.txt"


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


def test_medium_page_uses_the_same_generic_parser_as_large() -> None:
    # `parse_hand_tossed_pizza_page` isn't actually Large-specific despite
    # its original name (kept as `parse_large_hand_tossed_page` for
    # backwards compatibility) -- same section/row layout on every Hand
    # Tossed page, just different per-slice numbers.
    text = MEDIUM_FIXTURE.read_text(encoding="utf-8")
    rows = parse_hand_tossed_pizza_page(text)

    assert set(rows) == {
        "CRUST", "SAUCE", "CHEESE PIZZA ALONG WITH OTHER TOPPINGS", "1 TOPPING PIZZA",
    }
    assert rows["CRUST"][1] == 110.0  # Medium Hand Tossed calories (vs Large's 160)
    assert rows["1 TOPPING PIZZA"][1] == 30.0  # Medium Pepperoni calories, not Bacon's 45


def test_sides_page_finds_both_wanted_rows_with_correct_serving_size() -> None:
    text = SIDES_FIXTURE.read_text(encoding="utf-8")
    rows = parse_sides_page(text)

    assert set(rows) == {"Parmesan Bread Bites", "Cinnamon Bread Twists"}
    # weight(g), calories -- indices 0 and 1 in the shared 12-column layout.
    assert rows["Parmesan Bread Bites"][0] == 64.0
    assert rows["Parmesan Bread Bites"][1] == 220.0
    assert rows["Cinnamon Bread Twists"][0] == 70.0
    assert rows["Cinnamon Bread Twists"][1] == 250.0


def test_sides_page_does_not_match_a_similarly_named_row_with_wrong_serving_count() -> None:
    # "Garlic Bread Twists" and "Parmesan Bread Twists" both precede
    # "Cinnamon Bread Twists" in the sheet and share the same "2 pieces"
    # shape -- a prefix-only match could pick either up by mistake if the
    # serving-size assertion in `_row_numbers_after_serving_size` didn't
    # also check the item name matches exactly first.
    text = SIDES_FIXTURE.read_text(encoding="utf-8")
    rows = parse_sides_page(text)

    assert rows["Cinnamon Bread Twists"][1] == 250.0  # not Garlic's 220 or Parmesan Twists' 230
