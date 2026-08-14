"""
Re-investigated 2026-08-14 after `check-freshness` flagged 8+ consecutive
zero-deal runs: `SonicParser` still works (it isn't a parser bug), but
`sonicdrivein.com/deals/`'s `__NEXT_DATA__` no longer has a "Featured
Deals" section at all. What's there now is two sections — an untitled
loyalty banner and "Guest Rewards - LWL" — and the latter's four cards
are all `ignImageBlockCard` program-benefits marketing ("Program Benefits
Card 1-4"), not priced offers. The page was redesigned into a pure
loyalty-program pitch; there is currently nothing left to scrape here.
`deals_tw_dev` (the fallback) is an old AngularJS shell with no
server-rendered content, same dead-end shape as Whataburger's `/rewards`.
Left as-is rather than removed, same reasoning as `carls_jr.py`/
`hardees.py`: if Sonic reintroduces a real deals section, this picks it
back up without further changes.
"""

from __future__ import annotations

from foodeals_parser.chains import SonicParser

from ..base import BaseFranchiseScraper
from ...models import SourceDefinition


class SonicScraper(BaseFranchiseScraper):
    chain_slug = "sonic"
    chain_name = "Sonic Drive-In"
    parser = SonicParser()
    sources = (
        SourceDefinition(
            name="deals",
            url="https://www.sonicdrivein.com/deals/",
            notes=(
                "No longer has a 'Featured Deals' section (confirmed "
                "2026-08-14) -- now loyalty-program marketing only. "
                "See module docstring."
            ),
        ),
        SourceDefinition(
            name="deals_tw_dev",
            url="https://tw-dev-dot-sonic-web.appspot.com/deals",
            notes="Legacy AngularJS shell, no server-rendered content.",
        ),
    )
