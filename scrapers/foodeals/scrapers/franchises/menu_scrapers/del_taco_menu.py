"""
del_taco_menu.py — Del Taco's menu and prices from fastfoodmenuprices.com.

The page's own sections ("NEW Featured Items", "NEW Get A Lot Value Menu")
are promotions, not categories, so the category comes from the item name.
"New " is stripped from names so an item keeps one identity when the
promotion ends. Meals, the "Get A Lot Pack", "2 For" mix-and-match and
digital-exclusive deals are bundles and skipped.
"""

from __future__ import annotations

import re

from .ffmp import FfmpMenuScraper

PRICES_URL = "https://www.fastfoodmenuprices.com/del-taco-prices/"

_NEW_RE = re.compile(r"^new\s+", re.I)


def _clean_name(raw: str) -> str:
    name = " ".join(re.sub(r"[®™]", "", raw).replace("–", "-").split())
    return _NEW_RE.sub("", name)


def _infer_category(name: str, section: str) -> str:
    low = name.lower()
    if "shake" in low:
        return "Shakes"
    if re.search(r"\b(coffee|coca|coke|sprite|dr pepper|root beer|lemonade|fanta|tea|water)\b", low):
        return "Beverages"
    if "burrito" in low:
        return "Burritos"
    if "taco" in low and "salad" not in low:
        return "Tacos"
    if any(w in low for w in ("quesadilla", "nachos", "tostada", "salad", "roller", "snacker")):
        return "Quesadillas & Nachos"
    if "cheeseburger" in low or "chicken & fries" in low:
        return "Burgers & Chicken"
    if any(w in low for w in ("fries", "chips", "cup")):
        return "Sides"
    if any(w in low for w in ("churro", "bites")):
        return "Desserts"
    return section or "Other"


class DelTacoMenuScraper(FfmpMenuScraper):
    chain_slug = "del_taco"
    chain_name = "Del Taco"
    prices_url = PRICES_URL
    skip_words = frozenset({"meal", "bundle", "pack", "box", "deal", "mix & match"})
    # Not "value": "Value Bean & Cheese Red Burrito" is a different item from
    # the "½ lb" one, not a size of it.
    size_prefixes = frozenset({"small", "medium", "large", "regular"})

    def clean_name(self, raw: str) -> str:
        return _clean_name(raw)

    def infer_category(self, name: str, section: str) -> str:
        return _infer_category(name, section)
