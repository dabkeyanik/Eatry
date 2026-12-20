"""
panda_express_menu.py — scrapes the full Panda Express menu, nutrition, and prices.

Menu items + prices: from fastfoodmenuprices.com/panda-express-prices/
  - Only A La Carte and Appetizers sections are used; combo/plate sections are skipped.
  - Size variants (Small/Medium/Large) are deduplicated — Small price wins.
Nutrition: from USDA FoodData Central.
"""

from __future__ import annotations

import re
import unicodedata


from .ffmp import FfmpMenuScraper


PRICES_URL = "https://www.fastfoodmenuprices.com/panda-express-prices/"

# Sections to pull items from — combo/plate sections are excluded
_ITEM_SECTIONS = {"a la carte", "appetizers"}

# Sections to skip entirely
_SKIP_SECTIONS = {"create your plate", "bowl", "kid's meal", "kids meal",
                  "family feast", "drinks"}

_SKIP_ALWAYS = {"meal", "combo", "bundle", "pack", "box", "feast",
                "additional charge", "any 1", "any 2", "any 3"}

_SIZE_PREFIXES = {"small", "medium", "large", "jr"}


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


def _infer_category(name: str) -> str:
    lower = name.lower()
    if any(w in lower for w in ["orange chicken", "kung pao", "mandarin", "sweetfire",
                                  "string bean", "mushroom chicken", "black pepper chicken",
                                  "grilled teriyaki", "honey sesame", "beijing beef",
                                  "broccoli beef", "angus steak", "shanghai",
                                  "teriyaki", "firecracker", "honey walnut shrimp",
                                  "peppercorn shrimp", "samurai", "shrimp", "chicken",
                                  "beef"]):
        return "Entrees"
    if any(w in lower for w in ["chow mein", "fried rice", "steamed rice",
                                  "super greens", "mixed veggies"]):
        return "Sides"
    if any(w in lower for w in ["egg roll", "spring roll", "rangoon", "dumpling",
                                  "wonton", "appetizer"]):
        return "Appetizers"
    if any(w in lower for w in ["cookie", "dessert"]):
        return "Desserts"
    if any(w in lower for w in ["soda", "coke", "pepsi", "drink", "water",
                                  "lemonade", "juice", "tea"]):
        return "Beverages"
    return "Other"


class PandaExpressMenuScraper(FfmpMenuScraper):
    chain_slug = "panda_express"
    chain_name = "Panda Express"
    prices_url = PRICES_URL
    skip_words = frozenset(_SKIP_ALWAYS)
    size_prefixes = frozenset(_SIZE_PREFIXES)

    def skip_section(self, section: str) -> bool:
        # Only a-la-carte entrees/sides and appetizers are single items; every
        # other section (Bowl, Plate, family meals, drinks) is a bundle or not food.
        low = section.lower()
        return not any(low.startswith(s) for s in _ITEM_SECTIONS)

    def clean_name(self, raw: str) -> str:
        return _clean_name(raw)

    def normalize(self, name: str) -> str:
        return _normalize(name)

    def infer_category(self, name: str, section: str) -> str:
        category = _infer_category(name)
        return section if category == "Other" and section else category
