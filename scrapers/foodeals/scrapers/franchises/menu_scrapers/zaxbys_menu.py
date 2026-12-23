"""
zaxbys_menu.py — Zaxby's menu and prices from fastfoodmenuprices.com.

What's kept, and why:

- **Fingerz and wings by the piece, up to 10.** The price page writes the
  count after the name ("Chicken Fingerz – 5"); it is moved to the front
  ("5 Chicken Fingerz") so each size is its own item. The 20-piece sizes,
  Zax Packz and Platters are sharing sizes, left out for the same reason as
  Wingstop's (no single-serving price to rank).
- **Single appetizers in "Shareables".** The shared rules skip any section
  named "shareables" as a bundle, but this one lists one-order items (Fried
  Pickles, 2 Nibblerz), so it is kept.
- **Regular sizes.** "Crinkle Fries – Regular" is stored as "Crinkle Fries";
  "– Large" is skipped. The large row comes first on the page, and prices
  are first-row-wins, so leaving it in would price the regular as a large.
- Meals, plates, "With Drink" specials, gallons of tea, extra sauces and
  the 16 oz sauce tub are bundles or condiments, not items, and so is
  "Kiddie Cheese", a kids' meal by its price.

Sandwiches are only priced as meals on the page ("Sandwich Meals"), so the
standalone sandwiches are not stored.
"""

from __future__ import annotations

import re

from .ffmp import FfmpMenuScraper

PRICES_URL = "https://www.fastfoodmenuprices.com/zaxbys-prices/"

_MAX_PIECES = 10
# "Chicken Fingerz – 5", "Crinkle Fries – Regular": a trailing count or size.
_TRAILING_RE = re.compile(r"^(.*?)\s+[–-]\s+(\d+|regular|large)$", re.I)
_LEADING_COUNT_RE = re.compile(r"^(\d+)\s+\S")


def _clean_name(raw: str) -> str:
    name = " ".join(re.sub(r"[®™]", "", raw).split())
    trailing = _TRAILING_RE.match(name)
    if not trailing:
        return name
    base, tail = trailing.group(1), trailing.group(2)
    if tail.isdigit():
        return f"{tail} {base}"
    if tail.lower() == "regular":
        return base
    return f"Large {base}"


def _infer_category(name: str, section: str) -> str:
    low = name.lower()
    if "shake" in low:
        return "Shakes"
    if any(w in low for w in ("lemonade", "tea", "drink")):
        return "Beverages"
    if "zalad" in low:
        return "Salads"
    if any(w in low for w in ("fingerz", "wings", "nibblerz")):
        return "Chicken"
    if any(w in low for w in ("quesadilla", "wrap", "sandwich")):
        return "Entrees"
    if any(w in low for w in ("cookie", "cheesecake")):
        return "Desserts"
    if any(w in low for w in ("fries", "toast", "slaw", "pickles", "bites", "egg rolls")):
        return "Sides"
    return section or "Other"


class ZaxbysMenuScraper(FfmpMenuScraper):
    chain_slug = "zaxbys"
    chain_name = "Zaxby's"
    prices_url = PRICES_URL
    skip_words = frozenset({
        "meal", "combo", "bundle", "pack", "box", "plate", "packz", "platter",
        "gallon", "extra", "with drink",
    })
    skip_sections = ("packz", "platter")
    keep_sections = ("shareables",)
    # "Kiddie Cheese" is priced as a kids' meal ($7.91 next to an $8.30
    # "Kiddie Fingerz Meal").
    skip_names = frozenset({"drink", "kiddie cheese"})
    skip_prefixes = ("upgrade", "zax sauce")

    def clean_name(self, raw: str) -> str:
        return _clean_name(raw)

    def infer_category(self, name: str, section: str) -> str:
        return _infer_category(name, section)

    def skip_name(self, name: str) -> bool:
        # Called with raw page names (prices) and cleaned ones (items).
        clean = _clean_name(name)
        if clean.lower().startswith("large "):
            return True
        count = _LEADING_COUNT_RE.match(clean)
        if count and int(count.group(1)) > _MAX_PIECES:
            return True
        return super().skip_name(clean)
