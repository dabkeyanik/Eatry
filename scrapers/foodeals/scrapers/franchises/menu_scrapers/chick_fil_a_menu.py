"""
chick_fil_a_menu.py — scrapes the full Chick-fil-A menu, nutrition, and prices.

Menu items + prices: from fastfoodmenuprices.com/chick-fil-a-prices/
  - Category sections detected from single-cell table rows.
  - Combo/meal rows are skipped.
  - Size-variant rows (same name, different size) are deduplicated.
Nutrition: from USDA FoodData Central.
"""

from __future__ import annotations

import re
import unicodedata


from .ffmp import FfmpMenuScraper


PRICES_URL = "https://www.fastfoodmenuprices.com/chick-fil-a-prices/"

_SKIP_ALWAYS = {"meal", "combo", "bundle", "pack", "box"}

_SIZE_PREFIXES = {"small", "medium", "large", "value", "regular"}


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
    if any(w in lower for w in ["sandwich", "deluxe", "spicy", "grilled", "cool wrap",
                                  "chicken sandwich", "chick-fil-a sandwich"]):
        return "Chicken Sandwiches"
    if any(w in lower for w in ["nugget", "strip", "tender", "popcorn"]):
        return "Nuggets & Strips"
    if any(w in lower for w in ["salad", "superfood"]):
        return "Salads"
    if any(w in lower for w in ["wrap", "burrito"]):
        return "Wraps"
    if any(w in lower for w in ["waffle", "fries", "fruit", "side salad", "side", "mac",
                                  "soup", "coleslaw", "hash brown"]):
        return "Sides"
    if any(w in lower for w in ["milkshake", "shake", "frosted lemonade", "frosted coffee",
                                  "icedream", "sundae", "cookie", "brownie", "pie"]):
        return "Desserts & Shakes"
    if any(w in lower for w in ["lemonade", "tea", "coffee", "juice", "milk", "water",
                                  "soda", "beverage", "drink", "smoothie", "cold brew",
                                  "arnold palmer"]):
        return "Beverages"
    if any(w in lower for w in ["breakfast", "biscuit", "bagel", "egg", "bacon",
                                  "sausage", "muffin", "burrito"]):
        return "Breakfast"
    if "kids" in lower or "kid's" in lower:
        return "Kids Meals"
    if any(w in lower for w in ["sauce", "dipping", "honey", "ranch", "bbq", "mustard",
                                  "buffalo", "sriracha", "polynesian", "garden herb"]):
        return "Sauces"
    return "Other"


class ChickFilAMenuScraper(FfmpMenuScraper):
    chain_slug = "chick_fil_a"
    chain_name = "Chick-fil-A"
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
