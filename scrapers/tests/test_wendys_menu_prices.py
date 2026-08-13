"""
`WendysMenuScraper._fetch_price_page`'s Half/Full price bug.

fastfoodmenuprices.com/wendys-prices/ lists four chicken salads twice each,
split by a size column into "Half" and "Full" rows with the same item name.
`_fetch_price_page` used to read only the name and price columns, so
first-seen-wins silently kept the cheaper "Half" row and threw the "Full"
one away — while nutrition/wendys.py's hand-transcribed figures for these
same four items are always the full/whole-size product (its own
"-full"/"-whole" fastfoodnutrition.org paths). The result: a $6.69, ~39 g
protein salad ranked in the app at its $4.69 half price, inflating
protein-per-dollar for exactly these four items. Confirmed live 2026-08-13
against the real page before fixing.

This fixture also covers the one thing the fix must *not* break: a
Regular/Large size split (Hot Coffee) where first-seen-wins choosing the
smaller, a-la-carte size is already correct and has nothing to do with the
half/full salad bug.
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import Mock, patch

from foodeals.scrapers.franchises.menu_scrapers.wendys_menu import (
    WendysMenuScraper,
)

FIXTURE = Path(__file__).parent / "fixtures" / "wendys_prices_snippet.html"


def _mock_response() -> Mock:
    response = Mock()
    response.status_code = 200
    response.text = FIXTURE.read_text(encoding="utf-8")
    response.raise_for_status.return_value = None
    return response


def test_full_salad_price_wins_over_half() -> None:
    with patch("requests.get", return_value=_mock_response()):
        prices = WendysMenuScraper().fetch_prices()

    for name in (
        "apple pecan chicken",
        "asian cashew chicken",
        "bbq ranch chicken",
        "spicy chicken caesar",
    ):
        assert prices[name] == 6.69, f"{name} should resolve to the Full price"


def test_unaffected_size_split_keeps_first_seen() -> None:
    with patch("requests.get", return_value=_mock_response()):
        prices = WendysMenuScraper().fetch_prices()

    assert prices["hot coffee regular or decaf"] == 0.99


def test_unqualified_value_menu_rows_still_parsed() -> None:
    with patch("requests.get", return_value=_mock_response()):
        prices = WendysMenuScraper().fetch_prices()

    assert prices["jr cheeseburger"] == 0.99
    assert prices["crispy chicken sandwich"] == 0.99
