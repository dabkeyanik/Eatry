"""
kfc_menu.py — scrapes the full KFC menu, nutrition, and prices.

Menu items + prices: from fastfoodmenuprices.com/kfc-prices/
  - Category sections detected from single-cell table rows.
  - Combo/meal rows are skipped.
  - Size-variant rows (same name, different size) are deduplicated.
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

PRICES_URL = "https://www.fastfoodmenuprices.com/kfc-prices/"

_SKIP_ALWAYS = {"meal", "combo", "bundle", "pack", "box", "bucket"}

_SIZE_PREFIXES = {"small", "medium", "large", "regular"}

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
    s = s.replace("pc.", "piece").replace("pc ", "piece ")
    s = re.sub(r"\bw/\b", "with", s)
    s = _NORMALIZE_RE.sub("", s)
    return " ".join(s.split())


def _fuzzy_price_lookup(normalized_name: str, price_lookup: dict[str, float]) -> float | None:
    candidates = list(price_lookup.keys())
    matches = difflib.get_close_matches(normalized_name, candidates, n=1, cutoff=_FUZZY_THRESHOLD)
    if not matches:
        return None

    matched_key = matches[0]

    _STOP = {"with", "and", "the", "a", "an", "of", "n", "in", "sauce"}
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
    if any(w in lower for w in ["sandwich", "wrap", "twister"]):
        return "Sandwiches & Wraps"
    if any(w in lower for w in ["tender", "strip", "nugget", "popcorn chicken"]):
        return "Tenders & Nuggets"
    if any(w in lower for w in ["chicken", "original recipe", "extra crispy", "wing",
                                  "breast", "thigh", "drumstick", "leg", "piece"]):
        return "Chicken"
    if any(w in lower for w in ["pot pie", "bowl", "famous bowl"]):
        return "Bowls & Pot Pies"
    if any(w in lower for w in ["biscuit", "mashed", "fries", "coleslaw", "corn",
                                  "mac", "green beans", "side", "potato", "gravy"]):
        return "Sides"
    if any(w in lower for w in ["cookie", "pie", "cake", "parfait", "dessert"]):
        return "Desserts"
    if any(w in lower for w in ["lemonade", "tea", "coffee", "juice", "milk", "water",
                                  "soda", "drink", "beverage"]):
        return "Beverages"
    if "kids" in lower or "kid's" in lower:
        return "Kids Meals"
    if any(w in lower for w in ["sauce", "dipping", "ranch", "honey", "bbq", "buffalo",
                                  "mustard"]):
        return "Sauces"
    return "Other"


_SECTION_CATEGORY_MAP: dict[str, str] = {
    "chicken":                  "Chicken",
    "sandwiches":               "Sandwiches & Wraps",
    "sandwiches & wraps":       "Sandwiches & Wraps",
    "tenders":                  "Tenders & Nuggets",
    "tenders & nuggets":        "Tenders & Nuggets",
    "bowls & pot pies":         "Bowls & Pot Pies",
    "famous bowls":             "Bowls & Pot Pies",
    "sides":                    "Sides",
    "desserts":                 "Desserts",
    "beverages":                "Beverages",
    "drinks":                   "Beverages",
    "kids meal":                "Kids Meals",
    "kids meals":               "Kids Meals",
    "sauces":                   "Sauces",
    "value menu":               "",
}


class KFCMenuScraper:
    chain_slug = "kfc"
    chain_name = "KFC"

    def fetch_prices(self) -> dict[str, float]:
        prices: dict[str, float] = {}
        try:
            self._fetch_price_page(PRICES_URL, prices)
        except requests.RequestException as exc:
            log.warning("Price page %s failed: %s", PRICES_URL, exc)
        log.info("Scraped %d price entries for %s", len(prices), self.chain_name)
        return prices

    def _fetch_price_page(self, url: str, prices: dict[str, float]) -> None:
        resp = requests.get(url, headers={"User-Agent": _USER_AGENT}, timeout=20)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        price_pattern = re.compile(r"\$(\d+\.\d{2})")

        for row in soup.find_all("tr"):
            tds = row.find_all(["td", "th"])

            if len(tds) == 3:
                name_raw = tds[0].get_text(strip=True)
                price_raw = tds[2].get_text(strip=True)
                m = price_pattern.search(price_raw)
                if not m:
                    continue
                price = float(m.group(1))
                if price == 0.0:
                    continue
                name = _clean_name(name_raw)
            else:
                text = row.get_text(" ", strip=True)
                m = price_pattern.search(text)
                if not m:
                    continue
                price = float(m.group(1))
                if price == 0.0:
                    continue
                name = text[: text.index("$")].strip()
                name = re.sub(r"\s+\d+ Cal\.?$", "", name).strip()
                name = _clean_name(name)

            if not name:
                continue

            words = name.lower().split()
            word_set = set(words)

            if word_set & _SKIP_ALWAYS:
                continue

            if words and words[0] in _SIZE_PREFIXES:
                name = " ".join(name.split()[1:])
                if not name:
                    continue

            norm = _normalize(name)
            if norm and norm not in prices:
                prices[norm] = price

    def fetch_menu_items(self) -> list[tuple[str, str]]:
        resp = requests.get(PRICES_URL, headers={"User-Agent": _USER_AGENT}, timeout=20)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        seen: set[str] = set()
        items: list[tuple[str, str]] = []
        current_category = ""

        for row in soup.find_all("tr"):
            tds = row.find_all(["td", "th"])
            if not tds:
                continue

            if len(tds) == 1:
                raw_section = tds[0].get_text(" ", strip=True)
                section_key = raw_section.split("Includes")[0].split("Combo")[0].strip().lower()
                current_category = _SECTION_CATEGORY_MAP.get(section_key, "")
                continue

            if len(tds) != 3:
                continue

            name_raw = tds[0].get_text(strip=True)
            name = _clean_name(name_raw)
            if not name:
                continue

            if name.lower() == "food":
                continue

            word_set = set(name.lower().split())
            if word_set & _SKIP_ALWAYS:
                continue

            if name in seen:
                continue
            seen.add(name)

            category = current_category if current_category else _infer_category(name)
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
