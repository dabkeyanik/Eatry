"""
jack_in_the_box_menu.py — scrapes the full Jack in the Box menu, nutrition, and prices.

Menu items + prices: from fastfoodmenuprices.com/jack-in-the-box-prices/
  - Category sections detected from single-cell table rows.
  - Combo, upgrade, add-on, and sub rows are skipped.
  - Size-variant rows (same name, different size) are deduplicated.
Nutrition: from USDA FoodData Central.
"""

from __future__ import annotations

import re
import unicodedata


from .ffmp import FfmpMenuScraper


PRICES_URL = "https://www.fastfoodmenuprices.com/jack-in-the-box-prices/"

_SKIP_ALWAYS = {"meal", "combo", "bundle", "pack", "box"}

_SIZE_PREFIXES = {"small", "medium", "large", "value", "regular"}

# Row-level prefixes that indicate modifiers/upgrades, not standalone items
_SKIP_PREFIXES = ("upgrade", "sub ", "add ")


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
    # Check salad before chicken so "Chicken Club Salad" → Salads, not Chicken
    if any(w in lower for w in ["salad", "turkey", "deli", "grilled sandwich"]):
        return "Salads & Sandwiches"
    if any(w in lower for w in ["burger", "cheeseburger", "hamburger", "jack",
                                  "sourdough", "buttery", "jumbo", "sriracha",
                                  "ultimate", "baconator"]):
        return "Burgers"
    if any(w in lower for w in ["chicken", "crispy", "spicy", "nugget", "strip",
                                  "fajita", "teriyaki", "grilled chicken"]):
        return "Chicken"
    if any(w in lower for w in ["taco", "egg roll", "jalape", "onion ring",
                                  "fries", "curly", "wedge", "nacho", "mozzarella"]):
        return "Sides"
    if any(w in lower for w in ["churro", "cookie", "cheesecake", "cake",
                                  "shake", "smoothie", "frosty"]):
        return "Desserts & Shakes"
    if any(w in lower for w in ["coffee", "tea", "lemonade", "drink", "water",
                                  "milk", "juice", "soda", "fountain",
                                  "coca-cola", "sprite"]):
        return "Beverages"
    if any(w in lower for w in ["breakfast", "egg", "sausage", "bacon", "croissant",
                                  "burrito", "biscuit", "pancake", "platter",
                                  "hash brown"]):
        return "Breakfast"
    return "Other"


class JackInTheBoxMenuScraper(FfmpMenuScraper):
    chain_slug = "jack_in_the_box"
    chain_name = "Jack in the Box"
    prices_url = PRICES_URL
    skip_words = frozenset(_SKIP_ALWAYS)
    size_prefixes = frozenset(_SIZE_PREFIXES)
    skip_prefixes = tuple(_SKIP_PREFIXES)

    def clean_name(self, raw: str) -> str:
        return _clean_name(raw)

    def normalize(self, name: str) -> str:
        return _normalize(name)

    def infer_category(self, name: str, section: str) -> str:
        category = _infer_category(name)
        return section if category == "Other" and section else category
