from __future__ import annotations

from ..base import BaseFranchiseScraper
from ...models import DealRecord, SourceDefinition


class SonicScraper(BaseFranchiseScraper):
    chain_slug = "sonic"
    chain_name = "Sonic Drive-In"
    sources = (
        SourceDefinition(
            name="deals",
            url="https://www.sonicdrivein.com/app",
            notes="Sonic app page with deals messaging.",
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
            class_keywords=["deal", "offer", "reward", "promo"],
            source=source,
            source_url=source_url,
            fetched_at=fetched_at,
            default_channels=["app"],
        )
