from __future__ import annotations

from ..base import BaseFranchiseScraper
from ...models import DealRecord, SourceDefinition


class McDonaldsScraper(BaseFranchiseScraper):
    chain_slug = "mcdonalds"
    chain_name = "McDonald's"
    sources = (
        SourceDefinition(
            name="deals",
            url="https://www.mcdonalds.com/us/en-us/deals.html",
            notes="Public deals landing page.",
        ),
    )

    def parse_source(
        self,
        *,
        source: SourceDefinition,
        body: str,
        source_url: str,
        fetched_at: str,
    ) -> list[DealRecord]:
        soup = self.make_soup(body)
        return self.extract_keyword_cards(
            soup=soup,
            class_keywords=["promo", "teaser", "deal", "offer", "value"],
            source=source,
            source_url=source_url,
            fetched_at=fetched_at,
            default_channels=["app"],
        )
