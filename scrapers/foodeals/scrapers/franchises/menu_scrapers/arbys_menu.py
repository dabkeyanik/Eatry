"""
arbys_menu.py — scrapes the full Arby's menu, nutrition, and prices.

Menu items + prices: from fastfoodmenuprices.com/arbys-prices/
  - Flat list, no section headers — every real item already states its own
    size/count in the name ("Chicken Tenders 3PC", "Half Pound Roast
    Beef"), so unlike Wendy's/Subway there is no Half/Full-style size
    column to get wrong.
  - "X Meal" and "X Kids Meal" rows are skipped — the a la carte item
    with the same name is what stays.
  - "2 for 7 Everyday Value" names a promo tier, not a specific product
    (which 2 items is unstated), skipped explicitly.
Nutrition: from USDA FoodData Central (a temporary placeholder — real
nutrition comes from Arby's own published PDF, see nutrition/arbys.py,
applied as a separate step after this scrape).
"""

from __future__ import annotations

import re
import unicodedata


from .ffmp import FfmpMenuScraper


PRICES_URL = "https://www.fastfoodmenuprices.com/arbys-prices/"

_SKIP_ALWAYS = {"meal"}
_SKIP_NAMES = {"2 for 7 everyday value"}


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
    if any(w in lower for w in ["roast beef", "beef 'n cheddar", "brisket", "reuben",
                                  "french dip", "gyro"]):
        return "Roast Beef & Beef"
    if any(w in lower for w in ["chicken", "fish", "wagyu", "burger"]):
        return "Sandwiches"
    if "slider" in lower:
        return "Sliders"
    if any(w in lower for w in ["fries", "nugget", "mozzarella", "jalapeno", "jalapeño"]):
        return "Sides"
    if any(w in lower for w in ["cookie", "turnover", "shake"]):
        return "Desserts & Shakes"
    if any(w in lower for w in ["cola", "sprite", "pepper", "root beer", "lemonade", "tea",
                                  "water", "powerade", "mello yello", "fanta", "juice", "milk"]):
        return "Beverages"
    return "Other"


class ArbysMenuScraper(FfmpMenuScraper):
    chain_slug = "arbys"
    chain_name = "Arby's"
    prices_url = PRICES_URL
    skip_words = frozenset(_SKIP_ALWAYS)
    skip_names = frozenset(_SKIP_NAMES)

    def clean_name(self, raw: str) -> str:
        return _clean_name(raw)

    def normalize(self, name: str) -> str:
        return _normalize(name)

    def infer_category(self, name: str, section: str) -> str:
        category = _infer_category(name)
        return section if category == "Other" and section else category
