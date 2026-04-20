"""
panda_express_menu.py — scrapes the full Panda Express menu, nutrition, and prices.

Menu items + prices: from fastfoodmenuprices.com/panda-express-prices/
  - Only A La Carte and Appetizers sections are used; combo/plate sections are skipped.
  - Size variants (Small/Medium/Large) are deduplicated — Small price wins.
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

log = logging.getLogger(__name__)

_FUZZY_THRESHOLD = 0.72

PRICES_URL = "https://www.fastfoodmenuprices.com/panda-express-prices/"

# Sections to pull items from — combo/plate sections are excluded
_ITEM_SECTIONS = {"a la carte", "appetizers"}

# Sections to skip entirely
_SKIP_SECTIONS = {"create your plate", "bowl", "kid's meal", "kids meal",
                  "family feast", "drinks"}

_SKIP_ALWAYS = {"meal", "combo", "bundle", "pack", "box", "feast",
                "additional charge", "any 1", "any 2", "any 3"}

_SIZE_PREFIXES = {"small", "medium", "large", "jr"}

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
    """Normalise a section header — strip trailing description text."""
    text = raw.split("Available")[0].split("Guests")[0].split("Serves")[0]
    return _normalize(text)


def _infer_category(name: str) -> str:
    lower = name.lower()
    if any(w in lower for w in ["orange chicken", "kung pao", "mandarin", "sweetfire",
                                  "string bean", "mushroom chicken", "black pepper chicken",
                                  "grilled teriyaki", "honey sesame", "beijing beef",
                                  "broccoli beef", "angus steak", "shanghai",
                                  "teriyaki", "firecracker", "honey walnut shrimp",
                                  "peppercorn shrimp", "samurai", "shrimp", "chicken",
                                  "beef"]):
        return "Entrees"
    if any(w in lower for w in ["chow mein", "fried rice", "steamed rice",
                                  "super greens", "mixed veggies"]):
        return "Sides"
    if any(w in lower for w in ["egg roll", "spring roll", "rangoon", "dumpling",
                                  "wonton", "appetizer"]):
        return "Appetizers"
    if any(w in lower for w in ["cookie", "dessert"]):
        return "Desserts"
    if any(w in lower for w in ["soda", "coke", "pepsi", "drink", "water",
                                  "lemonade", "juice", "tea"]):
        return "Beverages"
    return "Other"


class PandaExpressMenuScraper:
    chain_slug = "panda_express"
    chain_name = "Panda Express"

    def _iter_item_rows(self, soup):
        """
        Yield (name, size, price_str) tuples only from item sections.
        Stops yielding when a skip section is entered.
        """
        in_item_section = False

        for row in soup.find_all("tr"):
            tds = row.find_all(["td", "th"])

            if len(tds) == 1:
                key = _section_key(tds[0].get_text(" ", strip=True))
                if any(key.startswith(s) for s in _SKIP_SECTIONS):
                    in_item_section = False
                elif any(key.startswith(s) for s in _ITEM_SECTIONS):
                    in_item_section = True
                else:
                    in_item_section = False
                continue

            if not in_item_section or len(tds) != 3:
                continue

            name = _clean_name(tds[0].get_text(strip=True))
            size = tds[1].get_text(strip=True).lower()
            price_str = tds[2].get_text(strip=True)
            yield name, size, price_str

    def fetch_prices(self) -> dict[str, float]:
        prices: dict[str, float] = {}
        try:
            resp = requests.get(PRICES_URL, headers={"User-Agent": _USER_AGENT}, timeout=20)
            resp.raise_for_status()
            soup = BeautifulSoup(resp.text, "html.parser")

            price_pattern = re.compile(r"\$(\d+\.\d{2})")

            for name, size, price_str in self._iter_item_rows(soup):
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
                # First occurrence wins (Small comes before Medium/Large)
                if norm and norm not in prices:
                    prices[norm] = price

        except requests.RequestException as exc:
            log.warning("Price page %s failed: %s", PRICES_URL, exc)

        log.info("Scraped %d price entries for %s", len(prices), self.chain_name)
        return prices

    def fetch_menu_items(self) -> list[tuple[str, str]]:
        resp = requests.get(PRICES_URL, headers={"User-Agent": _USER_AGENT}, timeout=20)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        seen: set[str] = set()
        items: list[tuple[str, str]] = []

        for name, _size, _price in self._iter_item_rows(soup):
            if not name:
                continue

            if name.lower() in ("food", "item"):
                continue

            word_set = set(name.lower().split())
            if word_set & _SKIP_ALWAYS:
                continue

            if name in seen:
                continue
            seen.add(name)

            category = _infer_category(name)
            items.append((name, category))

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
