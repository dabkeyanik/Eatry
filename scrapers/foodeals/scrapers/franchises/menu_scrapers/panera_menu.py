"""
panera_menu.py — scrapes the full Panera Bread menu, nutrition, and prices.

Menu items + prices: from fastfoodmenuprices.com/panera-bread-prices/
  - Category sections detected from single-cell table rows.
  - Size-variant rows (Whole/Half) are deduplicated — first occurrence (Whole) wins.
Nutrition: from USDA FoodData Central.
"""

from __future__ import annotations

import re
import unicodedata


from .ffmp import FfmpMenuScraper


PRICES_URL = "https://www.fastfoodmenuprices.com/panera-bread-prices/"

_SKIP_ALWAYS = {"meal", "combo", "bundle", "pack", "box"}

# Panera uses Whole/Half sizing — strip these so names deduplicate cleanly
_SIZE_PREFIXES = {"small", "medium", "large", "regular"}
_SIZE_SUFFIXES = {"whole", "half", "cup", "bowl"}


_TRADEMARK_RE = re.compile(r"[®™°*^]")
_NORMALIZE_RE = re.compile(r"[^a-z0-9 ]")


def _normalize(name: str) -> str:
    s = _TRADEMARK_RE.sub("", name).lower()
    s = unicodedata.normalize("NFD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.split(":")[0]
    s = re.sub(r"\bw/\b", "with", s)
    s = _NORMALIZE_RE.sub("", s)
    return " ".join(s.split())


def _clean_name(raw: str) -> str:
    return _TRADEMARK_RE.sub("", raw).strip()


def _strip_size_suffix(name: str) -> str:
    """Remove trailing Whole/Half/Cup/Bowl so variants deduplicate to one item."""
    words = name.split()
    if words and words[-1].lower() in _SIZE_SUFFIXES:
        return " ".join(words[:-1]).strip()
    return name


def _infer_category(name: str) -> str:
    lower = name.lower()
    if any(w in lower for w in ["sandwich", "panini", "baguette", "ciabatta",
                                  "flatbread", "melt", "grilled cheese"]):
        return "Sandwiches"
    if any(w in lower for w in ["salad"]):
        return "Salads"
    if any(w in lower for w in ["soup", "bisque", "chowder", "chili", "broth"]):
        return "Soups"
    if any(w in lower for w in ["bowl", "grain bowl", "mac", "macaroni"]):
        return "Bowls & Mac"
    if any(w in lower for w in ["bagel", "croissant", "muffin", "scone",
                                  "pastry", "danish", "roll", "bread", "toast",
                                  "egg", "breakfast", "sausage", "bacon"]):
        return "Breakfast & Bakery"
    if any(w in lower for w in ["pizza", "flatbread pizza"]):
        return "Flatbread Pizza"
    if any(w in lower for w in ["cookie", "brownie", "cake", "sweet", "dessert",
                                  "cinnamon", "donut", "bar", "treat"]):
        return "Desserts & Sweets"
    if any(w in lower for w in ["lemonade", "tea", "coffee", "espresso", "latte",
                                  "cappuccino", "mocha", "smoothie", "juice",
                                  "milk", "water", "soda", "beverage", "drink",
                                  "chai", "matcha", "cold brew", "iced"]):
        return "Beverages"
    if any(w in lower for w in ["kids", "child"]):
        return "Kids"
    if any(w in lower for w in ["chip", "apple", "side", "baguette side",
                                  "fruit cup", "yogurt"]):
        return "Sides"
    return "Other"


class PaneraMenuScraper(FfmpMenuScraper):
    chain_slug = "panera"
    chain_name = "Panera Bread"
    prices_url = PRICES_URL
    skip_words = frozenset(_SKIP_ALWAYS) | {"feast"}
    size_prefixes = frozenset(_SIZE_PREFIXES)

    def clean_name(self, raw: str) -> str:
        return _strip_size_suffix(_clean_name(raw))

    def normalize(self, name: str) -> str:
        return _normalize(name)

    def infer_category(self, name: str, section: str) -> str:
        category = _infer_category(name)
        return section if category == "Other" and section else category
