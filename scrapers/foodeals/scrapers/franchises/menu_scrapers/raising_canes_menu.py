"""
raising_canes_menu.py — scrapes the Raising Cane's menu, nutrition, and prices.

Menu items + prices: from fastfoodmenuprices.com/raising-canes-prices/
  - Only the 2-column individual-item section is used.
  - Combos, tailgates, and drinks are skipped.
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

PRICES_URL = "https://www.fastfoodmenuprices.com/raising-canes-prices/"

_SKIP_NAMES = {"food", "item"}
_SKIP_WORDS = {"combo", "tailgate", "finger tailgate"}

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


def _infer_category(name: str) -> str:
    lower = name.lower()
    if "finger" in lower or "chicken" in lower:
        return "Chicken"
    if "sandwich" in lower:
        return "Sandwiches"
    if "fries" in lower or "coleslaw" in lower or "toast" in lower:
        return "Sides"
    if "sauce" in lower:
        return "Sauces"
    return "Other"


class RaisingCanesMenuScraper:
    chain_slug = "raising_canes"
    chain_name = "Raising Cane's"

    def _parse_two_col_items(self, soup) -> list[tuple[str, float]]:
        """Return (name, price) pairs from the 2-column individual-items table."""
        price_pattern = re.compile(r"(\d+\.\d{2})")
        items: list[tuple[str, float]] = []
        in_two_col = False

        for row in soup.find_all("tr"):
            tds = row.find_all(["td", "th"])

            if len(tds) == 2:
                name_raw = _clean_name(tds[0].get_text(strip=True))
                price_raw = tds[1].get_text(strip=True)

                # Header row
                if name_raw.lower() == "food":
                    in_two_col = True
                    continue

                if not in_two_col:
                    continue

                m = price_pattern.search(price_raw)
                if not m:
                    continue
                price = float(m.group(1))
                if price == 0.0:
                    continue

                if name_raw.lower() in _SKIP_NAMES:
                    continue
                lower = name_raw.lower()
                if any(w in lower for w in _SKIP_WORDS):
                    continue

                items.append((name_raw, price))
            else:
                # Leaving the 2-col section
                if in_two_col and tds:
                    in_two_col = False

        return items

    def fetch_prices(self) -> dict[str, float]:
        prices: dict[str, float] = {}
        try:
            resp = requests.get(PRICES_URL, headers={"User-Agent": _USER_AGENT}, timeout=20)
            resp.raise_for_status()
            soup = BeautifulSoup(resp.text, "html.parser")
            for name, price in self._parse_two_col_items(soup):
                norm = _normalize(name)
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

        items: list[tuple[str, str]] = []
        seen: set[str] = set()

        for name, _price in self._parse_two_col_items(soup):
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
