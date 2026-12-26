"""
subway_menu.py — scrapes the full Subway menu, nutrition, and prices.

Menu items + prices: from fastfoodmenuprices.com/subway-prices/
  - Sandwiches/Breakfast sandwiches come in Footlong/Six Inch rows; Six
    Inch wins even though Footlong appears first in the page, matching
    fastfoodnutrition.org's own "6-..." naming convention for the same
    products (see nutrition/subway.py) — this is the same Half/Full
    preference bug already found and fixed on Wendy's price scraper this
    session (wendys_menu.py), applied here from the start rather than
    left to be rediscovered.
  - "Chopped Salads" share bare names with "All Sandwiches" ("Black
    Forest Ham" is both a sandwich and a salad) — salad rows get a
    " Salad" suffix so they don't silently collide with the sandwich
    price. Every other included section's names are already unique.
  - "Subway Fresh Fit" and "Kids' Meal" are skipped: both are just a
    subset of "All Sandwiches"' own names at different prices, and
    would either silently lose to the already-claimed sandwich price
    (harmless) or, if scraped first, silently overwrite it with a meal-
    deal price (not harmless) — excluded outright rather than relying on
    section order to save it. "Drinks" is skipped like every other
    brand's beverages.
Nutrition: from USDA FoodData Central.
"""

from __future__ import annotations

import difflib
import re
import logging
import unicodedata

import requests
from bs4 import BeautifulSoup

from ....models import MenuItem, utc_now_iso
from ....usda_client import USDAClient
from .ffmp import note_page

log = logging.getLogger(__name__)

_FUZZY_THRESHOLD = 0.72

PRICES_URL = "https://www.fastfoodmenuprices.com/subway-prices/"

# Sections to pull items from
_ITEM_SECTIONS = {
    "all sandwiches", "signature wraps", "breakfast", "chopped salads",
    "subway sliders", "sides", "flatizzas",
}

# Sections to skip entirely — see module docstring
_SKIP_SECTIONS = {"subway fresh fit", "kids meal", "drinks"}

_SKIP_ALWAYS = {"meal", "combo"}

_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

_TRADEMARK_RE = re.compile(r"[®™°*^]")
_NORMALIZE_RE = re.compile(r"[^a-z0-9 ]")


def _normalize(name: str) -> str:
    s = _TRADEMARK_RE.sub("", name).lower()
    s = unicodedata.normalize("NFD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.split(":")[0]
    s = re.sub(r"\bw/\b", "with", s)
    s = _NORMALIZE_RE.sub("", s)
    return " ".join(s.split())


def _fuzzy_price_lookup(normalized_name: str, price_lookup: dict[str, float]) -> float | None:
    candidates = list(price_lookup.keys())
    matches = difflib.get_close_matches(normalized_name, candidates, n=1, cutoff=_FUZZY_THRESHOLD)
    if not matches:
        return None

    matched_key = matches[0]

    _STOP = {"with", "and", "the", "a", "an", "of", "n", "in"}
    query_words = set(normalized_name.split()) - _STOP
    match_words = set(matched_key.split()) - _STOP
    if not (query_words & match_words):
        return None

    log.debug("Fuzzy match: %r -> %r ($%.2f)", normalized_name, matched_key, price_lookup[matched_key])
    return price_lookup[matched_key]


def _clean_name(raw: str) -> str:
    return _TRADEMARK_RE.sub("", raw).strip()


def _section_key(raw: str) -> str:
    return _normalize(raw)


def _infer_category(name: str) -> str:
    lower = name.lower()
    if "salad" in lower:
        return "Salads"
    if "wrap" in lower:
        return "Wraps"
    if "flatizza" in lower:
        return "Flatizzas"
    if "slider" in lower or lower in {"ham and jack", "italian spice",
                                       "little cheesesteak", "little turkey"}:
        return "Sliders"
    if any(w in lower for w in ["cookie", "chips", "apple sauce"]):
        return "Sides"
    if any(w in lower for w in ["egg", "bacon", "sunrise"]):
        return "Breakfast"
    return "Sandwiches"


class SubwayMenuScraper:
    chain_slug = "subway"
    chain_name = "Subway"

    def _iter_item_rows(self, soup):
        """Yield (name, size, price_str, section_key) for included sections."""
        current_section = ""
        in_item_section = False

        for row in soup.find_all("tr"):
            tds = row.find_all(["td", "th"])

            if len(tds) == 1:
                current_section = _section_key(tds[0].get_text(" ", strip=True))
                if current_section in _SKIP_SECTIONS:
                    in_item_section = False
                elif current_section in _ITEM_SECTIONS:
                    in_item_section = True
                else:
                    in_item_section = False
                continue

            if not in_item_section or len(tds) != 3:
                continue

            name = _clean_name(tds[0].get_text(strip=True))
            size = tds[1].get_text(strip=True)
            price_str = tds[2].get_text(strip=True)
            yield name, size, price_str, current_section

    def _final_name(self, name: str, section: str) -> str:
        # Chopped Salads share bare names with All Sandwiches — see docstring.
        if section == "chopped salads" and not name.lower().endswith("salad"):
            return f"{name} Salad"
        return name

    def fetch_prices(self) -> dict[str, float]:
        prices: dict[str, float] = {}
        footlong_only: set[str] = set()
        try:
            resp = requests.get(PRICES_URL, headers={"User-Agent": _USER_AGENT}, timeout=20)
            resp.raise_for_status()
            note_page(PRICES_URL, resp.text)
            soup = BeautifulSoup(resp.text, "html.parser")

            price_pattern = re.compile(r"\$(\d+\.\d{2})")

            for raw_name, size, price_str, section in self._iter_item_rows(soup):
                name = self._final_name(raw_name, section)
                if not name:
                    continue

                word_set = set(name.lower().split())
                if word_set & _SKIP_ALWAYS:
                    continue

                m = price_pattern.search(price_str)
                if not m:
                    continue
                price = float(m.group(1))
                if price == 0.0:
                    continue

                norm = _normalize(name)
                if not norm:
                    continue

                # Footlong appears before Six Inch in the page, but Six
                # Inch is the size of record here (see module docstring)
                # — a later Six Inch row must win over an already-seen
                # Footlong one, never the reverse.
                is_footlong = size.strip().lower() == "footlong"
                if norm not in prices:
                    prices[norm] = price
                    if is_footlong:
                        footlong_only.add(norm)
                elif norm in footlong_only and not is_footlong:
                    prices[norm] = price
                    footlong_only.discard(norm)

        except requests.RequestException as exc:
            log.warning("Price page %s failed: %s", PRICES_URL, exc)

        log.info("Scraped %d price entries for %s", len(prices), self.chain_name)
        return prices

    def fetch_menu_items(self) -> list[tuple[str, str]]:
        resp = requests.get(PRICES_URL, headers={"User-Agent": _USER_AGENT}, timeout=20)
        resp.raise_for_status()
        note_page(PRICES_URL, resp.text)
        soup = BeautifulSoup(resp.text, "html.parser")

        seen: set[str] = set()
        items: list[tuple[str, str]] = []

        for raw_name, _size, _price, section in self._iter_item_rows(soup):
            name = self._final_name(raw_name, section)
            if not name or name.lower() in ("food", "item"):
                continue

            word_set = set(name.lower().split())
            if word_set & _SKIP_ALWAYS:
                continue

            if name in seen:
                continue
            seen.add(name)

            items.append((name, _infer_category(name)))

        log.info("Found %d unique menu items for %s", len(items), self.chain_name)
        return items

    def scrape(self, usda: USDAClient) -> list[MenuItem]:
        raw_items = self.fetch_menu_items()
        price_lookup = self.fetch_prices()
        results: list[MenuItem] = []
        fetched_at = utc_now_iso()

        for i, (name, category) in enumerate(raw_items, 1):
            log.info("[%d/%d] Fetching nutrition for: %s", i, len(raw_items), name)
            nutrition = usda.get_nutrition(name, brand=self.chain_name)

            norm = _normalize(name)
            price = price_lookup.get(norm) or _fuzzy_price_lookup(norm, price_lookup)

            item = MenuItem(
                chain_slug=self.chain_slug,
                chain_name=self.chain_name,
                name=name,
                category=category,
                price=price,
                fetched_at=fetched_at,
            )
            if nutrition:
                item.calories = nutrition["calories"]
                item.protein_g = nutrition["protein_g"]
                item.carbs_g = nutrition["carbs_g"]
                item.fat_g = nutrition["fat_g"]
                item.serving_size_g = nutrition["serving_size_g"]

            results.append(item)

        with_nutrition = sum(1 for r in results if r.calories is not None)
        with_price = sum(1 for r in results if r.price is not None)
        log.info(
            "Enrichment complete: %d/%d nutrition, %d/%d prices",
            with_nutrition, len(results), with_price, len(results),
        )
        return results
