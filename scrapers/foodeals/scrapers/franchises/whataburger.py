"""
Investigated 2026-08-12: a different problem from Carl's Jr./Hardee's, same
result. `/rewards` is an Angular single-page app — the raw HTML `requests`
fetches is just the shell (fonts, `<base href="/">`, no rendered content);
every real offer is injected by client-side JS after load, which this
pipeline never executes. `GenericKeywordParser` has zero text to search, so
it correctly finds nothing. Fixable only with a JS-rendering fetch (a
headless browser) — a materially bigger, separate infrastructure change,
not a parser gap.
"""

from __future__ import annotations

from foodeals_parser.chains import GenericKeywordParser

from ..base import BaseFranchiseScraper
from ...models import SourceDefinition


class WhataburgerScraper(BaseFranchiseScraper):
    chain_slug = "whataburger"
    chain_name = "Whataburger"
    parser = GenericKeywordParser(
        chain_slug=chain_slug,
        chain_name=chain_name,
        class_keywords=["reward", "offer", "deal", "promo"],
        default_channels=["app"],
    )
    sources = (
        SourceDefinition(
            name="rewards",
            url="https://whataburger.com/rewards",
            notes="Whataburger rewards landing page.",
        ),
    )
