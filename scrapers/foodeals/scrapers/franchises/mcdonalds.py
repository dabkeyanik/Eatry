from __future__ import annotations

from foodeals_parser.chains import McDonaldsParser

from ..base import BaseFranchiseScraper
from ...models import SourceDefinition


class McDonaldsScraper(BaseFranchiseScraper):
    chain_slug = "mcdonalds"
    chain_name = "McDonald's"
    parser = McDonaldsParser()
    sources = (
        SourceDefinition(
            name="deals",
            url="https://www.mcdonalds.com/us/en-us/deals.html",
            notes="Public deals landing page.",
        ),
    )
