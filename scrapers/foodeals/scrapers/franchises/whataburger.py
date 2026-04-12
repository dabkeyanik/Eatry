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
