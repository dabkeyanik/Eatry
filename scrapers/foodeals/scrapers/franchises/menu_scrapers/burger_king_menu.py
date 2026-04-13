"""
burger_king_menu.py — scrapes the full Burger King menu, nutrition, and prices.

Menu items + categories: from bk.com/menu.
Nutrition: from Nutritionix (USDA-backed brand database).
Prices: from fastfoodmenuprices.com (US national averages, standalone items only).
  - Size-prefixed entries ("Medium Whopper Jr") are stored without the prefix.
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

MENU_URL   = "https://www.bk.com/menu"
PRICES_URL = "https://www.fastfoodmenuprices.com/burger-king-prices/"

# Words that always indicate a combo/bundle — skip the whole row
_SKIP_ALWAYS = {"meal", "combo", "bundle", "pack", "box", "nuggets meal"}

# Size words at the START of a name → strip the prefix, keep the item
_SIZE_PREFIXES = {"small", "medium", "large", "value"}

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

    _STOP = {"with", "and", "the", "a", "an", "of", "n", "in", "sauce", "dipping"}
    query_words = set(normalized_name.split()) - _STOP
    match_words = set(matched_key.split()) - _STOP
    if not (query_words & match_words):
        return None

    log.debug("Fuzzy match: %r -> %r ($%.2f)", normalized_name, matched_key, price_lookup[matched_key])
    return price_lookup[matched_key]


def _clean_name(raw: str) -> str:
    return _TRADEMARK_RE.sub("", raw).strip()


def _infer_category(name: str) -> str:
    """Best-effort category from item name when the page category is unavailable."""
    lower = name.lower()
    if any(w in lower for w in ["whopper", "burger", "cheeseburger", "hamburger",
                                  "double", "triple", "steakhouse", "mushroom swiss"]):
        return "Burgers"
    if any(w in lower for w in ["chicken", "crispy", "spicy", "sandwich", "strips",
                                  "nugget", "tender", "ch'king", "original chicken"]):
        return "Chicken"
    if any(w in lower for w in ["fish", "filet"]):
        return "Fish"
    if any(w in lower for w in ["fries", "onion rings", "mozzarella", "mac n cheeto",
                                  "side", "hash brown"]):
        return "Sides"
    if any(w in lower for w in ["milkshake", "shake", "sundae", "soft serve",
                                  "hershey", "oreo", "pie"]):
        return "Desserts & Shakes"
    if any(w in lower for w in ["coffee", "latte", "iced tea", "orange juice",
                                  "milk", "water", "soda", "coca-cola", "sprite",
                                  "dr pepper", "hi-c", "juice", "slushie", "frozen"]):
        return "Beverages"
    if any(w in lower for w in ["breakfast", "croissan", "egg", "sausage",
                                  "bacon", "biscuit", "french toast"]):
        return "Breakfast"
    if any(w in lower for w in ["salad", "apple slices"]):
        return "Salads & Sides"
    if any(w in lower for w in ["sauce", "dipping", "ketchup", "mayo", "ranch", "bbq",
                                  "honey mustard", "buffalo"]):
        return "Sauces & Condiments"
    if "kids" in lower or "king jr" in lower:
        return "Kids Meals"
    return "Other"


class BurgerKingMenuScraper:
    chain_slug = "burger_king"
    chain_name = "Burger King"

    def fetch_prices(self) -> dict[str, float]:
        """
        Scrape standalone item prices from fastfoodmenuprices.com.
        Returns {normalized_name: price}.
        """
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
        """
        Fetch the BK menu page and return a deduplicated list of (name, category) tuples.

        bk.com/menu renders categories as section headings and items as cards beneath them.
        We walk the DOM looking for category headers then item names below each.
        Falls back to _infer_category when the DOM structure doesn't yield a category.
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

        # Strategy 1: category sections — BK groups items under labelled sections
        # The page typically uses <h2> or <h3> headings for categories and
        # nested <a> or <div> tags for item names.
        current_category = ""
        for tag in soup.find_all(["h2", "h3", "h4", "a", "div"]):
            tag_text = tag.get_text(strip=True)
            if not tag_text:
                continue

            # Detect category headings (short, no price, common BK category words)
            if tag.name in ("h2", "h3", "h4"):
                candidate = _clean_name(tag_text)
                if candidate:
                    current_category = candidate
                continue

            # Detect product links
            if tag.name == "a":
                href = tag.get("href", "")
                if "/food/" in href or "/menu/" in href:
                    name = _clean_name(tag_text)
                    if name and name not in seen:
                        seen.add(name)
                        category = current_category if current_category else _infer_category(name)
                        items.append((name, category))

        # Strategy 2: fallback — grab all product links regardless of nesting
        if not items:
            log.warning("Strategy 1 found no items — falling back to link scan")
            for a in soup.find_all("a", href=re.compile(r"/(food|menu|product)/")):
                name = _clean_name(a.get_text(strip=True))
                if name and name not in seen:
                    seen.add(name)
                    items.append((name, _infer_category(name)))

        log.info("Found %d unique menu items for %s", len(items), self.chain_name)
        return items

    def scrape(self, usda: USDAClient) -> list[MenuItem]:
        """
        Fetch menu items, enrich with nutrition (Nutritionix) and prices.
        Returns a list of MenuItem objects ready for DB insertion.
        """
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
