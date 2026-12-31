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
        # Taco Bell is not scraped daily any more (2026-12-30): its only
        # source was Brand Eating's promotions page, which promos/brandeating.py
        # now reads for 12 chains with a person's review. Two writers of one
        # chain's deals from one page would expire each other's.
        DominosScraper(),
    ]
}


def get_scraper(chain_slug: str) -> BaseFranchiseScraper:
    return SCRAPER_REGISTRY[chain_slug]


def iter_scrapers() -> list[BaseFranchiseScraper]:
    return list(SCRAPER_REGISTRY.values())
