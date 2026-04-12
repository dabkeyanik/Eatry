from __future__ import annotations

from foodeals_parser.chains import BurgerKingParser

from ..base import BaseFranchiseScraper
from ...models import SourceDefinition


class BurgerKingScraper(BaseFranchiseScraper):
    chain_slug = "burger_king"
    chain_name = "Burger King"
    parser = BurgerKingParser()
    sources = (
        SourceDefinition(
            name="royal_perks",
            url="https://campaign.bk.com/royal-perks",
            notes="Burger King rewards and offers landing page.",
        ),
    )
