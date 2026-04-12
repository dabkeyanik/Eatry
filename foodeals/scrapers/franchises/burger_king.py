from __future__ import annotations

from ..base import BaseFranchiseScraper
from ...models import DealRecord, SourceDefinition


class BurgerKingScraper(BaseFranchiseScraper):
    chain_slug = "burger_king"
    chain_name = "Burger King"
    sources = (
        SourceDefinition(
            name="royal_perks",
            url="https://campaign.bk.com/royal-perks",
            notes="Burger King rewards and offers landing page.",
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
            class_keywords=["perk", "offer", "deal", "reward"],
            source=source,
            source_url=source_url,
            fetched_at=fetched_at,
            default_channels=["app", "web"],
        )
