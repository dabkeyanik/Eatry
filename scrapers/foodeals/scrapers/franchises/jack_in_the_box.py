from __future__ import annotations

from foodeals_parser.chains import JackInTheBoxParser

from ..base import BaseFranchiseScraper
from ...models import SourceDefinition


class JackInTheBoxScraper(BaseFranchiseScraper):
    chain_slug = "jack_in_the_box"
    chain_name = "Jack in the Box"
    parser = JackInTheBoxParser()
    sources = (
        SourceDefinition(
            name="deals_fallback",
            url="https://jackinthebox-menuus.com/deals/",
            notes="Third-party fallback deals page; easier to parse than current official surfaces, but should be treated as lower-trust than official sources.",
        ),
    )
