"""
Taco Bell US published nutrition.

Three steps, all public and unauthenticated:

1. `/food` embeds a Next.js `__NEXT_DATA__` blob listing every product,
   with its page path, name and displayed calories.
2. Each product page's blob carries `product.nutritionInfo.url`, pointing at
   the full nutrition label.
3. That label is the panel — calories, protein, carbs, fat, and a real
   serving weight in grams.

## The label is hosted by Nutritionix, and that is still the chain's number

Unlike McDonald's, Taco Bell does not serve its own panel; it links out to
`nutritionix.com/label/popup/item/10197/<id>`. That is a vendor, and this
project has already been burned once by taking nutrition from a third party
(USDA FoodData Central, §1.4). The difference is what the third party is
being asked:

    USDA        "what is in a generic beef burrito?"      -> fuzzy name match
    Nutritionix "render Taco Bell's label for item 1112751" -> an item id

The id comes from Taco Bell's own product page. Nothing is matched by name,
so the failure that produced sixteen items sharing one tuple has nowhere to
enter. This is the chain's disclosure under the FDA menu labelling rule,
published through a vendor it chose.

It is still one step further from the source than McDonald's, so every fact
is cross-checked against the calories Taco Bell displays on its own page
before it is accepted — see `_CALORIE_TOLERANCE`. A label that belongs to a
different item shows up there.

## Basis

`valueServingUnitQuantity: 1` of `valueServingSizeUnit: 'Burrito'` — per
serving, which is what prices are per. The raw values carry false precision
(696.9351 kcal for a burrito Taco Bell displays as 700); they are kept to one
decimal place rather than rounded to the display value, because the label is
the fuller disclosure and the display figure is already used as the check.
"""

from __future__ import annotations

import json
import logging
import re
import time
from typing import Any, Iterator

import requests

from .base import PER_SERVING, ChainNutritionSource, NutritionFact

log = logging.getLogger(__name__)

SITE = "https://www.tacobell.com"
MENU_URL = f"{SITE}/food"

_NEXT_DATA_RE = re.compile(
    r'<script id="__NEXT_DATA__" type="application/json"[^>]*>(.*?)</script>',
    re.DOTALL,
)

# The label is a page of JavaScript config, not JSON: `valueProteins : 26.7449,`
_LABEL_VALUE_RE = re.compile(r"^\s*(value[A-Za-z0-9_]+)\s*:\s*'?([^,'\n]*)'?,?\s*$", re.M)
_LABEL_NAME_RE = re.compile(r"^\s*itemName\s*:\s*'(.*?)',?\s*$", re.M)

# How far the label may sit from Taco Bell's own calorie figure for the same
# product before we stop believing it is the same product's label.
#
# Measured over a 45-item sample on 2026-08-04: of the 24 products carrying
# both figures, 21 agreed *to the decimal* — 186.9 against 186.9. Exact
# agreement is what a correct link looks like, because both numbers come off
# the same nutrition record. The three that disagreed split cleanly in two:
#
#   0.9% – 7.2%   recipe drift; one side updated before the other
#                 (Chicken Fajita Nacho Fries: 542.8 page, 504.0 label)
#   63% – 100%    a different product's label entirely
#                 (Breakfast Quesadilla Sausage: 500 page, 183 label;
#                  Steak Fajita Street Chalupas: 720 page, 120 label)
#
# So the threshold is relative, not absolute: it has to tolerate drift on a
# 700-calorie burrito while still catching a mis-link on a 15-calorie sauce.
_CALORIE_RELATIVE_TOLERANCE = 0.10

# Below this, percentages stop meaning anything — 0 kcal against 2 kcal is a
# rounding difference, not a 100% error. Compared absolutely instead.
_CALORIE_ABSOLUTE_FLOOR = 10.0


def _calories_disagree(label: float, page: float) -> bool:
    scale = max(abs(label), abs(page))
    difference = abs(label - page)
    if scale <= _CALORIE_ABSOLUTE_FLOOR:
        return difference > _CALORIE_ABSOLUTE_FLOOR
    return difference / scale > _CALORIE_RELATIVE_TOLERANCE


def _number(raw: Any) -> float | None:
    if raw is None:
        return None
    text = str(raw).strip().replace(",", "")
    if not text:
        return None
    match = re.search(r"-?\d+(?:\.\d+)?", text)
    return float(match.group()) if match else None


def _next_data(html: str) -> dict[str, Any] | None:
    match = _NEXT_DATA_RE.search(html)
    if not match:
        return None
    try:
        return json.loads(match.group(1))
    except json.JSONDecodeError:
        log.warning("Taco Bell: __NEXT_DATA__ did not parse")
        return None


def _menu_categories(data: dict[str, Any]) -> list[dict[str, Any]]:
    return (
        data.get("props", {})
        .get("pageProps", {})
        .get("menuCategoryProps", {})
        .get("menuProductCategories")
        or []
    )


def _category_products(data: dict[str, Any]) -> list[dict[str, Any]]:
    """The full product objects on a category page such as `/food/burritos`."""
    return data.get("props", {}).get("pageProps", {}).get("products") or []


def _collect(seen: dict[str, dict[str, Any]], products: list[dict[str, Any]]) -> None:
    """Add products that carry a page path, keyed by that path."""
    for product in products:
        path = product.get("url")
        if path:
            seen.setdefault(path, product)


class TacoBellNutritionSource(ChainNutritionSource):
    chain_slug = "taco_bell"
    chain_name = "Taco Bell"

    def __init__(self, *, delay: float = 0.3, limit: int | None = None) -> None:
        self.delay = delay
        self.limit = limit
        self._session = requests.Session()
        self._session.headers.update(
            {"User-Agent": self.user_agent, "Accept-Language": "en-US,en;q=0.9"}
        )

    # -- fetch steps ---------------------------------------------------

    def products(self) -> list[dict[str, Any]]:
        """Every product on the menu, de-duplicated across categories.

        A product appears under several headings — "Best sellers" and
        "Burritos" both carry the same burrito — so the path is the key.

        Since December 2026 `/food` lists each category's products as bare
        codes (`{"code": "30179"}`), with no name or page path, and every
        run parsed zero. Each category's own page (`/food/burritos`) still
        carries the full product objects, so when `/food` gives no paths the
        categories are fetched one by one.
        """
        data = self._page_data(MENU_URL)
        if data is None:
            return []
        categories = _menu_categories(data)
        seen: dict[str, dict[str, Any]] = {}
        _collect(seen, [p for c in categories for p in c.get("products") or []])
        if seen:
            return list(seen.values())

        codes = [c.get("code") for c in categories if c.get("code")]
        log.info("Taco Bell: /food lists codes only; reading %d category pages", len(codes))
        for code in codes:
            if self.delay:
                time.sleep(self.delay)
            try:
                page = self._page_data(f"{MENU_URL}/{code}")
            except requests.RequestException as exc:
                log.warning("Taco Bell category %s: %s", code, exc)
                continue
            if page is not None:
                _collect(seen, _category_products(page))
        return list(seen.values())

    def _page_data(self, url: str) -> dict[str, Any] | None:
        response = self._session.get(url, timeout=40)
        response.raise_for_status()
        return _next_data(response.text)

    def label_url(self, path: str) -> tuple[str | None, str, float | None]:
        """The product's label URL, its name, and Taco Bell's own calorie figure.

        All three come from the same product page, for the same product, so
        the calorie figure is a control the label can be checked against. The
        *listing* also carries calories, but the same product can be listed
        under several categories with different numbers, which makes it
        useless as a control — `accurateCalorie` here is unambiguous.
        """
        response = self._session.get(SITE + path, timeout=40)
        response.raise_for_status()
        data = _next_data(response.text)
        if data is None:
            return None, "", None
        product = data.get("props", {}).get("pageProps", {}).get("product") or {}
        info = product.get("nutritionInfo") or {}
        return (
            info.get("url"),
            str(product.get("name") or ""),
            _number(info.get("accurateCalorie") or info.get("calorieCount")),
        )

    def label_values(self, url: str) -> tuple[dict[str, float | None], str]:
        response = self._session.get(url, timeout=40, headers={"Referer": SITE + "/"})
        response.raise_for_status()
        body = response.text
        values = {
            match.group(1): _number(match.group(2))
            for match in _LABEL_VALUE_RE.finditer(body)
        }
        name_match = _LABEL_NAME_RE.search(body)
        return values, (name_match.group(1) if name_match else "")

    # -- parsing -------------------------------------------------------

    @staticmethod
    def fact_from_label(
        values: dict[str, float | None],
        *,
        item_name: str,
        displayed_calories: float | None = None,
        source_url: str = "",
        chain_item_id: str = "",
    ) -> NutritionFact | None:
        """Build a per-serving fact, or refuse when the label disagrees.

        `displayed_calories` is what Taco Bell prints on the product page.
        The label is fetched from a vendor by id, so this is the one place
        the two sources can be compared — and a mismatch means the id
        pointed somewhere else.
        """
        calories = values.get("valueCalories")
        protein = values.get("valueProteins")
        if calories is None and protein is None:
            return None

        if displayed_calories is not None and calories is not None:
            if _calories_disagree(calories, displayed_calories):
                log.warning(
                    "Taco Bell %s: label says %.0f kcal, page says %.0f — "
                    "not the same product, skipping",
                    item_name, calories, displayed_calories,
                )
                return None
            if abs(calories - displayed_calories) > 0.5:
                # Small gaps are one side updating before the other. Worth
                # seeing, not worth discarding a whole item over.
                log.info(
                    "Taco Bell %s: label %.1f vs page %.1f kcal",
                    item_name, calories, displayed_calories,
                )

        def rounded(key: str) -> float | None:
            value = values.get(key)
            return None if value is None else round(value, 1)

        return NutritionFact(
            item_name=item_name,
            calories=rounded("valueCalories"),
            protein_g=rounded("valueProteins"),
            carbs_g=rounded("valueTotalCarb"),
            fat_g=rounded("valueTotalFat"),
            serving_size_g=rounded("valueServingWeightGrams"),
            basis=PER_SERVING,
            source_url=source_url,
            chain_item_id=chain_item_id,
        )

    # -- driver --------------------------------------------------------

    def iter_facts(self) -> Iterator[NutritionFact]:
        products = self.products()
        if self.limit:
            products = products[: self.limit]
        log.info("Taco Bell: %d products", len(products))

        for product in products:
            path = product["url"]
            try:
                url, page_name, page_calories = self.label_url(path)
                if not url:
                    log.info("no nutrition label linked from %s", path)
                    continue
                if self.delay:
                    time.sleep(self.delay)

                values, label_name = self.label_values(url)
                fact = self.fact_from_label(
                    values,
                    item_name=page_name or label_name or product.get("name") or "",
                    displayed_calories=page_calories,
                    source_url=url,
                    # The label id is the chain's own identifier for the item,
                    # and the writer rejects two facts that share one.
                    chain_item_id=url.rstrip("/").rsplit("/", 1)[-1],
                )
                if fact is not None and fact.item_name:
                    yield fact
            except requests.RequestException as exc:
                log.warning("Taco Bell %s: %s", path, exc)
            finally:
                if self.delay:
                    time.sleep(self.delay)
