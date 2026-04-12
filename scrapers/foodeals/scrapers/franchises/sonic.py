from __future__ import annotations

from foodeals_parser.chains import GenericKeywordParser

from ..base import BaseFranchiseScraper
from ...models import SourceDefinition


class SonicScraper(BaseFranchiseScraper):
    chain_slug = "sonic"
    chain_name = "Sonic Drive-In"
    parser = GenericKeywordParser(
        chain_slug=chain_slug,
        chain_name=chain_name,
        class_keywords=["deal", "offer", "reward", "promo"],
        default_channels=["app"],
    )
    sources = (
        SourceDefinition(
            name="deals",
            url="https://www.sonicdrivein.com/app",
            notes="Sonic app page with deals messaging.",
        ),
    )
