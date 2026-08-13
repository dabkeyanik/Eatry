"""
mcdonalds_menu.py — scrapes the full McDonald's menu, nutrition, and prices.

Menu items + nutrition: from mcdonalds.com + USDA FoodData Central.
Prices: from fastfoodmenuprices.com (US national averages, standalone items only).
  - Main menu prices + breakfast prices fetched from separate pages.
  - Size-prefixed entries ("Medium Coca-Cola") are stored without the prefix.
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

# Minimum similarity ratio (0–1) for fuzzy price matching
_FUZZY_THRESHOLD = 0.72

MENU_URL            = "https://www.mcdonalds.com/us/en-us/full-menu.html"
PRICES_URL          = "https://www.fastfoodmenuprices.com/mcdonalds-prices/"
BREAKFAST_PRICES_URL = "https://www.fastfoodmenuprices.com/mcdonalds-breakfast-mccafe-menu/"

# Words that always indicate a combo/bundle — skip the whole row
_SKIP_ALWAYS = {"meal", "pack", "box", "tote", "strip", "strips"}

# Size words at the START of a name → strip the prefix, keep the item
# ("Medium Coca-Cola" → "Coca-Cola")
_SIZE_PREFIXES = {"small", "medium", "large"}

_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

# Trademark / special characters to strip from item names
_TRADEMARK_RE = re.compile(r"[®™°*^]")

# Keep only a-z, 0-9, and spaces after Unicode normalisation
_NORMALIZE_RE = re.compile(r"[^a-z0-9 ]")


def _normalize(name: str) -> str:
    """
    Lowercase, convert accented chars to ASCII (é→e), strip punctuation,
    collapse spaces — used for price matching on both sides of the lookup.
    """
    s = _TRADEMARK_RE.sub("", name).lower()
    # NFD decomposition + strip combining marks: café → cafe, é → e
    s = unicodedata.normalize("NFD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    # Drop subtitle after colon: "Hamburger: The Classic McDonald's Burger" → "Hamburger"
    s = s.split(":")[0]
    s = s.replace("pc.", "piece").replace("pc ", "piece ")
    s = re.sub(r"\bw/\b", "with", s)
    s = _NORMALIZE_RE.sub("", s)
    return " ".join(s.split())


_FUZZY_STOP_WORDS = {"with", "and", "the", "a", "an", "of", "n", "in", "sauce", "dipping"}


def _fuzzy_price_lookup(normalized_name: str, price_lookup: dict[str, float]) -> float | None:
    """
    Return a price by fuzzy name match if exact match fails.

    A same-words-different-order candidate ("sausage egg mcmuffin" for a query
    of "sausage mcmuffin with egg") is a stronger, unambiguous match than
    difflib's character-sequence closeness, which is order-sensitive and — for
    exactly this "with <ingredient>" shape — was silently preferring "sausage
    mcmuffin" ($2.89, no egg) over "sausage egg mcmuffin" ($6.29, the item the
    name actually describes), because difflib only ever looks at the single
    closest string and reordering costs more edit distance than dropping a
    word entirely. Token-set equality wins outright when exactly one candidate
    has it, before falling back to difflib's closeness ranking.
    """
    query_words = set(normalized_name.split()) - _FUZZY_STOP_WORDS
    if query_words:
        token_set_matches = [
            key for key in price_lookup
            if (set(key.split()) - _FUZZY_STOP_WORDS) == query_words
        ]
        if len(token_set_matches) == 1:
            matched_key = token_set_matches[0]
            log.debug(
                "Token-set match: %r -> %r ($%.2f)",
                normalized_name, matched_key, price_lookup[matched_key],
            )
            return price_lookup[matched_key]

    candidates = list(price_lookup.keys())
    matches = difflib.get_close_matches(normalized_name, candidates, n=1, cutoff=_FUZZY_THRESHOLD)
    if not matches:
        return None

    matched_key = matches[0]

    # Reject matches where no content word overlaps (avoids e.g. "vanilla cone" → "vanilla shake")
    match_words = set(matched_key.split()) - _FUZZY_STOP_WORDS
    if not (query_words & match_words):
        return None

    log.debug("Fuzzy match: %r -> %r ($%.2f)", normalized_name, matched_key, price_lookup[matched_key])
    return price_lookup[matched_key]


def _clean_name(raw: str) -> str:
    """Remove trademark symbols and normalise whitespace."""
    return _TRADEMARK_RE.sub("", raw).strip()


def _infer_category(name: str) -> str:
    """Best-effort category from item name when the page doesn't tell us."""
    lower = name.lower()
    if any(w in lower for w in ["egg", "mcmuffin", "biscuit", "mcgriddles", "bagel",
                                  "hotcakes", "oatmeal", "hash brown", "burrito", "breakfast"]):
        return "Breakfast"
    if any(w in lower for w in ["big mac", "quarter pounder", "mcdouble", "cheeseburger",
                                  "hamburger", "double"]):
        return "Burgers"
    if any(w in lower for w in ["mcnugget", "mccrispy", "filet", "mcchicken", "snack wrap"]):
        return "Chicken & Fish"
    if any(w in lower for w in ["fries", "apple slice", "side salad"]):
        return "Fries & Sides"
    if any(w in lower for w in ["mcflurry", "sundae", "shake", "cone", "pie", "cookie", "frappe"]):
        return "Sweets & Treats"
    if any(w in lower for w in ["coffee", "latte", "cappuccino", "mocha", "americano",
                                  "macchiato", "mccafe"]):
        return "McCafe"
    if any(w in lower for w in ["coca-cola", "sprite", "dr pepper", "fanta", "diet coke",
                                  "hi-c", "frozen", "smoothie", "lemonade", "tea", "juice",
                                  "milk", "water", "chocolate"]):
        return "Beverages"
    if any(w in lower for w in ["sauce", "ketchup", "mustard", "mayo", "honey", "ranch", "bbq"]):
        return "Sauces & Condiments"
    if "happy meal" in lower:
        return "Happy Meal"
    return "Other"


class McDonaldsMenuScraper:
    chain_slug = "mcdonalds"
    chain_name = "McDonald's"

    def fetch_prices(self) -> dict[str, float]:
        """
        Scrape standalone item prices from fastfoodmenuprices.com (main + breakfast pages).
        Returns {normalized_name: price}.

        Size-prefixed entries like "Medium Coca-Cola" are stored as "coca cola" so they
        can match against the plain menu item names. First occurrence wins when a name
        appears at multiple sizes.
        """
        prices: dict[str, float] = {}
        for url in [PRICES_URL, BREAKFAST_PRICES_URL]:
            try:
                self._fetch_price_page(url, prices)
            except requests.RequestException as exc:
                log.warning("Price page %s failed: %s", url, exc)
        log.info("Scraped %d price entries for %s", len(prices), self.chain_name)
        return prices

    def _fetch_price_page(self, url: str, prices: dict[str, float]) -> None:
        resp = requests.get(url, headers={"User-Agent": _USER_AGENT}, timeout=20)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        price_pattern = re.compile(r"\$(\d+\.\d{2})")

        for row in soup.find_all("tr"):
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

            # Skip combo meals and strip/strips items (size variants of nuggets, etc.)
            if word_set & _SKIP_ALWAYS:
                continue

            # Strip a leading size prefix so "Medium Coca-Cola" → "Coca-Cola"
            if words and words[0] in _SIZE_PREFIXES:
                name = " ".join(name.split()[1:])
                if not name:
                    continue

            norm = _normalize(name)
            if norm and norm not in prices:  # first occurrence wins (typically medium/base price)
                prices[norm] = price

    def fetch_menu_items(self) -> list[tuple[str, str]]:
        """
        Fetch the full menu page and return a deduplicated list of (name, category) tuples.
        """
        resp = requests.get(
            MENU_URL,
            headers={"User-Agent": _USER_AGENT, "Accept-Language": "en-US,en;q=0.9"},
            timeout=20,
        )
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        seen: set[str] = set()
        items: list[tuple[str, str]] = []

        for link in soup.find_all("a", href=re.compile(r"/product/")):
            href = link["href"]
            if href in seen:
                continue
            seen.add(href)

            raw_name = link.get_text(strip=True)
            name = _clean_name(raw_name)
            if not name:
                continue

            category = _infer_category(name)
            items.append((name, category))

        log.info("Found %d unique menu items for %s", len(items), self.chain_name)
        return items

    def scrape(self, usda: USDAClient) -> list[MenuItem]:
        """
        Fetch menu items, enrich with nutrition (USDA) and prices (fastfoodmenuprices.com).
        Returns a list of MenuItem objects ready for DB insertion.
        """
        raw_items = self.fetch_menu_items()
        price_lookup = self.fetch_prices()
        results: list[MenuItem] = []
        fetched_at = utc_now_iso()

        for i, (name, category) in enumerate(raw_items, 1):
            log.info("[%d/%d] Fetching nutrition for: %s", i, len(raw_items), name)
            nutrition = usda.get_nutrition(name, brand=self.chain_name)

            # Match price: exact first, then fuzzy fallback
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
