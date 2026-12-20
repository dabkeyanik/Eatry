"""
burger_king_menu.py — scrapes the full Burger King menu, nutrition, and prices.

Menu items + categories: from bk.com/menu.
Nutrition: from Nutritionix (USDA-backed brand database).
Prices: from fastfoodmenuprices.com (US national averages, standalone items only).
  - Size-prefixed entries ("Medium Whopper Jr") are stored without the prefix.
"""

from __future__ import annotations

import re
import unicodedata


from .ffmp import FfmpMenuScraper


MENU_URL   = "https://www.bk.com/menu"
PRICES_URL = "https://www.fastfoodmenuprices.com/burger-king-prices/"

# Words that always indicate a combo/bundle — skip the whole row
_SKIP_ALWAYS = {"meal", "combo", "bundle", "pack", "box", "nuggets meal"}

# Size words at the START of a name → strip the prefix, keep the item
_SIZE_PREFIXES = {"small", "medium", "large", "value"}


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
    """Best-effort category from item name when the page category is unavailable."""
    lower = name.lower()
    if any(w in lower for w in ["whopper", "burger", "cheeseburger", "hamburger",
                                  "double", "triple", "steakhouse", "mushroom swiss"]):
        return "Burgers"
    if any(w in lower for w in ["chicken", "crispy", "spicy", "sandwich", "strips",
                                  "nugget", "tender", "ch'king", "original chicken"]):
        return "Chicken"
    if any(w in lower for w in ["fish", "filet"]):
        return "Fish"
    if any(w in lower for w in ["fries", "onion rings", "mozzarella", "mac n cheeto",
                                  "side", "hash brown"]):
        return "Sides"
    if any(w in lower for w in ["milkshake", "shake", "sundae", "soft serve",
                                  "hershey", "oreo", "pie", "cookie", "cinnamon roll",
                                  "cinnamon rolls"]):
        return "Desserts & Shakes"
    if any(w in lower for w in ["coffee", "latte", "iced tea", "orange juice",
                                  "milk", "water", "soda", "coca-cola", "sprite",
                                  "dr pepper", "hi-c", "juice", "slushie", "frozen",
                                  "fountain drink", "icee", "smoothie", "frappe"]):
        return "Beverages"
    if any(w in lower for w in ["breakfast", "croissan", "egg", "sausage",
                                  "bacon", "biscuit", "french toast"]):
        return "Breakfast"
    if any(w in lower for w in ["salad", "apple slices"]):
        return "Salads & Sides"
    if any(w in lower for w in ["sauce", "dipping", "ketchup", "mayo", "ranch", "bbq",
                                  "honey mustard", "buffalo"]):
        return "Sauces & Condiments"
    if "kids" in lower or "king jr" in lower:
        return "Kids Meals"
    return "Other"


class BurgerKingMenuScraper(FfmpMenuScraper):
    chain_slug = "burger_king"
    chain_name = "Burger King"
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
