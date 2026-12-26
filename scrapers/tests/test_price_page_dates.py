"""Price dates and loud failures for the fastfoodmenuprices.com scrapers.

Two ways the weekly menu run misled the site (audit, 2026-12-26):
- every re-scrape stamped unchanged prices with the run's date, so August
  prices read "as of Dec 2026"; the page's own "Updated on" date is now the
  price date;
- a page that answered with no menu rows came through as "0 items" and
  nothing failed; now it raises.
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from foodeals.scrapers.franchises.menu_scrapers import ffmp
from foodeals.scrapers.franchises.menu_scrapers.mcdonalds_menu import McDonaldsMenuScraper

FIXTURE = Path(__file__).parent / "fixtures" / "ffmp_wendys_snippet.html"


def _response(text: str) -> Mock:
    response = Mock(status_code=200, text=text)
    response.raise_for_status.return_value = None
    return response


@pytest.mark.parametrize("text, expected", [
    ('<span class="updated">Updated on Aug 28, 2026</span>', "2026-08-28T12:00:00+00:00"),
    ("Updated on December 3, 2026", "2026-12-03T12:00:00+00:00"),
    ("Updated on Sept. 9, 2026", "2026-09-09T12:00:00+00:00"),
    ("no date here", None),
    ("Updated on Smarch 1, 2026", None),
])
def test_page_updated_on(text, expected):
    assert ffmp.page_updated_on(text) == expected


def test_page_date_is_found_with_or_without_www():
    ffmp.note_page("https://fastfoodmenuprices.com/test-prices/", "Updated on Aug 28, 2026")
    assert ffmp.updated_on("https://www.fastfoodmenuprices.com/test-prices/") == "2026-08-28T12:00:00+00:00"
    assert ffmp.updated_on("https://www.fastfoodmenuprices.com/other-prices/") is None
    assert ffmp.updated_on(None) is None


def test_fetch_rows_records_the_page_date():
    html = "<p>Updated on Jul 4, 2026</p>" + FIXTURE.read_text(encoding="utf-8")
    url = "https://www.fastfoodmenuprices.com/dated-prices/"
    with patch("requests.get", return_value=_response(html)):
        assert ffmp.fetch_rows(url)
    assert ffmp.updated_on(url) == "2026-07-04T12:00:00+00:00"


def test_a_page_with_no_rows_raises():
    blocked = "<html><title>Just a moment...</title><body>Checking your browser</body></html>"
    with patch("requests.get", return_value=_response(blocked)):
        with pytest.raises(ffmp.EmptyPage, match="no menu rows"):
            ffmp.fetch_rows("https://www.fastfoodmenuprices.com/blocked-prices/")


def test_mcdonalds_falls_back_to_the_price_page_items():
    scraper = McDonaldsMenuScraper()
    fallback = [("McChicken", "Chicken")]
    with patch.object(McDonaldsMenuScraper, "_official_menu_items", side_effect=RuntimeError("403 Forbidden")), \
         patch.object(ffmp.FfmpMenuScraper, "fetch_menu_items", return_value=fallback):
        assert scraper.fetch_menu_items() == fallback


def test_mcdonalds_uses_the_official_menu_when_it_answers():
    scraper = McDonaldsMenuScraper()
    official = [("Big Mac", "Burgers")]
    with patch.object(McDonaldsMenuScraper, "_official_menu_items", return_value=official), \
         patch.object(ffmp.FfmpMenuScraper, "fetch_menu_items", side_effect=AssertionError("not used")):
        assert scraper.fetch_menu_items() == official
