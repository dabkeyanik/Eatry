"""
Investigated 2026-08-12: `myrewards` is a loyalty-program marketing page,
not a current-deals listing. Its only dollar/"free" mentions are generic
program copy ("free food faster", "FREE WELCOME ITEM FOR NEW MEMBERS") —
no specific, currently-active, priced offer ever appears in the raw HTML,
so `GenericKeywordParser` reliably (and correctly) finds nothing to parse.
Carl's Jr.'s real deals live inside its mobile app, which has no public
web equivalent. Same root cause and same conclusion as Hardee's (both CKE
brands, near-identical page template) — left scraping this page rather
than removed, in case that ever changes, but don't expect real deals from
it without an app-side source this pipeline doesn't have.
"""

from __future__ import annotations

from foodeals_parser.chains import GenericKeywordParser

from ..base import BaseFranchiseScraper
from ...models import SourceDefinition


class CarlsJrScraper(BaseFranchiseScraper):
    chain_slug = "carls_jr"
    chain_name = "Carl's Jr."
    parser = GenericKeywordParser(
        chain_slug=chain_slug,
        chain_name=chain_name,
        class_keywords=["reward", "offer", "deal", "promo"],
        default_channels=["app"],
    )
    sources = (
        SourceDefinition(
            name="rewards",
            url="https://www.carlsjr.com/myrewards",
            notes="Carl's Jr. My Rewards page.",
        ),
    )
