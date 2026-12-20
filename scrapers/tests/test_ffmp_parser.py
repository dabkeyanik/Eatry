"""The shared fastfoodmenuprices.com parser (menu_scrapers/ffmp.py).

The site's 2026-12 redesign broke all 18 per-chain copies of the old table
parser at once, and the weekly menu run reported "0 items" per chain for
months without anything failing loudly. These tests pin the new layout
against a frozen snippet of the real Wendy's page, the legacy layout that a
few secondary pages still serve, and the skip rules every chain now shares.
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import Mock, patch

from foodeals.scrapers.franchises.menu_scrapers.ffmp import (
    is_bundle_section,
    is_condiment_section,
    parse_rows,
)
from foodeals.scrapers.franchises.menu_scrapers.wendys_menu import WendysMenuScraper

FIXTURE = Path(__file__).parent / "fixtures" / "ffmp_wendys_snippet.html"


def _rows():
    return parse_rows(FIXTURE.read_text(encoding="utf-8"))


def test_current_layout_reads_name_price_and_section() -> None:
    rows = {r.name: r for r in _rows()}
    single = rows["Dave's Single"]  # trademark sign stripped, description ignored
    assert single.price == 6.82
    assert single.section == "Hamburgers"
    assert (single.calories, single.protein_g) == (560.0, 31.0)


def test_missing_macros_are_none_not_zero() -> None:
    fries = {r.name: r for r in _rows()}["French Fries"]
    assert fries.price == 2.18
    assert fries.calories is None and fries.protein_g is None


def test_legacy_layout_still_parses() -> None:
    html = """
    <table>
      <tr><td colspan="3">Breakfast</td></tr>
      <tr><th>FOOD</th><th>PRICE</th><th>CAL</th></tr>
      <tr><td>Egg McMuffin&reg;</td><td>$6.29</td><td>310 Cal.</td></tr>
      <tr><td>Hash Browns</td><td>$0.00</td><td>140 Cal.</td></tr>
    </table>
    """
    rows = parse_rows(html)
    assert [(r.section, r.name, r.price) for r in rows] == [("Breakfast", "Egg McMuffin", 6.29)]


def test_bundle_sections() -> None:
    for skip in ["Combos", "Extra Value Meals", "Biggie Deals", "Group Ordering",
                 "Tailgates", "You Pick Two", "Bowl", "Offers"]:
        assert is_bundle_section(skip), skip
    for keep in ["Hamburgers", "Limited Time Offers", "Protein Bowls", "Luxe Value Menu",
                 "All-Time Favorites & Limited Time Offers"]:
        assert not is_bundle_section(keep), keep


def test_condiment_sections_keep_sides() -> None:
    assert is_condiment_section("8oz Sauces")
    assert is_condiment_section("Condiments")
    assert not is_condiment_section("Sides, Sweets, Sauces")


def test_wendys_scraper_skips_combos_and_prices_every_item() -> None:
    response = Mock(status_code=200, text=FIXTURE.read_text(encoding="utf-8"))
    response.raise_for_status.return_value = None
    scraper = WendysMenuScraper()
    with patch("requests.get", return_value=response):
        items = scraper.fetch_menu_items()
        prices = scraper.fetch_prices()

    names = [name for name, _ in items]
    assert "Dave's Combo" not in names
    assert names[:3] == ["Dave's Single", "Dave's Double", "Jr. Bacon Cheeseburger"]
    assert all(scraper.lookup_price(name, prices) is not None for name in names)
    assert dict(items)["Cobb Salad"] == "Salads"


def test_fuzzy_lookup_never_drops_or_piles_on_words() -> None:
    from foodeals.scrapers.franchises.menu_scrapers.ffmp import fuzzy_price_lookup

    prices = {
        "spicy chicken sandwich": 7.31,
        "sausage egg cheese biscuit": 8.27,
        "whatachickn bites 9 pcs": 11.15,
        "sausage egg mcmuffin": 6.29,
    }
    # may add one word
    assert fuzzy_price_lookup("spicy chicken", prices) == 7.31
    # never drop one: a salad is not the sandwich
    assert fuzzy_price_lookup("spicy chicken caesar", prices) is None
    # never add two: a plain biscuit is not the egg-and-cheese one
    assert fuzzy_price_lookup("sausage biscuit", prices) is None
    # never invent a piece count
    assert fuzzy_price_lookup("whatachickn bites", prices) is None
    # word order alone is not a different item
    assert fuzzy_price_lookup("sausage mcmuffin with egg", prices) == 6.29
