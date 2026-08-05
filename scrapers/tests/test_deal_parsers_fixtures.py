"""
Fixture tests for the deal-parser layer (roadmap step 3.4).

Each fixture is a real page snapshot a live scrape run actually saved to
`scrapers/data/raw/` (gitignored) on 2026-07-08, copied here and frozen. The
parser runs against it offline, so a chain redesigning its page shows up as
a failure in the live scheduled run (steps 3.1–3.3), not as a red build here
— and a genuine parser regression shows up here even with no network access
at all, which nothing before this step could tell apart.

Two chains, two different parsing strategies, on purpose: Wendy's falls
through CSS card selectors with a JSON-LD fallback; McDonald's is a single
teaser-card selector. Extending this to the other six deal-scraper sources
is copying one of these two shapes and saving a fixture the same way this
one was — `scrapers/data/raw/<chain>/<crawl_id>/` already exists after any
`foodeals scrape` run — not new test infrastructure.
"""

from __future__ import annotations

from pathlib import Path

from foodeals.models import RawSourceDocument
from foodeals_parser.chains.mcdonalds import McDonaldsParser
from foodeals_parser.chains.wendys import WendysParser

FIXTURES = Path(__file__).parent / "fixtures"


def _document(**overrides: object) -> RawSourceDocument:
    defaults: dict[str, object] = dict(
        chain_slug="",
        chain_name="",
        crawl_id="fixture",
        source_name="",
        source_url="",
        content_type="text/html",
        body="",
        fetched_at="2026-07-08T21:36:25+00:00",
    )
    defaults.update(overrides)
    return RawSourceDocument(**defaults)  # type: ignore[arg-type]


class TestWendysOffersPage:
    def test_parses_the_known_offers(self) -> None:
        body = (FIXTURES / "wendys_offers_coupons.html").read_text(encoding="utf-8")
        document = _document(
            chain_slug="wendys",
            chain_name="Wendy's",
            source_name="offers_coupons",
            source_url="https://www.wendys.com/offers-coupons",
            body=body,
        )

        deals = WendysParser().parse_document(document)

        titles = {deal.title for deal in deals}
        assert titles == {
            "$1 off Premium Combo",
            "$3 Off $20+ Purchase",
            "Wendy's Wednesday - Free 6pc Nuggs w/ $5 Purchase",
            "Fryday - Free Any Size Fry w/ $5 Purchase",
        }

    def test_an_empty_page_yields_no_deals_not_an_exception(self) -> None:
        document = _document(
            chain_slug="wendys",
            chain_name="Wendy's",
            source_name="offers_coupons",
            source_url="https://www.wendys.com/offers-coupons",
            body="<html><body>nothing here</body></html>",
        )

        assert WendysParser().parse_document(document) == []


class TestMcDonaldsDealsPage:
    def test_parses_the_known_offers(self) -> None:
        body = (FIXTURES / "mcdonalds_deals.html").read_text(encoding="utf-8")
        document = _document(
            chain_slug="mcdonalds",
            chain_name="McDonald's",
            source_name="deals",
            source_url="https://www.mcdonalds.com/us/en-us/deals.html",
            body=body,
        )

        deals = McDonaldsParser().parse_document(document)

        assert len(deals) == 5
        assert any(deal.title.startswith("Free Snack Wrap") for deal in deals)
        assert any("McValue" in deal.title for deal in deals)

    def test_an_empty_page_yields_no_deals_not_an_exception(self) -> None:
        document = _document(
            chain_slug="mcdonalds",
            chain_name="McDonald's",
            source_name="deals",
            source_url="https://www.mcdonalds.com/us/en-us/deals.html",
            body="<html><body>nothing here</body></html>",
        )

        assert McDonaldsParser().parse_document(document) == []
