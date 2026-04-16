"""
hardees_menu.py — scrapes the full Hardee's menu, nutrition, and prices.

Menu items + prices: from fastfoodmenuprices.com/hardees-carls-jr-prices/
  (Hardee's and Carl's Jr. share a page — same CKE Restaurants parent, near-identical menus.)
  - Category sections detected from single-cell table rows.
  - Combo/meal rows and add-on rows are skipped.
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

PRICES_URL = "https://www.fastfoodmenuprices.com/hardees-carls-jr-prices/"

_SKIP_ALWAYS = {"meal", "combo", "bundle", "pack", "box"}

_SIZE_PREFIXES = {"small", "medium", "large", "value", "regular"}

_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

_TRADEMARK_RE = re.compile(r"[®™°*^]")
_NORMALIZE_RE = re.compile(r"[^a-z0-9 ]")
_LIMITED_TIME_RE = re.compile(r"\s*\(limited time\)\s*$", re.IGNORECASE)


def _normalize(name: str) -> str:
    s = _TRADEMARK_RE.sub("", name).lower()
    s = unicodedata.normalize("NFD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.split(":")[0]
    s = s.replace("pc.", "piece").replace("pc ", "piece ")
    s = re.sub(r"\bw/\b", "with", s)
    s = _NORMALIZE_RE.sub("", s)
    return " ".join(s.split())


def _section_key(raw: str) -> str:
    """Normalize a section header, stripping trailing notes appended by the site.

    Note: "Meals" is intentionally excluded from markers — the main burger section
    header on this page is "Meals Combo Includes ...", and stripping at "Meals" first
    would reduce it to an empty string before "Combo" can be stripped.
    """
    s = raw
    for marker in ("Includes", "Include", "Combo", "Choices", "Served", "Choice"):
        s = s.split(marker)[0]
    return _normalize(s)


def _fuzzy_price_lookup(normalized_name: str, price_lookup: dict[str, float]) -> float | None:
    candidates = list(price_lookup.keys())
    matches = difflib.get_close_matches(normalized_name, candidates, n=1, cutoff=_FUZZY_THRESHOLD)
    if not matches:
        return None

    matched_key = matches[0]

    _STOP = {"with", "and", "the", "a", "an", "of", "n", "in", "or", "sauce"}
    query_words = set(normalized_name.split()) - _STOP
    match_words = set(matched_key.split()) - _STOP
    if not (query_words & match_words):
        return None

    log.debug("Fuzzy match: %r -> %r ($%.2f)", normalized_name, matched_key, price_lookup[matched_key])
    return price_lookup[matched_key]


def _clean_name(raw: str) -> str:
    name = _TRADEMARK_RE.sub("", raw).strip()
    name = _LIMITED_TIME_RE.sub("", name).strip()
    return name


def _infer_category(name: str) -> str:
    lower = name.lower()
    if any(w in lower for w in ["thickburger", "cheeseburger", "hamburger", "burger",
                                  "frisco", "monster", "all-natural burger"]):
        return "Burgers"
    if any(w in lower for w in ["chicken", "crispy", "strip", "tender", "hand-breaded",
                                  "spicy chicken", "grilled chicken"]):
        return "Chicken"
    if any(w in lower for w in ["fish", "cod", "seafood"]):
        return "Fish"
    if any(w in lower for w in ["ham", "sandwich"]):
        return "Sandwiches"
    if any(w in lower for w in ["fries", "onion ring", "zucchini", "coleslaw",
                                  "hash round", "apple"]):
        return "Sides"
    if any(w in lower for w in ["shake", "malt", "ice cream", "sundae", "cone",
                                  "cookie dough", "float", "turnover", "pie"]):
        return "Shakes & Desserts"
    if any(w in lower for w in ["coffee", "drink", "tea", "juice", "water",
                                  "soda", "milk", "lemonade"]):
        return "Beverages"
    if any(w in lower for w in ["breakfast", "biscuit", "burrito", "sausage", "egg",
                                  "hash brown", "french toast", "pancake", "sunrise"]):
        return "Breakfast"
    return "Other"


# Keys must match what _section_key() produces from the shared
# fastfoodmenuprices.com/hardees-carls-jr-prices/ page.
# Section headers → _section_key result:
#   "Meals Combo Includes ..."   → "meals"             (main burger section)
#   "Chicken Combo Includes ..." → "chicken"
#   "Value Meals"                → "value meals"       (combo-only, skip)
#   "Sides"                      → "sides"
#   "Desserts"                   → "desserts"
#   "Drinks"                     → "drinks"
#   "Red Burrito Meals ..."      → "red burrito meals" (sub-brand, skip)
#   "$5.55 Big Bag ..."          → long unknown key    (deal bundle, skip)
#   "Breakfast Combos ..."       → "breakfast"
_SECTION_CATEGORY_MAP: dict[str, str | None] = {
    "meals":              "",                 # mixed: burgers, fish, chicken — infer per item
    "chicken":            "Chicken",
    "value meals":        None,               # value meal combos only — skip
    "sides":              "Sides",
    "desserts":           "Shakes & Desserts",
    "drinks":             "",                 # mixed: beverages + shakes — infer per item
    "red burrito meals":  None,               # Red Burrito sub-brand — skip
    "breakfast":          "Breakfast",
}


class HardeesMenuScraper:
    chain_slug = "hardees"
    chain_name = "Hardee's"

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

        skip_section = False

        for row in soup.find_all("tr"):
            tds = row.find_all(["td", "th"])
            if not tds:
                continue

            if len(tds) == 1:
                key = _section_key(tds[0].get_text(" ", strip=True))
                mapped = _SECTION_CATEGORY_MAP.get(key)
                skip_section = (mapped is None)
                continue

            if len(tds) != 3 or skip_section:
                continue

            name_raw = tds[0].get_text(strip=True)
            price_raw = tds[2].get_text(strip=True)

            m = re.search(r"\$(\d+\.\d{2})", price_raw)
            if not m:
                continue
            price = float(m.group(1))
            if price == 0.0:
                continue

            name = _clean_name(name_raw)
            if not name or name.lower() in ("food", "beverages"):
                continue

            if name.lower().startswith("add "):
                continue

            # Catch both "– Combo" (space-separated) and "-Combo" (hyphen-attached)
            if "combo" in name.lower():
                continue

            words = name.lower().split()
            if set(words) & _SKIP_ALWAYS:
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
        skip_section = False

        for row in soup.find_all("tr"):
            tds = row.find_all(["td", "th"])
            if not tds:
                continue

            if len(tds) == 1:
                key = _section_key(tds[0].get_text(" ", strip=True))
                mapped = _SECTION_CATEGORY_MAP.get(key)
                if mapped is None:
                    skip_section = True
                    current_category = ""
                else:
                    skip_section = False
                    current_category = mapped
                continue

            if len(tds) != 3 or skip_section:
                continue

            name_raw = tds[0].get_text(strip=True)
            name = _clean_name(name_raw)
            if not name or name.lower() in ("food", "beverages"):
                continue

            if name.lower().startswith("add "):
                continue

            # Catch both "– Combo" (space-separated) and "-Combo" (hyphen-attached)
            if "combo" in name.lower():
                continue

            if set(name.lower().split()) & _SKIP_ALWAYS:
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
