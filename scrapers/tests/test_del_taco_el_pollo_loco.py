"""Del Taco and El Pollo Loco: menu filters and nutrition rows.

Rows mirror the real 2026-12-20 fastfoodmenuprices.com pages' sections and
names, so the filters are pinned without a network call.
"""

from __future__ import annotations

from unittest.mock import patch

import pytest

from foodeals.db_writer import _canonical_key
from foodeals.nutrition import NUTRITION_SOURCES
from foodeals.nutrition.linker import canonical_key
from foodeals.scrapers.franchises.menu_scrapers.del_taco_menu import DelTacoMenuScraper
from foodeals.scrapers.franchises.menu_scrapers.el_pollo_loco_menu import ElPolloLocoMenuScraper
from foodeals.scrapers.franchises.menu_scrapers.ffmp import FfmpRow

_DEL_TACO = [
    FfmpRow("NEW Featured Items", "New Carnitas Big Fat Taco", 5.19),
    FfmpRow("NEW Featured Items", "Carnitas Street Tacos Meal", 14.99),
    FfmpRow("Big Fat Tacos", "Carne Asada Steak Big Fat Taco", 6.09),
    FfmpRow("NEW Get A Lot Value Menu", "New Get A Lot Pack", 11.69),
    FfmpRow("NEW Get A Lot Value Menu", "New Value Bean & Cheese Red Burrito", 1.39),
    FfmpRow("Meals", "Del Beef Burrito Meal", 12.59),
    FfmpRow("Tacos", "The Del Taco", 2.89),
    FfmpRow("Tacos", "The Del Taco (soft)", 2.89),
    FfmpRow("Classic Burritos", "2 For Classic Burritos – Mix & Match", 9.19),
    FfmpRow("Classic Burritos", "½ lb Bean & Cheese Red Burrito", 2.89),
    FfmpRow("Drinks", "Iced Coffee", 2.99),
    FfmpRow("Digital Exclusives", "New Fresh Deal", 9.09),
]

_EL_POLLO_LOCO = [
    FfmpRow("Chicken Meals", "2pc Chicken Leg & Thigh Meal", 14.69),
    FfmpRow("Family Chicken Meals", "8pc Chicken Only", 22.69),
    FfmpRow("Bowls", "Original Pollo Bowl", 7.89),
    FfmpRow("Sides & Sauces", "Pinto Beans", 6.39),
    FfmpRow("Sides & Sauces", "House Ranch Dressing", 1.19),
    FfmpRow("Sides & Sauces", "Creamy Chipotle Sauce", 0.99),
    FfmpRow("Sides & Sauces", "Guacamole", 4.19),
    FfmpRow("Snacks & Sweets", "1 Pack of Tortillas (2)", 0.99),
    FfmpRow("Kids Meals", "BRC Kids Meal", 9.39),
    FfmpRow("Drinks", "Regular Drink", 3.79),
    FfmpRow("Drinks", "Large Drink", 4.39),
]


def _scrape(cls, page):
    scraper = cls()
    with patch("foodeals.scrapers.franchises.menu_scrapers.ffmp.fetch_rows", return_value=page):
        items = scraper.fetch_menu_items()
        prices = scraper.fetch_prices()
    return scraper, dict(items), prices


def test_del_taco_drops_bundles_and_the_new_prefix() -> None:
    _, items, _ = _scrape(DelTacoMenuScraper, _DEL_TACO)
    assert set(items) == {
        "Carnitas Big Fat Taco", "Carne Asada Steak Big Fat Taco",
        "Value Bean & Cheese Red Burrito", "The Del Taco", "The Del Taco (soft)",
        "½ lb Bean & Cheese Red Burrito", "Iced Coffee",
    }


def test_del_taco_steak_is_not_a_beverage() -> None:
    _, items, _ = _scrape(DelTacoMenuScraper, _DEL_TACO)
    assert items["Carne Asada Steak Big Fat Taco"] == "Tacos"
    assert items["Iced Coffee"] == "Beverages"


def test_del_taco_value_burrito_keeps_its_own_price() -> None:
    scraper, _, prices = _scrape(DelTacoMenuScraper, _DEL_TACO)
    assert scraper.lookup_price("Value Bean & Cheese Red Burrito", prices) == 1.39
    assert scraper.lookup_price("½ lb Bean & Cheese Red Burrito", prices) == 2.89


def test_el_pollo_loco_drops_meals_packs_and_condiments() -> None:
    _, items, _ = _scrape(ElPolloLocoMenuScraper, _EL_POLLO_LOCO)
    assert items == {
        "Original Pollo Bowl": "Bowls",
        "Pinto Beans": "Sides",
        "Regular Drink": "Beverages",
        "Large Drink": "Beverages",
    }


def test_el_pollo_loco_drink_sizes_priced_separately() -> None:
    scraper, _, prices = _scrape(ElPolloLocoMenuScraper, _EL_POLLO_LOCO)
    assert scraper.lookup_price("Regular Drink", prices) == 3.79
    assert scraper.lookup_price("Large Drink", prices) == 4.39


@pytest.mark.parametrize("cls, key, count", [
    (DelTacoMenuScraper, "del_taco", 25),
    (ElPolloLocoMenuScraper, "el_pollo_loco", 10),
])
def test_nutrition_rows_add_up_and_survive_the_name_cleaner(cls, key, count) -> None:
    scraper = cls()
    facts = list(NUTRITION_SOURCES[key]().iter_facts())
    assert len(facts) == count
    for f in facts:
        # The stored key is what the menu writer makes of the cleaned name.
        assert canonical_key(f.item_name) == _canonical_key(scraper.clean_name(f.item_name)), f.item_name
        assert not scraper.skip_name(f.item_name), f.item_name
        atwater = 4 * f.protein_g + 4 * f.carbs_g + 9 * f.fat_g
        assert abs(atwater / f.calories - 1) < 0.07, f.item_name
