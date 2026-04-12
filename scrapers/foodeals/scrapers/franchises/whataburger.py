from __future__ import annotations

from ..base import BaseFranchiseScraper
from ...models import DealRecord, SourceDefinition


class WhataburgerScraper(BaseFranchiseScraper):
    chain_slug = "whataburger"
    chain_name = "Whataburger"
    sources = (
        SourceDefinition(
            name="rewards",
            url="https://whataburger.com/rewards",
            notes="Whataburger rewards landing page.",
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
