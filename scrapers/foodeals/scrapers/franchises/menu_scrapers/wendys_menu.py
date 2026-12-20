"""
wendys_menu.py — scrapes the full Wendy's menu, nutrition, and prices.

Menu items + prices: from fastfoodmenuprices.com/wendys-prices/
  - Category sections detected from single-cell table rows.
  - Combo/meal rows and "Upgrade" rows are skipped.
  - Size-variant rows (same name, different size) are deduplicated.
Nutrition: from USDA FoodData Central.
"""

from __future__ import annotations

import re
import unicodedata


from .ffmp import FfmpMenuScraper


PRICES_URL = "https://www.fastfoodmenuprices.com/wendys-prices/"

# Words that always indicate a combo/bundle — skip the whole row
_SKIP_ALWAYS = {"meal", "combo", "bundle", "pack", "box"}

# Size words at the START of a name → strip the prefix, keep the item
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
    if any(w in lower for w in ["baconator", "cheeseburger", "hamburger", "burger",
                                  "double stack", "single", "double", "triple",
                                  "dave's", "son of"]):
        return "Burgers"
    if any(w in lower for w in ["chicken", "spicy chicken", "homestyle", "crispy",
                                  "nugget", "wrap", "asiago", "ultimate chicken grill"]):
        return "Chicken"
    if any(w in lower for w in ["salad", "apple pecan", "asian cashew", "bbq ranch",
                                  "caesar"]):
        return "Salads"
    if any(w in lower for w in ["fries", "potato", "chili", "baked potato",
                                  "onion ring"]):
        return "Sides"
    if any(w in lower for w in ["frosty", "cookie", "bar", "oatmeal bar",
                                  "espresso chip", "sugar cookie", "chocolate chunk"]):
        return "Desserts & Shakes"
    if any(w in lower for w in ["coffee", "tea", "lemonade", "frosty-ccino",
                                  "drink", "water", "milk", "juice", "soda",
                                  "coca-cola", "sprite", "smoothie"]):
        return "Beverages"
    if any(w in lower for w in ["breakfast", "egg", "sausage", "bacon", "biscuit",
                                  "croissant", "oatmeal", "panini"]):
        return "Breakfast"
    return "Other"


class WendysMenuScraper(FfmpMenuScraper):
    chain_slug = "wendys"
    chain_name = "Wendy's"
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
