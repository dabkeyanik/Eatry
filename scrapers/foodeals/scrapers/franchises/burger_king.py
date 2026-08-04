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
        # Removed 2026-08-04: burgerking.com.my is Burger King *Malaysia*. It
        # was the only source here that returned anything, so it looked like
        # the scraper worked — 37 rows, every one a bare coupon code with no
        # item, no price and no nutrition, priced in ringgit for restaurants
        # nobody using this app can visit. `verification.check_deal_source`
        # now rejects non-US domains so this cannot come back by accident.
        #
        # The four US sources above are client-rendered shells that yield
        # nothing to a plain fetch, which is the real state of Burger King
        # deal coverage: zero.
    )
