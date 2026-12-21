"""Wingstop's menu filter (wingstop_menu.py) and nutrition rows (nutrition/wingstop.py).

The rows below mirror the real 2026-12-20 fastfoodmenuprices.com page's
sections and names, so the filter is pinned without a network call.
"""

from __future__ import annotations

from unittest.mock import patch

from foodeals.db_writer import _canonical_key
from foodeals.nutrition import NUTRITION_SOURCES
from foodeals.nutrition.linker import canonical_key
from foodeals.scrapers.franchises.menu_scrapers.ffmp import FfmpRow
from foodeals.scrapers.franchises.menu_scrapers.wingstop_menu import WingstopMenuScraper

_PAGE = [
    FfmpRow("Deals", "Boneless Meal Deal For 2", 23.99),
    FfmpRow("Deals", "Sweet Heat Chamoy 3pc", 3.39),
    FfmpRow("Wing Combos", "10 pc Wing Combo", 17.89),
    FfmpRow("Wing Group Packs", "40 pc Group Pack", 55.49),
    FfmpRow("Wings By the Piece", "10 Wings", 13.59),
    FfmpRow("Wings By the Piece", "15 Wings", 20.09),
    FfmpRow("Wings By the Piece", "100 Wings", 116.09),
    FfmpRow("Crispy Tenders", "3 pc Crispy Tender Combo", 11.99),
    FfmpRow("Crispy Tenders", "7 Crispy Tenders", 16.79),
    FfmpRow("Crispy Tenders", "15 Crispy Tenders", 35.99),
    FfmpRow("Chicken Sandwich", "Chicken Sandwich", 7.09),
    FfmpRow("Chicken Sandwich", "Chicken Sandwich Combo", 10.19),
    FfmpRow("Sides", "Seasoned Fries", 3.79),
    FfmpRow("Dips & Flavors", "Ranch", 1.79),
    FfmpRow("Dips & Flavors", "Side of Flavor", 1.79),
    FfmpRow("Desserts", "Triple Chocolate Chunk Brownie", 3.59),
]


def _scrape() -> tuple[WingstopMenuScraper, list[tuple[str, str]], dict[str, float]]:
    scraper = WingstopMenuScraper()
    with patch("foodeals.scrapers.franchises.menu_scrapers.ffmp.fetch_rows", return_value=_PAGE):
        return scraper, scraper.fetch_menu_items(), scraper.fetch_prices()


def test_keeps_single_orders_and_drops_bundles_sharing_sizes_and_dips() -> None:
    _, items, _ = _scrape()
    assert dict(items) == {
        "10 Wings (Plain)": "Wings",
        "7 Crispy Tenders": "Tenders",
        "Chicken Sandwich": "Sandwiches",
        "Seasoned Fries": "Sides",
        "Triple Chocolate Chunk Brownie": "Desserts",
    }


def test_wing_price_follows_the_plain_label() -> None:
    scraper, _, prices = _scrape()
    assert scraper.lookup_price("10 Wings (Plain)", prices) == 13.59


def test_every_nutrition_row_links_to_a_scraped_item_and_adds_up() -> None:
    _, items, _ = _scrape()
    stored = {_canonical_key(name) for name, _ in items} | {
        _canonical_key(n) for n in ("Cajun Fried Corn", "Cheese Fries",
                                    "Louisiana Voodoo Fries", "Buffalo Ranch Fries")
    }
    facts = list(NUTRITION_SOURCES["wingstop"]().iter_facts())
    assert len(facts) == 7
    for f in facts:
        assert canonical_key(f.item_name) in stored, f.item_name
        atwater = 4 * f.protein_g + 4 * f.carbs_g + 9 * f.fat_g
        assert abs(atwater / f.calories - 1) < 0.05, f.item_name


def test_ten_wings_is_five_two_wing_servings() -> None:
    wings = next(f for f in NUTRITION_SOURCES["wingstop"]().iter_facts()
                 if f.item_name == "10 Wings (Plain)")
    assert (wings.calories, wings.protein_g) == (5 * 140, 5 * 15)
