"""
`BaseFranchiseScraper.fetch_source`'s retry behavior.

Motivated by a real incident: McDonald's daily deal scrape failed on
2026-08-11 and 2026-08-12 with a plain `requests.exceptions.ReadTimeout` —
no site change, just a slow response — and with zero retries, that single
timeout killed the entire day's run. This tests the fix directly against
mocked `requests.get`, not a live site, so it can't flake on real network
conditions.
"""

from __future__ import annotations

from unittest.mock import Mock, patch

import pytest
import requests

from foodeals.models import SourceDefinition
from foodeals.scrapers.base import BaseFranchiseScraper


class _StubScraper(BaseFranchiseScraper):
    chain_slug = "stub_chain"
    chain_name = "Stub Chain"


def _response(status: int = 200) -> Mock:
    response = Mock()
    response.status_code = status
    response.text = "<html></html>"
    response.headers = {"Content-Type": "text/html"}
    response.url = "https://example.com/deals"
    if status >= 400:
        response.raise_for_status.side_effect = requests.exceptions.HTTPError(
            f"{status} error", response=response
        )
    else:
        response.raise_for_status.return_value = None
    return response


@pytest.fixture(autouse=True)
def _no_real_sleep():
    with patch("foodeals.scrapers.base.time.sleep") as mocked_sleep:
        yield mocked_sleep


def test_succeeds_immediately_without_retrying():
    scraper = _StubScraper()
    source = SourceDefinition(name="deals", url="https://example.com/deals")

    with patch("foodeals.scrapers.base.requests.get", return_value=_response()) as get:
        body, content_type, final_url = scraper.fetch_source(source)

    assert body == "<html></html>"
    assert content_type == "text/html"
    assert final_url == "https://example.com/deals"
    assert get.call_count == 1


def test_retries_a_timeout_and_then_succeeds(_no_real_sleep):
    scraper = _StubScraper()
    source = SourceDefinition(name="deals", url="https://example.com/deals")

    with patch(
        "foodeals.scrapers.base.requests.get",
        side_effect=[requests.exceptions.ReadTimeout("timed out"), _response()],
    ) as get:
        body, _, _ = scraper.fetch_source(source)

    assert body == "<html></html>"
    assert get.call_count == 2
    _no_real_sleep.assert_called_once()


def test_gives_up_after_all_attempts_are_exhausted(_no_real_sleep):
    scraper = _StubScraper()
    source = SourceDefinition(name="deals", url="https://example.com/deals")

    with patch(
        "foodeals.scrapers.base.requests.get",
        side_effect=requests.exceptions.ReadTimeout("still timing out"),
    ) as get:
        with pytest.raises(RuntimeError, match="after 3 attempts"):
            scraper.fetch_source(source)

    assert get.call_count == scraper.fetch_attempts
    assert _no_real_sleep.call_count == scraper.fetch_attempts - 1


def test_does_not_retry_a_non_transient_http_error():
    scraper = _StubScraper()
    source = SourceDefinition(name="deals", url="https://example.com/deals")

    with patch(
        "foodeals.scrapers.base.requests.get", return_value=_response(status=404)
    ) as get:
        with pytest.raises(RuntimeError, match="404"):
            scraper.fetch_source(source)

    # A 404 is a real signal about the request, not a network blip — it
    # should surface on the first attempt so `check-freshness` catches it
    # immediately instead of after a multi-attempt delay.
    assert get.call_count == 1
