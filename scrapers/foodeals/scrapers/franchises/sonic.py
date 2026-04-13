from __future__ import annotations

from foodeals_parser.chains import SonicParser

from ..base import BaseFranchiseScraper
from ...models import SourceDefinition


class SonicScraper(BaseFranchiseScraper):
    chain_slug = "sonic"
    chain_name = "Sonic Drive-In"
    parser = SonicParser()
    sources = (
        SourceDefinition(
            name="deals",
            url="https://www.sonicdrivein.com/deals/",
            notes="Official Sonic deals page with structured featured deal content.",
        ),
        SourceDefinition(
            name="deals_tw_dev",
            url="https://tw-dev-dot-sonic-web.appspot.com/deals",
            notes="Legacy Sonic deals page useful as a fallback/reference source.",
        ),
    )
