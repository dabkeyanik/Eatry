"""
el_pollo_loco_menu.py — El Pollo Loco's menu and prices from fastfoodmenuprices.com.

Chicken by the piece is only listed inside meals and family packs, which
the shared section rules skip as bundles. Dressings, sauces and add-ons
(guacamole, sour cream, a pack of tortillas) are condiments, not items.
"""

from __future__ import annotations

import re

from .ffmp import FfmpMenuScraper

PRICES_URL = "https://www.fastfoodmenuprices.com/el-pollo-loco-prices/"


def _clean_name(raw: str) -> str:
    return " ".join(re.sub(r"[®™]", "", raw).split())


def _infer_category(name: str, section: str) -> str:
    low = name.lower()
    if "bowl" in low:
        return "Bowls"
    if "burrito" in low:
        return "Burritos"
    if "taco" in low:
        return "Tacos"
    if any(w in low for w in ("tostada", "salad")):
        return "Tostadas & Salads"
    if any(w in low for w in ("quesadilla", "nachos")):
        return "Quesadillas & Nachos"
    if any(w in low for w in ("churro", "flan")):
        return "Desserts"
    if "drink" in low or "water" in low:
        return "Beverages"
    if section == "Sides & Sauces" or "chips" in low or "soup" in low:
        return "Sides"
    return section or "Other"


class ElPolloLocoMenuScraper(FfmpMenuScraper):
    chain_slug = "el_pollo_loco"
    chain_name = "El Pollo Loco"
    prices_url = PRICES_URL
    skip_words = frozenset({"meal", "combo", "bundle", "pack", "box", "dressing", "sauce"})
    skip_names = frozenset({"guacamole", "sour cream", "queso blanco"})
    # "Regular Drink" and "Large Drink" are separate rows; nothing else is sized.
    size_prefixes = frozenset()

    def clean_name(self, raw: str) -> str:
        return _clean_name(raw)

    def infer_category(self, name: str, section: str) -> str:
        return _infer_category(name, section)
