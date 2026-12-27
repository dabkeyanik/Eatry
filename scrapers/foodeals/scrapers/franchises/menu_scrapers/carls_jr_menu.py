"""
carls_jr_menu.py — scrapes the full Carl's Jr. menu, nutrition, and prices.

Menu items + prices: from fastfoodmenuprices.com/carls-jr-prices/
  - Category sections detected from single-cell table rows.
  - Combo/meal rows and add-on rows are skipped.
  - Size-variant rows (same name, different size) are deduplicated.
Nutrition: from USDA FoodData Central.
"""

from __future__ import annotations

import re
import unicodedata


from .ffmp import FfmpMenuScraper


PRICES_URL = "https://www.fastfoodmenuprices.com/hardees-carls-jr-prices/"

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
    if any(w in lower for w in ["thickburger", "cheeseburger", "hamburger", "burger",
                                  "famous star", "super star", "western bacon", "big carl",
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


class CarlsJrMenuScraper(FfmpMenuScraper):
    chain_slug = "carls_jr"
    chain_name = "Carl's Jr."
    prices_url = PRICES_URL
    # The page is Carl's Jr.'s whole menu: the Hardee's items an older version
    # of it wrote onto Carl's Jr. are retired, not left ranking.
    retire_unlisted = True
    skip_words = frozenset(_SKIP_ALWAYS)
    size_prefixes = frozenset(_SIZE_PREFIXES)

    def clean_name(self, raw: str) -> str:
        return _clean_name(raw)

    def normalize(self, name: str) -> str:
        return _normalize(name)

    def infer_category(self, name: str, section: str) -> str:
        category = _infer_category(name)
        return section if category == "Other" and section else category
