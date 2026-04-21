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
            name="offers",
            url="https://www.bk.com/offers",
            notes="Official Burger King offers page; currently client-rendered shell.",
        ),
        SourceDefinition(
            name="offerterms",
            url="https://www.bk.com/offerterms",
            notes="Offer terms page; currently client-rendered shell in non-browser fetches.",
        ),
        SourceDefinition(
            name="terms",
            url="https://www.bk.com/terms",
            notes="General Burger King terms page; currently client-rendered shell in non-browser fetches.",
        ),
        SourceDefinition(
            name="royal_perks",
            url="https://campaign.bk.com/royal-perks",
            notes="Burger King rewards and offers landing page.",
        ),
        SourceDefinition(
            name="my_coupon_gallery",
            url="https://www.burgerking.com.my/offer/coupon",
            notes="Official Burger King Malaysia coupon gallery with coupon image assets and embedded product metadata.",
        ),
    )
