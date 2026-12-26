"""
mcdonalds_menu.py — scrapes the full McDonald's menu, nutrition, and prices.

Menu items + nutrition: from mcdonalds.com + USDA FoodData Central.
  - mcdonalds.com stalls or 403s plain `requests` at the TLS-fingerprint
    layer (same bot mitigation the deal scraper hit, 2026-08-14), so the
    menu page is fetched through curl_cffi's Chrome impersonation.
Prices: from fastfoodmenuprices.com (US national averages, standalone items only).
  - Main menu prices + breakfast prices fetched from separate pages.
  - Size-prefixed entries ("Medium Coca-Cola") are stored without the prefix.
"""

from __future__ import annotations

import re
import logging
import unicodedata


from bs4 import BeautifulSoup

from .ffmp import FfmpMenuScraper, fuzzy_price_lookup

log = logging.getLogger(__name__)


MENU_URL            = "https://www.mcdonalds.com/us/en-us/full-menu.html"
PRICES_URL          = "https://www.fastfoodmenuprices.com/mcdonalds-prices/"
BREAKFAST_PRICES_URL = "https://www.fastfoodmenuprices.com/mcdonalds-breakfast-mccafe-menu/"

# Words that always indicate a combo/bundle — skip the whole row
_SKIP_ALWAYS = {"meal", "pack", "box", "tote", "strip", "strips"}

# Size words at the START of a name → strip the prefix, keep the item
# ("Medium Coca-Cola" → "Coca-Cola")
_SIZE_PREFIXES = {"small", "medium", "large"}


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


# Kept as a module-level name: tests and older callers import it from here.
_fuzzy_price_lookup = fuzzy_price_lookup


class McDonaldsMenuScraper(FfmpMenuScraper):
    chain_slug = "mcdonalds"
    chain_name = "McDonald's"
    prices_url = PRICES_URL
    extra_price_urls = (BREAKFAST_PRICES_URL,)
    skip_words = frozenset(_SKIP_ALWAYS)
    size_prefixes = frozenset(_SIZE_PREFIXES)

    def clean_name(self, raw: str) -> str:
        return _clean_name(raw)

    def normalize(self, name: str) -> str:
        return _normalize(name)

    def infer_category(self, name: str, section: str) -> str:
        return _infer_category(name)

    def fetch_menu_items(self) -> list[tuple[str, str]]:
        """(name, category) for every /product/ link on the official full menu.

        mcdonalds.com refuses some networks outright (403 from GitHub's
        runners, 2026-12); then the price page's own item list stands in,
        which is the list every other chain uses.
        """
        try:
            items = self._official_menu_items()
        except Exception as exc:  # noqa: BLE001 - any failure: use the price page
            log.warning("mcdonalds.com menu failed (%s); using the price page's item list", exc)
            items = []
        return items or super().fetch_menu_items()

    def _official_menu_items(self) -> list[tuple[str, str]]:
        from curl_cffi import requests as curl_requests

        resp = curl_requests.get(
            MENU_URL,
            impersonate="chrome124",
            headers={"Accept-Language": "en-US,en;q=0.9"},
            timeout=45,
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
            name = _clean_name(link.get_text(strip=True))
            if name:
                items.append((name, _infer_category(name)))

        log.info("Found %d unique menu items for %s", len(items), self.chain_name)
        return items
