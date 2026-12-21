"""
wingstop_menu.py — Wingstop's menu and prices from fastfoodmenuprices.com.

What's kept, and why:

- **Wings by the piece, up to 10.** "10 Wings" is one person's order; the
  15-to-100 sizes are sharing sizes, left out for the same reason as
  Popeyes' family packs (no single-serving price to rank).
- **Wings are labelled "(Plain)".** Every Wingstop wing is tossed in a
  flavor, and its nutrition (nutrition/wingstop.py) is the plain, unsauced
  figure. Sauces change calories (plain 140 vs. lemon pepper 180 per two
  wings) but not protein (15 g either way), so protein-per-dollar holds for
  any flavor and the label keeps calories-per-dollar honest.
- Combos, meals for two, group packs and the "Deals" section are bundles,
  skipped by the shared section rules; dips and flavors are condiments
  (`skip_sections`).

Crispy Tenders and the Chicken Sandwich are stored with their prices but no
nutrition, so they don't rank — see nutrition/wingstop.py.
"""

from __future__ import annotations

import re

from .ffmp import FfmpMenuScraper

PRICES_URL = "https://www.fastfoodmenuprices.com/wingstop-prices/"

_COUNT_RE = re.compile(r"^(\d+)\s*(?:pc\b|pcs\b|piece|wings?\b|crispy tenders?\b)", re.I)
_MAX_PIECES = 10
_WINGS_RE = re.compile(r"^(\d+) Wings$")


def _clean_name(raw: str) -> str:
    name = " ".join(re.sub(r"[®™]", "", raw).split())
    wings = _WINGS_RE.match(name)
    return f"{wings.group(1)} Wings (Plain)" if wings else name


def _infer_category(name: str, section: str) -> str:
    low = name.lower()
    if "wing" in low:
        return "Wings"
    if "tender" in low:
        return "Tenders"
    if "sandwich" in low:
        return "Sandwiches"
    if any(w in low for w in ("fries", "corn", "veggie")):
        return "Sides"
    if any(w in low for w in ("brownie", "cookie")):
        return "Desserts"
    if any(w in low for w in ("lemonade", "drink", "water", "tea", "soda")):
        return "Beverages"
    return section or "Other"


class WingstopMenuScraper(FfmpMenuScraper):
    chain_slug = "wingstop"
    chain_name = "Wingstop"
    prices_url = PRICES_URL
    # Dips and wing flavors sold on the side: condiments, not items.
    skip_sections = ("dips",)

    def clean_name(self, raw: str) -> str:
        return _clean_name(raw)

    def infer_category(self, name: str, section: str) -> str:
        return _infer_category(name, section)

    def skip_name(self, name: str) -> bool:
        count = _COUNT_RE.match(name.strip())
        if count and int(count.group(1)) > _MAX_PIECES:
            return True  # a sharing size
        return super().skip_name(name)
