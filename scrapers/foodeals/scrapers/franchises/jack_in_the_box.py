from __future__ import annotations

from foodeals_parser.chains import GenericKeywordParser

from ..base import BaseFranchiseScraper
from ...models import SourceDefinition


class JackInTheBoxScraper(BaseFranchiseScraper):
    chain_slug = "jack_in_the_box"
    chain_name = "Jack in the Box"
    parser = GenericKeywordParser(
        chain_slug=chain_slug,
        chain_name=chain_name,
        class_keywords=["offer", "deal", "reward", "promo"],
        default_channels=["app"],
    )
    sources = (
        SourceDefinition(
            name="app",
            url="https://www.jackinthebox.com/app",
            notes="App landing page that may expose public offer language.",
        ),
    )
