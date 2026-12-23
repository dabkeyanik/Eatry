"""Zaxby's menu filter (zaxbys_menu.py) and its reviewed nutrition file.

The rows mirror the real 2026-12-23 fastfoodmenuprices.com page's sections
and names, so the filter is pinned without a network call.
"""

from __future__ import annotations

from unittest.mock import patch

from foodeals.db_writer import _canonical_key
from foodeals.nutrition import NUTRITION_SOURCES
from foodeals.nutrition.ffn import ATWATER_TOLERANCE
from foodeals.nutrition.linker import canonical_key
from foodeals.scrapers.franchises.menu_scrapers.ffmp import FfmpRow
from foodeals.scrapers.franchises.menu_scrapers.zaxbys_menu import ZaxbysMenuScraper

_PAGE = [
    FfmpRow("Specials", "Chicken Fajita Quesadilla With Drink", 13.98),
    FfmpRow("Specials", "Chicken Fajita Quesadilla", 11.34),
    FfmpRow("Specials", "Dry Rub Chicken Finger Plate", 15.83),
    FfmpRow("Fingerz & Wings Meals", "Boneless Wings Meal", 11.34),
    FfmpRow("Sandwich Meals", "Zaxbys Signature Sandwich", 11.6),
    FfmpRow("Famous Fingerz & Wings", "Chicken Fingerz – 5", 10.81),
    FfmpRow("Famous Fingerz & Wings", "Chicken Fingerz – 20", 39.32),
    FfmpRow("Famous Fingerz & Wings", "10 Sauced Chicken Fingerz", 23.09),
    FfmpRow("Famous Fingerz & Wings", "20 Sauced Chicken Fingerz", 44.6),
    FfmpRow("Shareables: Fingerz, Wings & Extras", "Fried Pickles", 6.59),
    FfmpRow("Shareables: Fingerz, Wings & Extras", "2 Nibblerz", 5.28),
    FfmpRow("Zax Packz", "Chicken Fingerz Zax Packz", 50.15),
    FfmpRow("Sides", "Crinkle Fries – Large", 4.21),
    FfmpRow("Sides", "Crinkle Fries – Regular", 3.68),
    FfmpRow("Sides", "Extra Sauce", 0.33),
    FfmpRow("Sides", "Zax Sauce – 16 OZ", 6.59),
    FfmpRow("Beverages", "Drink", 3.55),
    FfmpRow("Beverages", "Gallon of Sweet Tea", 6.9),
    FfmpRow("Zax Kids", "Kiddie Cheese", 7.91),
    FfmpRow("Platters", "Nibblerz Platter", 72.59),
]


def _scrape() -> tuple[ZaxbysMenuScraper, list[tuple[str, str]], dict[str, float]]:
    scraper = ZaxbysMenuScraper()
    with patch("foodeals.scrapers.franchises.menu_scrapers.ffmp.fetch_rows", return_value=_PAGE):
        return scraper, scraper.fetch_menu_items(), scraper.fetch_prices()


def test_items_kept_and_named() -> None:
    _, items, _ = _scrape()
    assert [name for name, _ in items] == [
        "Chicken Fajita Quesadilla",
        "5 Chicken Fingerz",
        "10 Sauced Chicken Fingerz",
        "Fried Pickles",
        "2 Nibblerz",
        "Crinkle Fries",
    ]


def test_regular_fries_get_the_regular_price() -> None:
    """The large row comes first on the page; prices are first-row-wins."""
    scraper, _, prices = _scrape()
    assert scraper.lookup_price("Crinkle Fries", prices) == 3.68
    assert scraper.lookup_price("5 Chicken Fingerz", prices) == 10.81


def test_reviewed_nutrition_rows() -> None:
    facts = list(NUTRITION_SOURCES["zaxbys"]().iter_facts())
    names = {f.item_name for f in facts}
    assert len(facts) == 10
    assert {"5 Chicken Fingerz", "10 Chicken Fingerz", "Crinkle Fries"} <= names
    assert "Chocolate Milkshake" not in names  # matched a different product
    fries = next(f for f in facts if f.item_name == "Crinkle Fries")
    assert fries.calories == 360  # the Regular, not the Large (580)
    for fact in facts:
        assert canonical_key(fact.item_name) == _canonical_key(fact.item_name)
        energy = 4 * fact.protein_g + 4 * fact.carbs_g + 9 * fact.fat_g
        assert abs(energy / fact.calories - 1) <= ATWATER_TOLERANCE, fact.item_name
