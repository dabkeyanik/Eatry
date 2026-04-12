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
