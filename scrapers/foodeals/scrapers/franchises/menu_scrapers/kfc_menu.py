"""
kfc_menu.py — scrapes the full KFC menu, nutrition, and prices.

Menu items + prices: from fastfoodmenuprices.com/kfc-prices/
  - Category sections detected from single-cell table rows.
  - Combo/meal rows are skipped.
  - Size-variant rows (same name, different size) are deduplicated.
Nutrition: from USDA FoodData Central.
"""

from __future__ import annotations

import re
import unicodedata


from .ffmp import FfmpMenuScraper


PRICES_URL = "https://www.fastfoodmenuprices.com/kfc-prices/"

_SKIP_ALWAYS = {"meal", "combo", "bundle", "pack", "box", "bucket"}

_SIZE_PREFIXES = {"small", "medium", "large", "regular"}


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


class KFCMenuScraper(FfmpMenuScraper):
    chain_slug = "kfc"
    chain_name = "KFC"
    prices_url = PRICES_URL
    skip_words = frozenset(_SKIP_ALWAYS)
    size_prefixes = frozenset(_SIZE_PREFIXES)

    def clean_name(self, raw: str) -> str:
        return _clean_name(raw)

    def normalize(self, name: str) -> str:
        return _normalize(name)

    def infer_category(self, name: str, section: str) -> str:
        category = _infer_category(name)
        return section if category == "Other" and section else category
