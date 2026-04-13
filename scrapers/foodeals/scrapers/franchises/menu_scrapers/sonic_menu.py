"""
sonic_menu.py — scrapes the full Sonic Drive-In menu, nutrition, and prices.

Menu items + prices: from fastfoodmenuprices.com/sonic-prices/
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

PRICES_URL = "https://www.fastfoodmenuprices.com/sonic-prices/"

_SKIP_ALWAYS = {"meal", "combo", "bundle", "pack", "box"}

_SIZE_PREFIXES = {"small", "medium", "large", "value", "regular", "mini", "family"}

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
    """Normalize a section header, stripping trailing notes appended by the site."""
    s = raw
    for marker in ("Includes", "Include", "Boneless", "Flavors", "Comes",
                   "Meals", " Combo", "Choices", "Served", "Choice"):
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
    if any(w in lower for w in ["hot dog", "coney", "dog", "corn dog"]):
        return "Hot Dogs"
    if any(w in lower for w in ["burger", "cheeseburger", "hamburger", "toaster",
                                  "double", "jr. burger", "jr. deluxe"]):
        return "Burgers"
    if any(w in lower for w in ["chicken", "popcorn chicken", "crispy", "grilled chicken",
                                  "boneless wing", "strip", "wing"]):
        return "Chicken"
    if any(w in lower for w in ["tot", "fries", "onion ring", "mozzarella stick",
                                  "ched r bite", "apple slice", "chili cheese"]):
        return "Sides"
    if any(w in lower for w in ["shake", "blast", "sundae", "float", "slush",
                                  "creamslush", "cone", "waffle cone", "java chiller",
                                  "frozen", "molten", "master blast", "ice cream"]):
        return "Frozen & Shakes"
    if any(w in lower for w in ["limeade", "lemonade", "drink", "water", "juice",
                                  "coffee", "tea", "splash", "ocean water", "energy",
                                  "slushes", "slush"]):
        return "Beverages"
    if any(w in lower for w in ["breakfast", "burrito", "french toast", "cinnasnack",
                                  "toaster", "egg", "sausage", "hash brown"]):
        return "Breakfast"
    return "Other"


# Keys must match what _section_key() produces.
_SECTION_CATEGORY_MAP: dict[str, str | None] = {
    "combos":                   "",          # use _infer_category per item
    "hot dogs":                 "Hot Dogs",
    "chicken":                  "Chicken",
    "sides":                    "Sides",
    "everyday deals":           "",
    "breakfast served all day": "Breakfast",
    "breakfast":                "Breakfast",
    "kids meal":                "Kids Meals",
    "drinks":                   "Beverages",
    "frozen zone":              "Frozen & Shakes",
}


class SonicMenuScraper:
    chain_slug = "sonic"
    chain_name = "Sonic Drive-In"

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
                skip_section = (mapped is None and key not in _SECTION_CATEGORY_MAP)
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
            if not name or name.lower() == "food":
                continue

            # Skip add-on modifier rows
            if name.lower().startswith("add "):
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

        # Deduplicate by normalized name to catch plural/singular variants
        seen_norm: set[str] = set()
        items: list[tuple[str, str]] = []
        current_category = ""
        skip_section = False

        for row in soup.find_all("tr"):
            tds = row.find_all(["td", "th"])
            if not tds:
                continue

            if len(tds) == 1:
                key = _section_key(tds[0].get_text(" ", strip=True))
                if key in _SECTION_CATEGORY_MAP:
                    mapped = _SECTION_CATEGORY_MAP[key]
                    if mapped is None:
                        skip_section = True
                        current_category = ""
                    else:
                        skip_section = False
                        current_category = mapped
                else:
                    # Unknown section — skip it
                    skip_section = True
                    current_category = ""
                continue

            if len(tds) != 3 or skip_section:
                continue

            name_raw = tds[0].get_text(strip=True)
            name = _clean_name(name_raw)
            if not name or name.lower() == "food":
                continue

            if name.lower().startswith("add "):
                continue

            if set(name.lower().split()) & _SKIP_ALWAYS:
                continue

            norm = _normalize(name)
            if norm in seen_norm:
                continue
            seen_norm.add(norm)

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
