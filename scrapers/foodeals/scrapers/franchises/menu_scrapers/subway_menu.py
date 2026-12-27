"""
subway_menu.py — Subway's menu and prices from fastfoodmenuprices.com.

Rebuilt 2026-12-26 for the page's current layout (`ffmp.fetch_rows`). The old
layout had a Footlong/Six Inch size column; the current one has none, and
mixes both sizes. What still tells them apart is the section:

- **"6" Deli Faves"** are six-inch by their own heading (Cold Cut Combo, Ham &
  Salami, B.L.T., Spicy Pepperoni at $4.85). The same four names appear again
  under "Sandwiches" at $11-13, which is a footlong: that row is dropped.
- **"Sandwiches"** is otherwise six-inch ($6.59-9.95). A "Sandwiches" price
  above `FOOTLONG_FLOOR` that the Deli Faves rule didn't catch is dropped too,
  with a warning, rather than paired with six-inch nutrition (which would
  double its protein per dollar).
- **"Salads"**, **"Protein Bowls"**, **"Protein Pockets"** and **"Wraps"**
  reuse the sandwich names, so their rows get " Salad", " Protein Bowl",
  " Protein Pocket" or " Wrap" added.
- "combo" is not a bundle word here: Cold Cut Combo is a sandwich.
- "Meal of the Day", "Snacks & Sides" (chips) and "Drinks" are left out.

Six-inch is the size of record because the nutrition is six-inch (see
`nutrition/subway.py`).

`retire_unlisted`: the page is Subway's whole menu, so an item it stops
listing (the Flatizzas, the Subway Sliders) is retired instead of ranking on a
years-old price.
"""

from __future__ import annotations

import logging

from .ffmp import FfmpMenuScraper, FfmpRow, fetch_rows

log = logging.getLogger(__name__)

PRICES_URL = "https://www.fastfoodmenuprices.com/subway-prices/"

#: A "Sandwiches" row priced above this is a footlong (six-inch tops out
#: near $10 on the page; footlongs start near $11.50).
FOOTLONG_FLOOR = 11.0

DELI_FAVES = '6" deli faves'

#: Lowercase section heading -> (category, suffix added to the row's name).
SECTIONS: dict[str, tuple[str, str]] = {
    DELI_FAVES: ("Sandwiches", ""),
    "sandwiches": ("Sandwiches", ""),
    "fresh fit": ("Sandwiches", ""),
    "protein pockets": ("Protein Pockets", " Protein Pocket"),
    "breakfast": ("Breakfast", ""),
    "wraps": ("Wraps", " Wrap"),
    "salads": ("Salads", " Salad"),
    "protein bowls": ("Protein Bowls", " Protein Bowl"),
    "dessert": ("Desserts", ""),
}


def _section(row: FfmpRow) -> str:
    return " ".join(row.section.replace("\u201d", '"').replace("\u2033", '"').lower().split())


def priced_items(rows: list[FfmpRow]) -> list[tuple[str, str, float]]:
    """(name, category, six-inch-or-single price) for every row kept."""
    deli_faves = {r.name.strip().lower() for r in rows if _section(r) == DELI_FAVES}
    out: list[tuple[str, str, float]] = []
    seen: set[str] = set()
    for row in rows:
        section = _section(row)
        if section not in SECTIONS:
            continue
        category, suffix = SECTIONS[section]
        name = row.name.strip()
        if section == "sandwiches":
            if name.lower() in deli_faves:
                continue  # the footlong; its six-inch is under 6" Deli Faves
            if row.price > FOOTLONG_FLOOR:
                log.warning("Subway: %s at $%.2f looks like a footlong; skipped", name, row.price)
                continue
        if suffix and not name.lower().endswith(suffix.strip().lower()):
            name += suffix
        if name.lower() in seen:
            continue
        seen.add(name.lower())
        out.append((name, category, row.price))
    return out


class SubwayMenuScraper(FfmpMenuScraper):
    chain_slug = "subway"
    chain_name = "Subway"
    prices_url = PRICES_URL
    retire_unlisted = True
    skip_words = frozenset({"meal", "bundle", "pack", "box"})

    def _priced(self) -> list[tuple[str, str, float]]:
        if not hasattr(self, "_cache"):
            self._cache = [
                (n, c, p) for n, c, p in priced_items(fetch_rows(self.prices_url))
                if not self.skip_name(n)
            ]
        return self._cache

    def fetch_menu_items(self) -> list[tuple[str, str]]:
        items = [(name, category) for name, category, _price in self._priced()]
        log.info("Found %d unique menu items for %s", len(items), self.chain_name)
        return items

    def fetch_prices(self) -> dict[str, float]:
        return {self.normalize(name): price for name, _category, price in self._priced()}

    def lookup_price(self, name: str, prices: dict[str, float]) -> float | None:
        # Exact only: a fuzzy match could pair "Meatball" with "Meatball Pepperoni".
        return prices.get(self.normalize(name))
