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

import difflib
import re
import logging
import unicodedata

import requests
from bs4 import BeautifulSoup

from ....models import MenuItem, utc_now_iso
from ....usda_client import USDAClient

log = logging.getLogger(__name__)

_FUZZY_THRESHOLD = 0.72

PRICES_URL = "https://www.fastfoodmenuprices.com/arbys-prices/"

_SKIP_ALWAYS = {"meal"}
_SKIP_NAMES = {"2 for 7 everyday value"}

_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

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


def _fuzzy_price_lookup(normalized_name: str, price_lookup: dict[str, float]) -> float | None:
    candidates = list(price_lookup.keys())
    matches = difflib.get_close_matches(normalized_name, candidates, n=1, cutoff=_FUZZY_THRESHOLD)
    if not matches:
        return None

    matched_key = matches[0]

    _STOP = {"with", "and", "the", "a", "an", "of", "n", "in"}
    query_words = set(normalized_name.split()) - _STOP
    match_words = set(matched_key.split()) - _STOP
    if not (query_words & match_words):
        return None

    log.debug("Fuzzy match: %r -> %r ($%.2f)", normalized_name, matched_key, price_lookup[matched_key])
    return price_lookup[matched_key]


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


def _iter_item_rows(soup):
    for row in soup.find_all("tr"):
        tds = row.find_all(["td", "th"])
        if len(tds) != 3:
            continue
        name = _clean_name(tds[0].get_text(strip=True))
        size = tds[1].get_text(strip=True)
        price_str = tds[2].get_text(strip=True)
        yield name, size, price_str


class ArbysMenuScraper:
    chain_slug = "arbys"
    chain_name = "Arby's"

    def fetch_prices(self) -> dict[str, float]:
        prices: dict[str, float] = {}
        try:
            resp = requests.get(PRICES_URL, headers={"User-Agent": _USER_AGENT}, timeout=20)
            resp.raise_for_status()
            soup = BeautifulSoup(resp.text, "html.parser")

            price_pattern = re.compile(r"(\d+\.\d{2})")

            for name, _size, price_str in _iter_item_rows(soup):
                if not name or name.lower() in ("food", "item"):
                    continue

                word_set = set(name.lower().split())
                if word_set & _SKIP_ALWAYS or name.lower() in _SKIP_NAMES:
                    continue

                m = price_pattern.search(price_str)
                if not m:
                    continue
                price = float(m.group(1))
                if price == 0.0:
                    continue

                norm = _normalize(name)
                if norm and norm not in prices:
                    prices[norm] = price

        except requests.RequestException as exc:
            log.warning("Price page %s failed: %s", PRICES_URL, exc)

        log.info("Scraped %d price entries for %s", len(prices), self.chain_name)
        return prices

    def fetch_menu_items(self) -> list[tuple[str, str]]:
        resp = requests.get(PRICES_URL, headers={"User-Agent": _USER_AGENT}, timeout=20)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        seen: set[str] = set()
        items: list[tuple[str, str]] = []

        for name, _size, _price in _iter_item_rows(soup):
            if not name or name.lower() in ("food", "item"):
                continue

            word_set = set(name.lower().split())
            if word_set & _SKIP_ALWAYS or name.lower() in _SKIP_NAMES:
                continue

            if name in seen:
                continue
            seen.add(name)

            items.append((name, _infer_category(name)))

        log.info("Found %d unique menu items for %s", len(items), self.chain_name)
        return items

    def scrape(self, usda: USDAClient) -> list[MenuItem]:
        raw_items = self.fetch_menu_items()
        price_lookup = self.fetch_prices()
        results: list[MenuItem] = []
        fetched_at = utc_now_iso()

        for i, (name, category) in enumerate(raw_items, 1):
            log.info("[%d/%d] Fetching nutrition for: %s", i, len(raw_items), name)
            nutrition = usda.get_nutrition(name, brand=self.chain_name)

            norm = _normalize(name)
            price = price_lookup.get(norm) or _fuzzy_price_lookup(norm, price_lookup)

            item = MenuItem(
                chain_slug=self.chain_slug,
                chain_name=self.chain_name,
                name=name,
                category=category,
                price=price,
                fetched_at=fetched_at,
            )
            if nutrition:
                item.calories = nutrition["calories"]
                item.protein_g = nutrition["protein_g"]
                item.carbs_g = nutrition["carbs_g"]
                item.fat_g = nutrition["fat_g"]
                item.serving_size_g = nutrition["serving_size_g"]

            results.append(item)

        with_nutrition = sum(1 for r in results if r.calories is not None)
        with_price = sum(1 for r in results if r.price is not None)
        log.info(
            "Enrichment complete: %d/%d nutrition, %d/%d prices",
            with_nutrition, len(results), with_price, len(results),
        )
        return results
