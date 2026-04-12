from __future__ import annotations

from ..base import BaseFranchiseScraper
from ...models import DealRecord, SourceDefinition


class CarlsJrScraper(BaseFranchiseScraper):
    chain_slug = "carls_jr"
    chain_name = "Carl's Jr."
    sources = (
        SourceDefinition(
            name="rewards",
            url="https://www.carlsjr.com/myrewards",
            notes="Carl's Jr. My Rewards page.",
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
            class_keywords=["reward", "offer", "deal", "promo"],
            source=source,
            source_url=source_url,
            fetched_at=fetched_at,
            default_channels=["app"],
        )
