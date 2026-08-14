from __future__ import annotations

from foodeals_parser.chains import DominosParser

from ..base import BaseFranchiseScraper
from ...models import SourceDefinition


class DominosScraper(BaseFranchiseScraper):
    chain_slug = "dominos"
    chain_name = "Domino's"
    parser = DominosParser()
    sources = (
        SourceDefinition(
            name="deals_page",
            url="https://www.dominos.com/en/deals",
            notes=(
                "Only checked for the presence of the 'CARRYOUT ANY "
                "1-TOPPING' i18next tile — a canary for the hand-verified "
                "$7.99 Weeklong Carryout deal, not a source the price is "
                "derived from. See DominosParser's docstring."
            ),
        ),
    )
