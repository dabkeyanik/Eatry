"""
`_fuzzy_price_lookup`'s word-order bug, and the dead breakfast price URL.

Two things went wrong with McDonald's breakfast pricing, found while
investigating why every McDonald's breakfast item had `price = NULL`
(2026-08-13):

1. `BREAKFAST_PRICES_URL` pointed at
   fastfoodmenuprices.com/mcdonalds-breakfast-prices/, which now 404s — the
   aggregator moved the page. That alone explains the total absence of
   breakfast prices; not tested here (a live-URL check belongs in
   check-freshness, not a unit test), just fixed by pointing the constant at
   the page's current path.

2. Independently, `_fuzzy_price_lookup` used `difflib.get_close_matches`
   with `n=1` — the single character-sequence-closest candidate. For a query
   like "sausage mcmuffin with egg", "sausage mcmuffin" (no egg, $2.89) is a
   closer *character sequence* than "sausage egg mcmuffin" (the item that
   actually has egg, $6.29), because reordering costs more edit distance
   than dropping a word outright. The fix checks for a same-words-
   different-order candidate first (token-set equality, ignoring stopwords)
   and prefers it outright before falling back to raw closeness — the same
   "exact key beats fuzzy score" precedence the nutrition linker
   (linker.py) already uses for its own name matching.

Checked, but deliberately not fixed here: the raw-closeness fallback this
token-set check sits in front of has its own, separate bug — it accepts a
match whose words are a *superset* of the query's (e.g. "egg and cheese
bagel" matching "steak egg cheese bagel", $8.39, an item with meat the
query never asked for). Tried tightening that fallback to reject any
superset match; checked against every McDonald's item already in the live
database first, the same discipline the nutrition linker's guards use.
It does catch that case and a couple of others (`Vanilla Cone` matching
`vanilla shake`, `Chocolate Chip Cookie` matching `chocolate shake`), but
it also flips 8 *currently-correct* matches to refused — every McCafé
flavor variant, `DASANI Water`, `Sweet Tea` — because their real match
just adds a genuinely-interchangeable qualifier word ("bottled", "iced")
rather than a different product. Net negative and out of scope for a
breakfast-pricing fix, so left alone; the one live-data consequence
(`Egg and Cheese Bagel` has no reliable price) is handled by excluding it
by hand from the live write rather than trusting this fallback for it.
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import Mock, patch

from foodeals.scrapers.franchises.menu_scrapers.mcdonalds_menu import (
    McDonaldsMenuScraper,
    _fuzzy_price_lookup,
)

FIXTURE = Path(__file__).parent / "fixtures" / "mcdonalds_breakfast_prices_snippet.html"


def _mock_response() -> Mock:
    response = Mock()
    response.status_code = 200
    response.text = FIXTURE.read_text(encoding="utf-8")
    response.raise_for_status.return_value = None
    return response


def _fetch_prices() -> dict[str, float]:
    scraper = McDonaldsMenuScraper()
    scraper.prices_url = "https://example.com/fixture"
    scraper.extra_price_urls = ()
    with patch("requests.get", return_value=_mock_response()):
        return scraper.fetch_prices()


def test_reordered_query_prefers_the_matching_ingredient_over_closeness() -> None:
    prices = _fetch_prices()

    assert _fuzzy_price_lookup("sausage mcmuffin with egg", prices) == 6.29
    assert _fuzzy_price_lookup("sausage biscuit with egg", prices) == 5.99


def test_exact_matches_are_untouched_by_the_fuzzy_path() -> None:
    prices = _fetch_prices()

    assert prices["sausage mcmuffin"] == 2.89
    assert prices["sausage egg mcmuffin"] == 6.29


def test_known_remaining_gap_a_meatless_variant_still_matches_a_meat_one() -> None:
    """Documents a real, un-fixed gap rather than hiding it.

    "Egg and Cheese Bagel" has no token-set-equal candidate (nothing on this
    page is *just* egg and cheese), so it falls through to the raw-closeness
    fallback, which still wrongly prefers "steak egg cheese bagel" — see the
    module docstring for why tightening this further was tried and reverted.
    Any change that makes this assertion fail should be treated as a fix
    worth documenting, not a silent behavior change.
    """
    prices = _fetch_prices()

    assert _fuzzy_price_lookup("egg and cheese bagel", prices) == 8.39
