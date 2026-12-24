"""
daves_hot_chicken_menu.py — Dave's Hot Chicken items and prices from a reviewed file.

The first chain with no price page to scrape: fastfoodmenuprices.com has no
Dave's page, the chain's own menu shows no prices, and ordering is per store
through Olo. So the prices are checked by hand against a published source
and committed as `data/daves_hot_chicken_prices.json`, whose `source` block
names that source, its URL and the date the prices are from. The first
source (2026-12-24) is daves-menu.us's July 2026 price sheet; a menu-board
photo read through the read-photo edge function is the intended next one.

The file's item names are the nutrition PDF's names (see
`nutrition/daves_hot_chicken.py`), so nutrition links by exact name. Items
whose price is null are not stored: an item is only worth a row once it can
rank.

Prices are written with the date in the file, not today's, and the writer
skips an identical observation it already has, so the weekly run neither
duplicates them nor makes an old board look freshly checked.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

from ....models import MenuItem, utc_now_iso

log = logging.getLogger(__name__)

PRICES_FILE = Path(__file__).resolve().parent / "data" / "daves_hot_chicken_prices.json"
#: Recorded as each observation's price_source_url when the file's source has
#: no URL of its own (a photo): the reviewed file, where it is written down.
PRICES_URL = (
    "https://github.com/dabkeyanik/Eatry/blob/main/scrapers/foodeals/scrapers/"
    "franchises/menu_scrapers/data/daves_hot_chicken_prices.json"
)


def load_price_list(path: Path = PRICES_FILE) -> dict:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def source_label(source: dict) -> str | None:
    """What price_source_name records: the source's name, and the store if any."""
    if not source.get("observed_on"):
        return None
    name = source.get("name") or "menu board photo"
    store = source.get("store")
    return f"{name}, {store}" if store else name


def items_from_price_list(doc: dict, chain_slug: str, chain_name: str) -> list[MenuItem]:
    source = doc.get("source") or {}
    if not source.get("observed_on"):
        log.warning("%s price list has no observed_on date; nothing stored", chain_name)
        return []
    fetched_at = utc_now_iso()
    items: list[MenuItem] = []
    seen: set[str] = set()
    for row in doc.get("items", []):
        name = (row.get("name") or "").strip()
        price = row.get("price")
        if not name or price is None or name.lower() in seen:
            continue
        price = float(price)
        if not 0 < price < 100:
            raise ValueError(f"{chain_name}: implausible price {price} for {name!r}")
        seen.add(name.lower())
        items.append(
            MenuItem(
                chain_slug=chain_slug,
                chain_name=chain_name,
                name=name,
                category=row.get("category") or "Other",
                description=row.get("board_name") or "",
                price=round(price, 2),
                fetched_at=fetched_at,
            )
        )
    return items


class DavesHotChickenMenuScraper:
    chain_slug = "daves_hot_chicken"
    chain_name = "Dave's Hot Chicken"

    def __init__(self, path: Path = PRICES_FILE) -> None:
        self.doc = load_price_list(path)
        source = self.doc.get("source") or {}
        #: Passed to DBWriter.write_menu_items by `cli menu`.
        self.price_source_name = source_label(source)
        self.price_source_url = source.get("url") or PRICES_URL
        self.observed_at = source.get("observed_on")

    def scrape(self, usda=None) -> list[MenuItem]:
        # No USDA fallback: USDA has no Dave's items, and the chain's own PDF
        # supplies the nutrition in the step after this one.
        items = items_from_price_list(self.doc, self.chain_slug, self.chain_name)
        log.info("%s: %d priced items from %s", self.chain_name, len(items), PRICES_FILE.name)
        return items
