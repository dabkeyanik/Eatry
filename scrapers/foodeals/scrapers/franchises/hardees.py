from __future__ import annotations

from foodeals_parser.chains import GenericKeywordParser

from ..base import BaseFranchiseScraper
from ...models import SourceDefinition


class HardeesScraper(BaseFranchiseScraper):
    chain_slug = "hardees"
    chain_name = "Hardee's"
    parser = GenericKeywordParser(
        chain_slug=chain_slug,
        chain_name=chain_name,
        class_keywords=["reward", "offer", "deal", "promo"],
        default_channels=["app"],
    )
    sources = (
        SourceDefinition(
            name="my_rewards",
            url="https://www.hardees.com/myrewards",
            notes="Hardee's My Rewards page.",
        ),
    )
