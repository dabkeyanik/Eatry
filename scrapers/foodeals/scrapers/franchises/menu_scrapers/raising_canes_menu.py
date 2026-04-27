"""
raising_canes_menu.py — scrapes the Raising Cane's menu as orderable combos.

Components (individual finger, fries, etc.) are fetched for nutrition only,
then summed into the combos that customers actually order.
"""

from __future__ import annotations

import logging
import re
import unicodedata

import requests
from bs4 import BeautifulSoup

from ....models import MenuItem, utc_now_iso
from ....usda_client import USDAClient

log = logging.getLogger(__name__)

_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

PRICES_URL = "https://www.fastfoodmenuprices.com/raising-canes-prices/"

_TRADEMARK_RE = re.compile(r"[®™°*^]")
_NORMALIZE_RE = re.compile(r"[^a-z0-9 ]")

# Components to look up individually for nutrition data.
# Key = plain name sent to USDA (no brand prefix — Cane's isn't in USDA SR Legacy).
# Value = display name used in combo definitions below.
COMPONENTS = {
    "chicken finger breaded fried": "Chicken Finger",
    "crinkle cut french fries": "Crinkle-Cut Fries",
    "coleslaw": "Coleslaw",
    "Texas toast garlic bread": "Texas Toast",
    "dipping sauce": "Cane's Sauce",
}

# Combos defined as {component_display_name: quantity}.
COMBOS: dict[str, dict] = {
    "3 Finger Combo": {
        "components": {
            "Chicken Finger": 3,
            "Crinkle-Cut Fries": 1,
            "Texas Toast": 1,
            "Cane's Sauce": 1,
        },
        "category": "Combos",
        "price": 8.99,
    },
    "Box Combo": {
        "components": {
            "Chicken Finger": 4,
            "Crinkle-Cut Fries": 1,
            "Coleslaw": 1,
            "Texas Toast": 1,
            "Cane's Sauce": 1,
        },
        "category": "Combos",
        "price": 10.99,
    },
    "Caniac Combo": {
        "components": {
            "Chicken Finger": 6,
            "Crinkle-Cut Fries": 1,
            "Coleslaw": 1,
            "Texas Toast": 2,
            "Cane's Sauce": 2,
        },
        "category": "Combos",
        "price": 14.99,
    },
    "Kids Combo": {
        "components": {
            "Chicken Finger": 2,
            "Crinkle-Cut Fries": 1,
            "Texas Toast": 1,
            "Cane's Sauce": 1,
        },
        "category": "Combos",
        "price": 6.99,
    },
    "Tailgate": {
        "components": {
            "Chicken Finger": 12,
            "Crinkle-Cut Fries": 2,
            "Coleslaw": 2,
            "Texas Toast": 4,
            "Cane's Sauce": 4,
        },
        "category": "Combos",
        "price": 32.99,
    },
}


def _normalize(name: str) -> str:
    s = _TRADEMARK_RE.sub("", name).lower()
    s = unicodedata.normalize("NFD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = _NORMALIZE_RE.sub("", s)
    return " ".join(s.split())


def _fetch_combo_prices() -> dict[str, float]:
    """Scrape combo prices from the prices page."""
    prices: dict[str, float] = {}
    price_re = re.compile(r"(\d+\.\d{2})")
    try:
        resp = requests.get(PRICES_URL, headers={"User-Agent": _USER_AGENT}, timeout=20)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        for row in soup.find_all("tr"):
            tds = row.find_all(["td", "th"])
            if len(tds) != 2:
                continue
            name = _normalize(_TRADEMARK_RE.sub("", tds[0].get_text(strip=True)))
            m = price_re.search(tds[1].get_text(strip=True))
            if name and m:
                prices[name] = float(m.group(1))
    except requests.RequestException as exc:
        log.warning("Price page failed: %s", exc)
    return prices


def _match_combo_price(combo_name: str, prices: dict[str, float]) -> float | None:
    norm = _normalize(combo_name)
    # Exact match first
    if norm in prices:
        return prices[norm]
    # Partial match — combo name words appear in a price key
    combo_words = set(norm.split()) - {"combo", "the", "a"}
    for key, price in prices.items():
        key_words = set(key.split())
        if combo_words and combo_words <= key_words:
            return price
    return None


class RaisingCanesMenuScraper:
    chain_slug = "raising_canes"
    chain_name = "Raising Cane's"

    def scrape(self, usda: USDAClient) -> list[MenuItem]:
        fetched_at = utc_now_iso()

        # Step 1: fetch nutrition for each component.
        component_nutrition: dict[str, dict] = {}
        for lookup_name, display_name in COMPONENTS.items():
            log.info("Fetching nutrition for component: %s", display_name)
            nutrition = usda.get_nutrition(lookup_name)
            if nutrition:
                component_nutrition[display_name] = nutrition
                log.info("  -> %.0f cal, %.1fg protein", nutrition["calories"], nutrition["protein_g"])
            else:
                log.warning("  -> no nutrition found for %s", display_name)

        # Step 2: fetch prices (best-effort scrape, falls back to hardcoded).
        prices = _fetch_combo_prices()
        log.info("Scraped %d price entries", len(prices))

        # Step 3: build combo menu items by summing component nutrition.
        results: list[MenuItem] = []
        for combo_name, combo_def in COMBOS.items():
            components = combo_def["components"]
            category = combo_def["category"]

            # Sum nutrition across all components × quantity.
            # Components missing from USDA are skipped (e.g. proprietary sauces).
            calories = protein_g = carbs_g = fat_g = serving_g = 0.0
            found_any = False

            for comp_name, qty in components.items():
                if comp_name not in component_nutrition:
                    log.debug("Skipping missing component: %s", comp_name)
                    continue
                n = component_nutrition[comp_name]
                calories   += n["calories"]   * qty
                protein_g  += n["protein_g"]  * qty
                carbs_g    += n["carbs_g"]    * qty
                fat_g      += n["fat_g"]      * qty
                if n.get("serving_size_g"):
                    serving_g += n["serving_size_g"] * qty
                found_any = True

            has_nutrition = found_any

            price = combo_def.get("price") or _match_combo_price(combo_name, prices)

            item = MenuItem(
                chain_slug=self.chain_slug,
                chain_name=self.chain_name,
                name=combo_name,
                category=category,
                price=price,
                fetched_at=fetched_at,
            )
            if has_nutrition:
                item.calories      = round(calories, 1)
                item.protein_g     = round(protein_g, 2)
                item.carbs_g       = round(carbs_g, 2)
                item.fat_g         = round(fat_g, 2)
                item.serving_size_g = round(serving_g, 1) if serving_g else None

            log.info(
                "Combo: %s | price=%s | cal=%s | protein=%s",
                combo_name,
                f"${price:.2f}" if price else "N/A",
                f"{item.calories:.0f}" if item.calories else "N/A",
                f"{item.protein_g:.1f}g" if item.protein_g else "N/A",
            )
            results.append(item)

        return results
