from __future__ import annotations

from foodeals_parser.chains import McDonaldsParser

from ..base import BaseFranchiseScraper
from ...models import SourceDefinition


class McDonaldsScraper(BaseFranchiseScraper):
    """
    `deal_scrape` has failed every scheduled run since 2026-08-11
    (5 straight days as of 2026-08-14, `ReadTimeout` on all 3 retries
    each time) after succeeding daily before that -- a regression, not a
    parser gap. Re-investigated directly: `requests` *and* `curl` both
    hang with 0 bytes received on every mcdonalds.com path tried
    (homepage included, not just `/deals.html`), and curl's trace shows a
    completed TLS handshake followed by the server silently stalling the
    connection after two TLS renegotiations -- the same bot-mitigation
    signature already documented for Panera Bread (`panera_bread.py`),
    just manifesting as a stall instead of a clean 403. `fetch_source`'s
    retry logic (`scrapers/base.py`) already assumes this class of
    failure is transient and retries 3x; it isn't fixing this one, which
    means the earlier note there ("a single ReadTimeout, no site change")
    was wrong about the 2026-08-11/12 incident being one-off. Not
    attempted here: this needs a materially different HTTP client (one
    with a browser-like TLS fingerprint) or a headless-browser fetch,
    same bigger-infrastructure-change category as Whataburger/Burger
    King's client-rendered-shell dead ends, not a same-day parser fix.
    """

    chain_slug = "mcdonalds"
    chain_name = "McDonald's"
    parser = McDonaldsParser()
    sources = (
        SourceDefinition(
            name="deals",
            url="https://www.mcdonalds.com/us/en-us/deals.html",
            notes=(
                "Public deals landing page -- currently stalling all "
                "requests (see class docstring), not just this pipeline's."
            ),
        ),
    )
