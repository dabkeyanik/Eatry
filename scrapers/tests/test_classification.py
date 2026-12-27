"""Tests for menu item classification.

The regression cases at the top are real rows from the production database on
2026-08-03, every one of them classified `beverage` because `"tea" in "steak"`
was true under substring matching.
"""

from __future__ import annotations

import pytest

from foodeals.classification import classify_menu_item, tokenize


def kind(name: str, category: str | None = None, description: str | None = None) -> str:
    return classify_menu_item(
        item_name=name, category=category, description=description
    )["item_kind"]


def eligible(name: str, category: str | None = None) -> bool:
    return classify_menu_item(item_name=name, category=category)[
        "protein_ranking_eligible"
    ]


class TestSteakIsNotTea:
    """Every one of these was stored as `beverage` in production."""

    @pytest.mark.parametrize(
        "name",
        [
            "Country-Fried Steak Biscuit",
            "Steak Grilled Cheese Burrito",
            "Steak, Egg & Cheese Bagel",
            "Steak & White Cheddar",
            "Philly Steak Pizza (New York Style)",
            "Philly Cheese Steak",
            "Philly Steak Pizza (Hand Tossed)",
            "Steak & Egg Burrito",
        ],
    )
    def test_steak_items_are_food(self, name: str) -> None:
        result = classify_menu_item(item_name=name)
        assert result["is_beverage"] is False, name
        assert result["is_food"] is True, name
        assert result["protein_ranking_eligible"] is True, name


class TestSubstringTraps:
    """Other whole-word traps the old substring matcher fell into."""

    def test_barbecue_is_not_a_candy_bar(self) -> None:
        assert kind("Barbecue Bacon Burger") == "entree"

    def test_veggie_is_not_an_egg(self) -> None:
        assert kind("Veggie Pizza") == "entree"

    def test_oatmeal_is_not_a_meal_combo(self) -> None:
        assert kind("Fruit & Maple Oatmeal") != "combo"

    def test_pieces_is_not_a_pie(self) -> None:
        assert kind("8 Pieces Chicken") != "dessert"

    def test_watermelon_is_not_water(self) -> None:
        result = classify_menu_item(item_name="Watermelon Slush")
        # Slush is a drink, but it must be reached via "slush", not "water".
        assert result["is_beverage"] is True
        assert kind("Watermelon Sour Patch") != "beverage"


class TestBeverages:
    @pytest.mark.parametrize(
        "name",
        [
            "Hot Coffee (Regular or Decaf)",
            "Smooth Roast Coffee",
            "McCafé Premium Roast Coffee",
            "Coke Zero",
            "Ocean Water",
            "Sweet Tea",
            "Dr Pepper",
            "Bottled Water",
        ],
    )
    def test_drinks_are_not_rankable(self, name: str) -> None:
        result = classify_menu_item(item_name=name)
        assert result["is_beverage"] is True, name
        assert result["protein_ranking_eligible"] is False, name

    def test_shakes_stay_rankable(self) -> None:
        for name in ["Chocolate Shake", "Vanilla Frosty", "Oreo Milkshake"]:
            result = classify_menu_item(item_name=name)
            assert result["item_kind"] == "shake", name
            assert result["protein_ranking_eligible"] is True, name


class TestBrandNameDrinks:
    """Proprietary drink names carry no generic beverage word of their own.

    Found the same day as `TestMcCafeGaps`, checking every menu item filed
    under a "Beverages"/"Drinks" category against `is_beverage`. None of
    these were live production bugs — Sonic and Domino's aren't a confirmed
    brand yet, and McDonald's/Taco Bell's here still lack a price or
    confirmed nutrition — but "slush"/"limeade" already had their plural
    listed for every *other* word in `_BEVERAGE`, and a soda brand name is
    exactly the kind of gap that becomes live the moment its data lands.
    """

    @pytest.mark.parametrize(
        "name",
        [
            "Candy Slushes",
            "Famous Slushes",
            "Real Fruit Slushes",
            "Signature Limeades",
            "MTN DEW",
            "MTN DEW Baja Blast",
            "MTN DEW Baja Blast Zero Sugar",
            "Hi-C Orange Lavaburst",
            "Pibb Xtra",
        ],
    )
    def test_brand_name_drinks_are_not_rankable(self, name: str) -> None:
        result = classify_menu_item(item_name=name)
        assert result["is_beverage"] is True, name
        assert result["protein_ranking_eligible"] is False, name


class TestMcCafeGaps:
    """Two coffee drinks ranking as food in production on 2026-08-04.

    17 of 20 McCafe items already classified correctly via "latte", "coffee",
    "cappuccino" or "mocha". These two slipped through: one for a plain
    missing keyword, the other because the tokenizer is ASCII-only and an
    accented name loses its last letters before any keyword gets a look.
    """

    def test_macchiato_was_a_missing_keyword(self) -> None:
        for name in ["McCafé Caramel Macchiato", "McCafé Iced Caramel Macchiato"]:
            result = classify_menu_item(item_name=name)
            assert result["is_beverage"] is True, name
            assert result["protein_ranking_eligible"] is False, name

    def test_frappe_survives_losing_its_accent(self) -> None:
        # `tokenize` drops "é" (ASCII-only regex), so this name tokenizes to
        # ["mccafe", "caramel", "frapp"] — "frappe" itself never matches.
        result = classify_menu_item(item_name="McCafé Caramel Frappé")
        assert result["is_beverage"] is True
        assert result["protein_ranking_eligible"] is False


class TestCondiments:
    @pytest.mark.parametrize(
        "name",
        [
            "Creamy Ranch Sauce",
            "Mayonnaise Packet",
            "Ketchup Packet",
            "Limited Time OnlyHunter Sauce",
            "Ranch Dressing",
        ],
    )
    def test_condiments_are_not_rankable(self, name: str) -> None:
        """These ranked #1 and #2 by protein per dollar in production."""
        result = classify_menu_item(item_name=name)
        assert result["item_kind"] == "sauce", name
        assert result["is_food"] is False, name
        assert result["protein_ranking_eligible"] is False, name


class TestSauceAsTopping:
    """A sauce word before the food word is a topping, not the item.

    Del Taco's "Queso Loaded Fries" and "Epic Loaded Queso Burrito" were
    classed as sauces, so their nutrition was rejected as a condiment with
    20+ g of protein.
    """

    @pytest.mark.parametrize(
        ("name", "expected"),
        [
            ("Queso Loaded Fries", "side"),
            ("3 Layer Queso Nachos", "side"),
            ("Epic Loaded Queso Chicken Burrito", "entree"),
            ("Salsa Verde Chicken Bowl", "entree"),
            ("Honey Mustard Chicken Sandwich", "entree"),
        ],
    )
    def test_topping_then_food_is_food(self, name: str, expected: str) -> None:
        result = classify_menu_item(item_name=name)
        assert result["item_kind"] == expected, name
        assert result["protein_ranking_eligible"] is True, name

    @pytest.mark.parametrize(
        "name",
        [
            "Big Mac Sauce",
            "Chips & Queso",
            "Chips and Guacamole",
            "Nacho Cheese Sauce",
            "Queso Dip",
            "Guacamole Side",
            "Dipping Sauce for Chicken",
            "Side of Salsa",
        ],
    )
    def test_sauce_last_is_still_sauce(self, name: str) -> None:
        result = classify_menu_item(item_name=name)
        assert result["item_kind"] == "sauce", name
        assert result["protein_ranking_eligible"] is False, name


class TestOrdinaryItems:
    @pytest.mark.parametrize(
        ("name", "expected"),
        [
            ("Big Mac", "entree"),
            ("Whopper", "entree"),
            ("McChicken", "entree"),
            ("Crispy Chicken Jr.", "entree"),
            ("Medium French Fries", "side"),
            ("Side Salad", "side"),
            ("Apple Pie", "dessert"),
            ("Chocolate Chip Cookie", "dessert"),
            ("$4 Meal Deal", "combo"),
            ("Sausage McMuffin", "breakfast"),
        ],
    )
    def test_kind(self, name: str, expected: str) -> None:
        assert kind(name) == expected


class TestNameBeatsContext:
    def test_a_burrito_in_a_drinks_section_is_still_food(self) -> None:
        result = classify_menu_item(
            item_name="Steak & Egg Burrito", category="Drinks & Sides"
        )
        assert result["is_beverage"] is False
        assert result["protein_ranking_eligible"] is True

    def test_a_drink_named_plainly_is_still_a_drink(self) -> None:
        result = classify_menu_item(item_name="Coffee", category="Breakfast")
        assert result["is_beverage"] is True
        assert result["protein_ranking_eligible"] is False


class TestTokenize:
    def test_splits_on_punctuation(self) -> None:
        assert tokenize("Steak, Egg & Cheese Bagel") == [
            "steak",
            "egg",
            "cheese",
            "bagel",
        ]

    def test_lowercases(self) -> None:
        assert tokenize("BIG MAC") == ["big", "mac"]


@pytest.mark.parametrize("name", ["Biscuit 'N' Gravy", "French Toast Dips"])
def test_dishes_named_after_their_sauce_are_food(name: str) -> None:
    result = classify_menu_item(item_name=name, category=None, description=None)
    assert result["protein_ranking_eligible"]


def test_chips_and_queso_is_still_a_condiment() -> None:
    result = classify_menu_item(item_name="Chips & Queso", category=None, description=None)
    assert not result["protein_ranking_eligible"]
