from __future__ import annotations

from foodeals_parser.chains import TacoBellParser

from ..base import BaseFranchiseScraper
from ...models import SourceDefinition


class TacoBellScraper(BaseFranchiseScraper):
    chain_slug = "taco_bell"
    chain_name = "Taco Bell"
    parser = TacoBellParser()
    sources = (
        SourceDefinition(
            name="deals_fallback",
            url="https://www.brandeating.com/p/current-menu-promotions.html",
            notes=(
                "Third-party fast-food promotions blog, dated and updated regularly. "
                "tacobell.com/offers-and-deals was investigated first but its static "
                "HTML carries no priced offers, only a loyalty-signup CTA -- this "
                "fallback should still be treated as lower-trust than an official "
                "source, same tier as JITB's fallback page."
            ),
        ),
    )
