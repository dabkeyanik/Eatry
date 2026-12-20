"""
popeyes_menu.py — scrapes the full Popeyes menu, nutrition, and prices.

Menu items + prices: from fastfoodmenuprices.com/popeyes-prices/
  - Category sections detected from single-cell table rows.
  - Combo/meal rows are skipped.
  - Size-variant rows (same name, different size) are deduplicated.
Nutrition: from USDA FoodData Central.
"""

from __future__ import annotations

import re
import unicodedata


from .ffmp import FfmpMenuScraper


PRICES_URL = "https://www.fastfoodmenuprices.com/popeyes-prices/"

_SKIP_ALWAYS = {"meal", "combo", "bundle", "pack", "box"}

_SIZE_PREFIXES = {"small", "medium", "large", "regular", "jumbo"}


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
    if any(w in lower for w in ["sandwich", "po'boy", "poboy"]):
        return "Sandwiches"
    if any(w in lower for w in ["tender", "strip", "nugget"]):
        return "Tenders & Nuggets"
    if any(w in lower for w in ["chicken", "leg", "thigh", "wing", "breast", "piece"]):
        return "Chicken"
    if any(w in lower for w in ["shrimp", "fish", "seafood", "catfish"]):
        return "Seafood"
    if any(w in lower for w in ["biscuit", "rice", "beans", "coleslaw", "fries",
                                  "mashed", "corn", "mac", "side", "gravy"]):
        return "Sides"
    if any(w in lower for w in ["pie", "cookie", "cake", "cinnamon", "beignet", "dessert"]):
        return "Desserts"
    if any(w in lower for w in ["lemonade", "tea", "coffee", "juice", "milk", "water",
                                  "soda", "drink", "beverage", "smoothie"]):
        return "Beverages"
    if "kids" in lower or "kid's" in lower:
        return "Kids Meals"
    if any(w in lower for w in ["sauce", "dipping", "ranch", "bbq", "honey", "buffalo",
                                  "mustard", "blackened"]):
        return "Sauces"
    return "Other"


class PopeyesMenuScraper(FfmpMenuScraper):
    chain_slug = "popeyes"
    chain_name = "Popeyes"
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
