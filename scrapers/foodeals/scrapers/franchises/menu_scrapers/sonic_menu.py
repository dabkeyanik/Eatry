"""
sonic_menu.py — scrapes the full Sonic Drive-In menu, nutrition, and prices.

Menu items + prices: from fastfoodmenuprices.com/sonic-prices/
  - Category sections detected from single-cell table rows.
  - Combo/meal rows and add-on rows are skipped.
  - Size-variant rows (same name, different size) are deduplicated.
Nutrition: from USDA FoodData Central.
"""

from __future__ import annotations

import re
import unicodedata


from .ffmp import FfmpMenuScraper


PRICES_URL = "https://www.fastfoodmenuprices.com/sonic-prices/"

_SKIP_ALWAYS = {"meal", "combo", "bundle", "pack", "box"}

_SIZE_PREFIXES = {"small", "medium", "large", "value", "regular", "mini", "family"}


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


class SonicMenuScraper(FfmpMenuScraper):
    chain_slug = "sonic"
    chain_name = "Sonic Drive-In"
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
