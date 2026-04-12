from __future__ import annotations

from foodeals_parser.chains import WendysParser

from ..base import BaseFranchiseScraper
from ...models import SourceDefinition


class WendysScraper(BaseFranchiseScraper):
    chain_slug = "wendys"
    chain_name = "Wendy's"
    parser = WendysParser()
    sources = (
        SourceDefinition(
            name="offers_coupons",
            url="https://www.wendys.com/offers-coupons",
            notes="Public Wendy's offers and coupons page.",
        ),
    )
