"""
dominos_menu.py — scrapes the full Domino's menu, nutrition, and prices.

Menu items + prices: from fastfoodmenuprices.com/dominos-prices/
  Pizza handling:
    - Cheese Pizzas:   each crust is one item ("Hand Tossed Pizza", etc.)
    - Specialty/Feast: each pizza name is one item; crust parentheticals stripped
    - Price chosen:    Medium size preferred; falls back to first size seen
  Non-pizza sections:
    - Wings/drinks with multiple sizes: first (smallest) size kept
    - Sauces and Chips sections: skipped

1-Topping Pizzas: from Domino's Nutrition Guide PDF (cache.dominos.com)
  - Large (14") pizzas used — best value per slice
  - 3 crusts: Hand Tossed, Thin Crust, New York Style
  - One item per topping × crust (e.g. "Pepperoni Pizza (Hand Tossed)")
  - Nutrition = crust + pizza sauce + regular cheese + topping (summed per slice)
  - Select-market-only toppings (*) and pure sauces skipped
  - Price from large-size price lookup; falls back to first available size

Nutrition for other items: from USDA FoodData Central.
"""

from __future__ import annotations

import difflib
import io
import re
import logging
import unicodedata
import urllib.request

import requests
from bs4 import BeautifulSoup

from ....models import MenuItem, utc_now_iso
from ....usda_client import USDAClient
from .ffmp import note_page, parse_rows

log = logging.getLogger(__name__)

_FUZZY_THRESHOLD = 0.72

PRICES_URL = "https://www.fastfoodmenuprices.com/dominos-prices/"
_PDF_URL = (
    "https://cache.dominos.com/olo/6_163_0/assets/build/market/US/_en/pdf/"
    "DominosNutritionGuide.pdf"
)
# Large (14") pages in the PDF (0-based indices)
# Page 11 = Hand Tossed + Crunchy Thin (combined), Page 12 = New York Style
_PDF_LARGE_COMBINED_PAGE = 10   # Hand Tossed + Thin Crust share one page
_PDF_LARGE_NY_PAGE = 11         # New York Style has its own page

_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

_TRADEMARK_RE = re.compile(r"[®™°*^]")
_NORMALIZE_RE = re.compile(r"[^a-z0-9 ]")
_CRUST_PAREN_RE = re.compile(r"\s*\([^)]+\)\s*$")

# Matches an ingredient data row: "Name [possibly with spaces] n1 n2 ... n12"
# Columns: weight_g, calories, fat_g, sat_fat_g, trans_fat_g, cholesterol_mg,
#          sodium_mg, carbs_g, fiber_g, total_sugars_g, added_sugars_g, protein_g
_NUTR_ROW_RE = re.compile(
    r"^(.+?)\s+"
    r"([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)"
    r"\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)"
    r"\s*$"
)

# Toppings to skip: pure sauces/drizzles that aren't meaningful standalone toppings
_SKIP_TOPPINGS = {"Hot Buffalo Sauce", "Garlic Oil Blend"}

# Pizza section keys (after _section_key normalization)
_PIZZA_SECTIONS = {"cheese pizzas", "specialty pizzas", "feast pizzas"}


def _normalize(name: str) -> str:
    s = _TRADEMARK_RE.sub("", name).lower()
    s = unicodedata.normalize("NFD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.split(":")[0]
    s = _NORMALIZE_RE.sub("", s)
    return " ".join(s.split())


def _section_key(raw: str) -> str:
    """Normalize a section header.

    'Flavors' is included to strip the wings section's trailing flavour list:
    'Chicken Wings Flavors: BBQ, ...' → 'chicken wings'
    """
    s = raw
    for marker in ("Flavors", "Includes", "Include", "Combo", "Choices", "Served", "Choice"):
        s = s.split(marker)[0]
    return _normalize(s)


def _fuzzy_price_lookup(normalized_name: str, price_lookup: dict[str, float]) -> float | None:
    candidates = list(price_lookup.keys())
    matches = difflib.get_close_matches(normalized_name, candidates, n=1, cutoff=_FUZZY_THRESHOLD)
    if not matches:
        return None

    matched_key = matches[0]
    _STOP = {"with", "and", "the", "a", "an", "of", "n", "in", "or", "sauce"}
    query_words = set(normalized_name.split()) - _STOP
    match_words = set(matched_key.split()) - _STOP
    if not (query_words & match_words):
        return None

    log.debug("Fuzzy match: %r -> %r ($%.2f)", normalized_name, matched_key, price_lookup[matched_key])
    return price_lookup[matched_key]


def _clean_name(raw: str) -> str:
    return _TRADEMARK_RE.sub("", raw).strip()


def _extract_pizza_name(raw: str) -> str:
    """Return the pizza name with crust parenthetical stripped.

    'Spinach & Feta (Hand Tossed or Thin Crust)' → 'Spinach & Feta'
    'Hand Tossed'                                 → 'Hand Tossed'  (cheese pizza, unchanged)
    """
    return _CRUST_PAREN_RE.sub("", raw).strip()


def _is_cheese_pizza_row(raw: str) -> bool:
    """Cheese pizza rows contain only the crust name — no parenthetical."""
    return "(" not in raw


def _infer_category(name: str) -> str:
    lower = name.lower()
    if any(w in lower for w in ["pizza", "feast", "feta", "hawaiian", "pepperoni",
                                  "cheese steak", "bbq chicken", "buffalo chicken",
                                  "veggie", "carbonara"]):
        return "Pizza"
    if any(w in lower for w in ["wing", "boneless", "specialty chicken"]):
        return "Chicken Wings"
    if any(w in lower for w in ["sandwich", "sub"]):
        return "Sandwiches"
    if any(w in lower for w in ["pasta", "alfredo", "marinara", "primavera"]):
        return "Pasta"
    if any(w in lower for w in ["bread", "stix", "breadstick", "bite"]):
        return "Breads & Sides"
    if any(w in lower for w in ["salad"]):
        return "Salads"
    if any(w in lower for w in ["coke", "sprite", "water", "drink", "orange", "soda", "pibb"]):
        return "Beverages"
    if any(w in lower for w in ["brownie", "cookie", "lava", "cinna", "dessert"]):
        return "Desserts"
    return "Other"


# Keys must match what _section_key() produces.
# None  = skip entire section
# ""    = use _infer_category per item
_SECTION_CATEGORY_MAP: dict[str, str | None] = {
    "cheese pizzas":    "Pizza",
    "specialty pizzas": "Pizza",
    "feast pizzas":     "Pizza",
    "chicken wings":    "Chicken Wings",
    "sandwiches":       "Sandwiches",
    "pasta":            "Pasta",
    "breads":           "Breads & Sides",
    "salads":           "Salads",
    "chips":            None,       # single-serve snack bags — skip
    "drinks":           "Beverages",
    "desserts":         "Desserts",
    "sauces":           None,       # dipping sauce add-ons — skip
    # Section names after the 2026-12 page redesign.
    "build your own pizza": None,   # crust/size builder rows, no single item
    "ovenbaked pastas":     "Pasta",
    "ovenbaked sandwiches": "Sandwiches",
    "extras":               None,   # sauces, dips, sides of dressing
    "save on select items": None,   # promo bundles
}


class _Cell:
    def __init__(self, text: str) -> None:
        self._text = text

    def get_text(self, *_args, **_kwargs) -> str:
        return self._text


class _Row:
    def __init__(self, *cells: str) -> None:
        self._cells = [_Cell(c) for c in cells]

    def find_all(self, *_args, **_kwargs) -> list[_Cell]:
        return self._cells


def _table_rows(soup: BeautifulSoup) -> list[_Row]:
    """The page's rows in the shape this module's parsers were written for.

    The 2026-12 redesign replaced single-cell section-header rows and
    `name | size | price` rows with one table per `<h3>` section. Rather
    than rewrite the pizza naming/medium-preference logic below, this feeds
    it the new rows in the old shape: a one-cell header row per section,
    then `name | "" | $price` per item. The new page has no size column, so
    pizza rows can't be medium-preferred; they're whatever single price the
    page lists.
    """
    rows: list[_Row] = []
    section = None
    for r in parse_rows(str(soup)):
        if r.section != section:
            section = r.section
            rows.append(_Row(section))
        rows.append(_Row(r.name, "", f"${r.price:.2f}"))
    return rows


def _parse_nutr_row(line: str) -> tuple[str, dict] | None:
    """Parse a PDF nutrition data row into (ingredient_name, values_dict).

    Returns None if the line doesn't match the expected 12-column format.
    Trailing '*' (select-market flag) is stripped from the name; lines with
    a trailing '*' are marked with is_select_market=True in the dict.
    """
    m = _NUTR_ROW_RE.match(line.strip())
    if not m:
        return None
    raw_name = m.group(1).strip()
    is_select = raw_name.endswith("*")
    name = raw_name.rstrip("*").strip()
    nums = [float(m.group(i)) for i in range(2, 14)]
    # nums: weight_g, calories, fat_g, sat_fat_g, trans_fat_g, cholesterol_mg,
    #       sodium_mg, carbs_g, fiber_g, total_sugars_g, added_sugars_g, protein_g
    return name, {
        "weight_g":   nums[0],
        "calories":   nums[1],
        "fat_g":      nums[2],
        "carbs_g":    nums[7],
        "fiber_g":    nums[8],
        "protein_g":  nums[11],
        "is_select":  is_select,
    }


def _add_nutr(a: dict, b: dict) -> dict:
    return {k: a.get(k, 0) + b.get(k, 0) for k in ("weight_g", "calories", "fat_g", "carbs_g", "protein_g")}


def _parse_pizza_page(text: str, crust_names: list[str]) -> dict:
    """Parse a PDF pizza page and return per-crust data.

    crust_names: the crust name prefixes to look for in the CRUST section
    (e.g. ["Hand Tossed", "Crunchy Thin"] for the combined large page).

    Returns:
        {
            crust_name: {
                "base":     {weight_g, calories, fat_g, carbs_g, protein_g},
                "toppings": {topping_name: same keys},
            },
            ...
        }
    The sauce, cheese, and toppings are shared across all crusts on the same page.
    """
    section = None
    crusts: dict[str, dict] = {}
    sauce: dict = {}
    cheese: dict = {}
    toppings: dict[str, dict] = {}

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue

        if line.startswith("CRUST"):
            section = "CRUST"
            continue
        if line.startswith("SAUCE"):
            section = "SAUCE"
            continue
        if "CHEESE PIZZA ALONG WITH OTHER TOPPINGS" in line:
            section = "CHEESE_WITH"
            continue
        if "1 TOPPING PIZZA" in line:
            section = "ONE_TOPPING"
            continue
        if line.startswith("CHEESE ONLY"):
            section = None
            continue

        parsed = _parse_nutr_row(line)
        if parsed is None:
            continue
        name, vals = parsed

        if section == "CRUST":
            for crust_name in crust_names:
                if name.startswith(crust_name):
                    crusts[crust_name] = vals
                    break
        elif section == "SAUCE" and name == "Pizza Sauce":
            sauce = vals
        elif section == "CHEESE_WITH" and name == "Regular Cheese":
            cheese = vals
        elif section == "ONE_TOPPING":
            if vals["is_select"] or name in _SKIP_TOPPINGS:
                continue
            toppings[name] = vals

    if not (sauce and cheese and toppings):
        log.warning("Could not parse sauce/cheese/toppings from PDF page")
        return {}

    result = {}
    for crust_name, crust_vals in crusts.items():
        if not crust_vals:
            continue
        base = _add_nutr(_add_nutr(crust_vals, sauce), cheese)
        result[crust_name] = {"base": base, "toppings": toppings}

    return result


class DominosMenuScraper:
    chain_slug = "dominos"
    chain_name = "Domino's"

    def fetch_prices(self) -> dict[str, float]:
        prices: dict[str, float] = {}
        try:
            resp = requests.get(PRICES_URL, headers={"User-Agent": _USER_AGENT}, timeout=20)
            resp.raise_for_status()
            note_page(PRICES_URL, resp.text)
            soup = BeautifulSoup(resp.text, "html.parser")
            self._parse_prices(soup, prices)
        except requests.RequestException as exc:
            log.warning("Price page %s failed: %s", PRICES_URL, exc)
        log.info("Scraped %d price entries for %s", len(prices), self.chain_name)
        return prices

    def _parse_prices(self, soup: BeautifulSoup, prices: dict[str, float]) -> None:
        # Pizza sections need medium-preferred deduplication.
        # {norm_name: (price, has_medium)} — only for pizza sections.
        pizza_best: dict[str, tuple[float, bool]] = {}

        current_key = ""
        skip_section = False
        in_pizza = False

        for row in _table_rows(soup):
            tds = row.find_all(["td", "th"])
            if not tds:
                continue

            if len(tds) == 1:
                current_key = _section_key(tds[0].get_text(" ", strip=True))
                mapped = _SECTION_CATEGORY_MAP.get(current_key)
                skip_section = (mapped is None)
                in_pizza = (current_key in _PIZZA_SECTIONS)
                continue

            if len(tds) != 3 or skip_section:
                continue

            name_raw = tds[0].get_text(strip=True)
            size_raw = tds[1].get_text(strip=True)
            price_raw = tds[2].get_text(strip=True)

            m = re.search(r"\$(\d+\.\d{2})", price_raw)
            if not m:
                continue
            price = float(m.group(1))
            if price == 0.0:
                continue

            if in_pizza:
                pizza_name = _extract_pizza_name(_clean_name(name_raw))
                if _is_cheese_pizza_row(name_raw):
                    pizza_name = pizza_name + " Pizza"
                if not pizza_name:
                    continue
                norm = _normalize(pizza_name)
                is_medium = "medium" in size_raw.lower()
                existing = pizza_best.get(norm)
                if existing is None or (is_medium and not existing[1]):
                    pizza_best[norm] = (price, is_medium)
            else:
                name = _clean_name(name_raw)
                if not name or name.lower() == "food":
                    continue
                norm = _normalize(name)
                # First-seen wins (smallest/cheapest size for multi-size items)
                if norm and norm not in prices:
                    prices[norm] = price

        # Merge pizza prices into main dict
        for norm, (price, _) in pizza_best.items():
            prices[norm] = price

    def fetch_menu_items(self) -> list[tuple[str, str]]:
        resp = requests.get(PRICES_URL, headers={"User-Agent": _USER_AGENT}, timeout=20)
        resp.raise_for_status()
        note_page(PRICES_URL, resp.text)
        soup = BeautifulSoup(resp.text, "html.parser")

        seen: set[str] = set()
        items: list[tuple[str, str]] = []
        current_key = ""
        current_category = ""
        skip_section = False
        in_pizza = False

        for row in _table_rows(soup):
            tds = row.find_all(["td", "th"])
            if not tds:
                continue

            if len(tds) == 1:
                current_key = _section_key(tds[0].get_text(" ", strip=True))
                mapped = _SECTION_CATEGORY_MAP.get(current_key)
                if mapped is None:
                    skip_section = True
                    current_category = ""
                    in_pizza = False
                else:
                    skip_section = False
                    current_category = mapped
                    in_pizza = (current_key in _PIZZA_SECTIONS)
                continue

            if len(tds) != 3 or skip_section:
                continue

            name_raw = tds[0].get_text(strip=True)
            size_raw = tds[1].get_text(strip=True)

            if in_pizza:
                pizza_name = _extract_pizza_name(_clean_name(name_raw))
                if _is_cheese_pizza_row(name_raw):
                    pizza_name = pizza_name + " Pizza"
                if not pizza_name:
                    continue
                # For pizza items: prefer the medium row; skip other sizes
                # if we already have this pizza name
                is_medium = "medium" in size_raw.lower()
                norm = _normalize(pizza_name)
                if norm in seen:
                    # Overwrite with medium row if we only have a non-medium entry
                    if is_medium:
                        # Find and replace in items list
                        for idx, (iname, icat) in enumerate(items):
                            if _normalize(iname) == norm:
                                items[idx] = (pizza_name, current_category)
                                break
                    continue
                seen.add(norm)
                items.append((pizza_name, current_category))
            else:
                name = _clean_name(name_raw)
                if not name or name.lower() == "food":
                    continue
                norm = _normalize(name)
                # First-seen wins for non-pizza (smallest/cheapest size)
                if norm in seen:
                    continue
                seen.add(norm)
                category = current_category if current_category else _infer_category(name)
                items.append((name, category))

        log.info("Found %d unique menu items for %s", len(items), self.chain_name)
        return items

    def fetch_topping_nutrition(self) -> dict[str, dict]:
        """Download the Domino's Nutrition Guide PDF and extract per-topping
        nutrition for 1-topping large (14") pizzas across all crust types.

        Returns {crust_name: {"base": {...}, "toppings": {...}}} or {} on failure.
        """
        try:
            import pdfplumber
            req = urllib.request.Request(_PDF_URL, headers={"User-Agent": _USER_AGENT})
            pdf_bytes = urllib.request.urlopen(req, timeout=30).read()
            with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
                combined_text = pdf.pages[_PDF_LARGE_COMBINED_PAGE].extract_text() or ""
                ny_text = pdf.pages[_PDF_LARGE_NY_PAGE].extract_text() or ""
        except Exception as exc:
            log.warning("Failed to fetch/parse Domino's nutrition PDF: %s", exc)
            return {}

        # Page 11: Hand Tossed and Crunchy Thin share sauce/cheese/toppings data
        result = _parse_pizza_page(combined_text, ["Hand Tossed", "Crunchy Thin"])
        # Page 12: New York Style has its own sauce/cheese/toppings data
        result.update(_parse_pizza_page(ny_text, ["New York Style"]))

        topping_count = len(next(iter(result.values()), {}).get("toppings", {}))
        log.info("Parsed PDF nutrition: %d crusts, %d toppings each", len(result), topping_count)
        return result

    def scrape(self, usda: USDAClient) -> list[MenuItem]:
        raw_items = self.fetch_menu_items()
        price_lookup = self.fetch_prices()
        pdf_data = self.fetch_topping_nutrition()
        results: list[MenuItem] = []
        fetched_at = utc_now_iso()

        # --- Standard menu items (specialty pizzas, wings, sandwiches, etc.) ---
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

        # --- 1-Topping pizzas from PDF (Large 14", all crust types) ---
        # Price lookup keys for each crust (from the cheese pizza items on the price page)
        _CRUST_PRICE_KEYS = {
            "Hand Tossed":    "hand tossed pizza",
            "Crunchy Thin":   "thin crust pizza",
            "New York Style": "brooklyn style pizza",
        }

        for crust_name, crust_data in pdf_data.items():
            base = crust_data["base"]
            price_key = _CRUST_PRICE_KEYS.get(crust_name, "hand tossed pizza")
            crust_price = price_lookup.get(price_key) or price_lookup.get("hand tossed pizza")

            for topping_name, topping_vals in crust_data["toppings"].items():
                item_name = f"{topping_name} Pizza ({crust_name})"
                log.info("Adding 1-topping pizza: %s", item_name)

                item = MenuItem(
                    chain_slug=self.chain_slug,
                    chain_name=self.chain_name,
                    name=item_name,
                    category="Pizza",
                    price=crust_price,
                    fetched_at=fetched_at,
                )
                item.calories = round(base["calories"] + topping_vals["calories"])
                item.fat_g = round(base["fat_g"] + topping_vals["fat_g"], 1)
                item.carbs_g = round(base["carbs_g"] + topping_vals["carbs_g"], 1)
                item.protein_g = round(base["protein_g"] + topping_vals["protein_g"], 1)
                item.serving_size_g = round(base["weight_g"] + topping_vals["weight_g"], 1)
                results.append(item)

        with_nutrition = sum(1 for r in results if r.calories is not None)
        with_price = sum(1 for r in results if r.price is not None)
        log.info(
            "Enrichment complete: %d/%d nutrition, %d/%d prices",
            with_nutrition, len(results), with_price, len(results),
        )
        return results
