from __future__ import annotations

from ..base import BaseFranchiseScraper
from ...models import DealRecord, SourceDefinition


class JackInTheBoxScraper(BaseFranchiseScraper):
    chain_slug = "jack_in_the_box"
    chain_name = "Jack in the Box"
    sources = (
        SourceDefinition(
            name="app",
            url="https://www.jackinthebox.com/app",
            notes="App landing page that may expose public offer language.",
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
            class_keywords=["offer", "deal", "reward", "promo"],
            source=source,
            source_url=source_url,
            fetched_at=fetched_at,
            default_channels=["app"],
        )
