from __future__ import annotations

import json
import logging

from foodeals_parser.chains import TacoBellParser

from ..base import BaseFranchiseScraper
from ...models import SourceDefinition

log = logging.getLogger(__name__)

PAGE_URL = "https://www.brandeating.com/p/current-menu-promotions.html"

# brandeating.com is a Blogger site, and Google intermittently answers requests
# from GitHub's runners with a 429 redirect to google.com/sorry (seen on the
# 2026-12-22 deal scrapes). Blogger also serves every static page through its
# JSON feed, whose entry holds the same HTML: the parser finds the same seven
# deals in either. The feed is only tried when the page fetch fails.
FEED_URL = "https://www.brandeating.com/feeds/pages/default?alt=json"
_ANCHOR = 'id="tacobell"'


def page_from_feed(feed_text: str) -> str | None:
    """The promotions page's HTML out of the Blogger pages feed, or None."""
    try:
        entries = json.loads(feed_text).get("feed", {}).get("entry") or []
    except (ValueError, AttributeError):
        return None
    for entry in entries:
        content = (entry.get("content") or {}).get("$t") or ""
        if _ANCHOR in content:
            return f"<html><body>{content}</body></html>"
    return None


class TacoBellScraper(BaseFranchiseScraper):
    chain_slug = "taco_bell"
    chain_name = "Taco Bell"
    parser = TacoBellParser()
    sources = (
        SourceDefinition(
            name="deals_fallback",
            url=PAGE_URL,
            notes=(
                "Third-party fast-food promotions blog, dated and updated regularly. "
                "tacobell.com/offers-and-deals was investigated first but its static "
                "HTML carries no priced offers, only a loyalty-signup CTA -- this "
                "fallback should still be treated as lower-trust than an official "
                "source, same tier as JITB's fallback page."
            ),
        ),
    )

    def fetch_source(self, source: SourceDefinition) -> tuple[str, str, str]:
        try:
            return super().fetch_source(source)
        except RuntimeError as page_error:
            if source.url != PAGE_URL:
                raise
            log.warning("Taco Bell: %s; trying the Blogger feed", page_error)
            feed = SourceDefinition(name=source.name, url=FEED_URL, timeout_seconds=source.timeout_seconds)
            try:
                body, _content_type, _final_url = super().fetch_source(feed)
            except RuntimeError:
                raise page_error
            html = page_from_feed(body)
            if html is None:
                raise RuntimeError(
                    f"Blogger feed for {self.chain_slug} had no Taco Bell section"
                ) from page_error
            return html, "text/html", PAGE_URL
