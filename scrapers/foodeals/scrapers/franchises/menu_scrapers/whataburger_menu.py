"""
whataburger_menu.py — scrapes the full Whataburger menu, nutrition, and prices.

Menu items + prices: from fastfoodmenuprices.com/whataburger-prices/
  - Category sections detected from single-cell table rows.
  - Combo/meal rows and add-on rows are skipped.
  - Size-variant rows (same name, different size) are deduplicated.
Nutrition: from USDA FoodData Central.
"""

from __future__ import annotations

import re
import unicodedata


from .ffmp import FfmpMenuScraper


PRICES_URL = "https://www.fastfoodmenuprices.com/whataburger-prices/"

_SKIP_ALWAYS = {"meal", "combo", "bundle", "pack", "box"}

_SIZE_PREFIXES = {"small", "medium", "large", "value", "regular"}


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


def _clean_name(raw: str) -> str:
    name = _TRADEMARK_RE.sub("", raw).strip()
    name = _LIMITED_TIME_RE.sub("", name).strip()
    return name


def _infer_category(name: str) -> str:
    lower = name.lower()
    if any(w in lower for w in ["salad"]):
        return "Salads"
    if any(w in lower for w in ["whataburger", "burger", "cheeseburger", "hamburger",
                                  "patty melt", "melt", "monterey", "a.1.", "double meat",
                                  "triple meat"]):
        return "Burgers"
    if any(w in lower for w in ["chicken", "whatachick", "crispy", "spicy", "strip",
                                  "bite", "grilled chicken", "honey bbq"]):
        return "Chicken"
    if any(w in lower for w in ["fish", "catch", "whatacatch"]):
        return "Fish"
    if any(w in lower for w in ["fries", "onion ring", "apple slice", "side"]):
        return "Sides"
    if any(w in lower for w in ["shake", "malt", "coffee", "drink", "tea",
                                  "juice", "milk", "soda", "water"]):
        return "Beverages"
    if any(w in lower for w in ["breakfast", "taquito", "biscuit", "pancake",
                                  "platter", "hash brown", "egg", "sausage",
                                  "burrito", "cinnamon roll"]):
        return "Breakfast"
    if any(w in lower for w in ["pie", "cookie", "fruit chew", "churro"]):
        return "Desserts & Snacks"
    return "Other"


class WhataburgerMenuScraper(FfmpMenuScraper):
    chain_slug = "whataburger"
    chain_name = "Whataburger"
    prices_url = PRICES_URL
    skip_words = frozenset(_SKIP_ALWAYS) | {"whatameal"}
    size_prefixes = frozenset(_SIZE_PREFIXES)

    def clean_name(self, raw: str) -> str:
        return _clean_name(raw)

    def normalize(self, name: str) -> str:
        return _normalize(name)

    def infer_category(self, name: str, section: str) -> str:
        category = _infer_category(name)
        return section if category == "Other" and section else category
