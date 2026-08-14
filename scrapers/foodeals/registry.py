from __future__ import annotations

from .scrapers.base import BaseFranchiseScraper
from .scrapers.franchises import (
    BurgerKingScraper,
    CarlsJrScraper,
    DominosScraper,
    HardeesScraper,
    JackInTheBoxScraper,
    McDonaldsScraper,
    SonicScraper,
    TacoBellScraper,
    WendysScraper,
    WhataburgerScraper,
)


SCRAPER_REGISTRY: dict[str, BaseFranchiseScraper] = {
    scraper.chain_slug: scraper
    for scraper in [
        McDonaldsScraper(),
        BurgerKingScraper(),
        WendysScraper(),
        JackInTheBoxScraper(),
        CarlsJrScraper(),
        HardeesScraper(),
        SonicScraper(),
        WhataburgerScraper(),
        TacoBellScraper(),
        DominosScraper(),
    ]
}


def get_scraper(chain_slug: str) -> BaseFranchiseScraper:
    return SCRAPER_REGISTRY[chain_slug]


def iter_scrapers() -> list[BaseFranchiseScraper]:
    return list(SCRAPER_REGISTRY.values())
