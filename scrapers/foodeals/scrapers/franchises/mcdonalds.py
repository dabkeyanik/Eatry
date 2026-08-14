from __future__ import annotations

from foodeals_parser.chains import McDonaldsParser

from ..base import BaseFranchiseScraper
from ...models import SourceDefinition


class McDonaldsScraper(BaseFranchiseScraper):
    """
    `deal_scrape` failed every scheduled run 2026-08-11 through 2026-08-14
    (`ReadTimeout` on all 3 retries each time) after succeeding daily
    before that -- a regression, not a parser gap. Direct investigation:
    `requests` *and* `curl` both hung with 0 bytes received on every
    mcdonalds.com path tried (homepage included, not just `/deals.html`),
    and curl's trace showed a completed TLS handshake followed by the
    server silently stalling the connection after two TLS renegotiations
    -- Akamai bot mitigation keyed off the TLS/JA3 fingerprint, the same
    signature already documented for Panera Bread (`panera_bread.py`),
    just manifesting as a stall instead of a clean 403. Confirmed it was
    fingerprint-based, not header-based: a `requests` call with a full,
    realistic Chrome header set (`Accept`, `sec-ch-ua`, `Sec-Fetch-*`, ...)
    still stalled identically.

    Fixed 2026-08-14 with `curl_cffi` (`impersonate = "chrome124"` below),
    which presents an actual Chrome TLS fingerprint rather than Python's
    default one -- no extra headers needed at all, and it returned a clean
    200 with real deal content in under a second. This is meaningfully
    lighter than the headless-browser escalation the earlier note here
    predicted: the block only cared about the TLS layer, not about
    executing JS, so no browser process/binary was needed. See
    `scrapers/base.py`'s `impersonate` attribute for how this plugs into
    `fetch_source` as an opt-in per-scraper override -- every other chain
    is untouched and still uses plain `requests`.
    """

    chain_slug = "mcdonalds"
    chain_name = "McDonald's"
    parser = McDonaldsParser()
    impersonate = "chrome124"
    sources = (
        SourceDefinition(
            name="deals",
            url="https://www.mcdonalds.com/us/en-us/deals.html",
            notes="Public deals landing page. Fetched via curl_cffi impersonation, see class docstring.",
        ),
    )
