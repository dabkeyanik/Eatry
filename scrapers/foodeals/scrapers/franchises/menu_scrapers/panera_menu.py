"""
panera_menu.py — scrapes the full Panera Bread menu, nutrition, and prices.

Menu items + prices: from fastfoodmenuprices.com/panera-bread-prices/
  - Category sections detected from single-cell table rows.
  - Size-variant rows (Whole/Half) are deduplicated — first occurrence (Whole) wins.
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

PRICES_URL = "https://www.fastfoodmenuprices.com/panera-bread-prices/"

_SKIP_ALWAYS = {"meal", "combo", "bundle", "pack", "box"}

# Panera uses Whole/Half sizing — strip these so names deduplicate cleanly
_SIZE_PREFIXES = {"small", "medium", "large", "regular"}
_SIZE_SUFFIXES = {"whole", "half", "cup", "bowl"}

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


def _strip_size_suffix(name: str) -> str:
    """Remove trailing Whole/Half/Cup/Bowl so variants deduplicate to one item."""
    words = name.split()
    if words and words[-1].lower() in _SIZE_SUFFIXES:
        return " ".join(words[:-1]).strip()
    return name


def _infer_category(name: str) -> str:
    lower = name.lower()
    if any(w in lower for w in ["sandwich", "panini", "baguette", "ciabatta",
                                  "flatbread", "melt", "grilled cheese"]):
        return "Sandwiches"
    if any(w in lower for w in ["salad"]):
        return "Salads"
    if any(w in lower for w in ["soup", "bisque", "chowder", "chili", "broth"]):
        return "Soups"
    if any(w in lower for w in ["bowl", "grain bowl", "mac", "macaroni"]):
        return "Bowls & Mac"
    if any(w in lower for w in ["bagel", "croissant", "muffin", "scone",
                                  "pastry", "danish", "roll", "bread", "toast",
                                  "egg", "breakfast", "sausage", "bacon"]):
        return "Breakfast & Bakery"
    if any(w in lower for w in ["pizza", "flatbread pizza"]):
        return "Flatbread Pizza"
    if any(w in lower for w in ["cookie", "brownie", "cake", "sweet", "dessert",
                                  "cinnamon", "donut", "bar", "treat"]):
        return "Desserts & Sweets"
    if any(w in lower for w in ["lemonade", "tea", "coffee", "espresso", "latte",
                                  "cappuccino", "mocha", "smoothie", "juice",
                                  "milk", "water", "soda", "beverage", "drink",
                                  "chai", "matcha", "cold brew", "iced"]):
        return "Beverages"
    if any(w in lower for w in ["kids", "child"]):
        return "Kids"
    if any(w in lower for w in ["chip", "apple", "side", "baguette side",
                                  "fruit cup", "yogurt"]):
        return "Sides"
    return "Other"


_SECTION_CATEGORY_MAP: dict[str, str] = {
    "signature panini":                 "Sandwiches",
    "premium signature sandwiches":     "Sandwiches",
    "signature sandwiches":             "Sandwiches",
    "classic sandwiches":               "Sandwiches",
    "flatbread sandwiches":             "Sandwiches",
    "signature salads":                 "Salads",
    "classic salads":                   "Salads",
    "salads":                           "Salads",
    "soups":                            "Soups",
    "mac & cheese":                     "Bowls & Mac",
    "grain bowls":                      "Bowls & Mac",
    "bowls":                            "Bowls & Mac",
    "flatbread pizza":                  "Flatbread Pizza",
    "breakfast":                        "Breakfast & Bakery",
    "bakery":                           "Breakfast & Bakery",
    "sweets & treats":                  "Desserts & Sweets",
    "desserts":                         "Desserts & Sweets",
    "beverages":                        "Beverages",
    "hot drinks":                       "Beverages",
    "cold drinks":                      "Beverages",
    "smoothies":                        "Beverages",
    "kids":                             "Kids",
    "kids meals":                       "Kids",
    "sides":                            "Sides",
}


class PaneraMenuScraper:
    chain_slug = "panera"
    chain_name = "Panera Bread"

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
                continue

            if not name:
                continue

            word_set = set(name.lower().split())
            if word_set & _SKIP_ALWAYS:
                continue

            words = name.split()
            if words and words[0].lower() in _SIZE_PREFIXES:
                name = " ".join(words[1:])
                if not name:
                    continue

            # Store Whole price under the base name; skip Half (lower price)
            base_name = _strip_size_suffix(name)
            norm = _normalize(base_name)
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
                section_key = raw_section.strip().lower()
                current_category = _SECTION_CATEGORY_MAP.get(section_key, "")
                continue

            if len(tds) != 3:
                continue

            name_raw = tds[0].get_text(strip=True)
            name = _clean_name(name_raw)
            if not name:
                continue

            if name.lower() in ("food", "item"):
                continue

            word_set = set(name.lower().split())
            if word_set & _SKIP_ALWAYS:
                continue

            # Deduplicate Whole/Half variants — keep only the base name
            base_name = _strip_size_suffix(name)
            if base_name in seen:
                continue
            seen.add(base_name)

            category = current_category if current_category else _infer_category(base_name)
            items.append((base_name, category))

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
