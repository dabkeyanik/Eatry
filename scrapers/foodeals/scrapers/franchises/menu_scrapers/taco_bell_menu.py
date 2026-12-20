"""
taco_bell_menu.py — scrapes the full Taco Bell menu, nutrition, and prices.

Menu items + prices: from fastfoodmenuprices.com/taco-bell-prices/
  - Category sections detected from single-cell table rows.
  - Combo/meal rows are skipped.
  - Size-variant rows (same name, different size) are deduplicated.
Nutrition: from USDA FoodData Central.
"""

from __future__ import annotations

import re
import unicodedata


from .ffmp import FfmpMenuScraper


PRICES_URL = "https://www.fastfoodmenuprices.com/taco-bell-prices/"

_SKIP_ALWAYS = {"meal", "combo", "bundle", "pack", "box", "cravings box", "cravings deal"}

_SIZE_PREFIXES = {"small", "medium", "large", "regular", "mini"}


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
    if any(w in lower for w in ["taco", "chalupa", "gordita", "tostada", "dorito"]):
        return "Tacos"
    if any(w in lower for w in ["burrito", "quesarito", "mexican pizza"]):
        return "Burritos"
    if any(w in lower for w in ["quesadilla"]):
        return "Quesadillas"
    if any(w in lower for w in ["nachos", "nacho"]):
        return "Nachos"
    if any(w in lower for w in ["bowl", "power bowl"]):
        return "Bowls"
    if any(w in lower for w in ["crunchwrap"]):
        return "Crunchwraps"
    if any(w in lower for w in ["fries", "chips", "guacamole", "pico", "beans", "rice",
                                  "side", "cinnamon twist"]):
        return "Sides"
    if any(w in lower for w in ["cinnabon", "churro", "donut", "cookie", "dessert",
                                  "empanada", "caramel"]):
        return "Desserts"
    if any(w in lower for w in ["freeze", "slushie", "mountain dew", "baja blast",
                                  "coffee", "juice", "milk", "water", "soda", "drink",
                                  "beverage", "tea", "lemonade", "smoothie"]):
        return "Beverages"
    if any(w in lower for w in ["breakfast", "waffle", "egg", "bacon", "sausage", "hash brown"]):
        return "Breakfast"
    if "kids" in lower or "kid's" in lower:
        return "Kids Meals"
    if any(w in lower for w in ["sauce", "dipper", "dipping", "ranch", "chipotle", "salsa",
                                  "sour cream", "jalapeno"]):
        return "Sauces & Extras"
    return "Other"


class TacoBellMenuScraper(FfmpMenuScraper):
    chain_slug = "taco_bell"
    chain_name = "Taco Bell"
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
