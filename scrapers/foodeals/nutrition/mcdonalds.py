"""
McDonald's US published nutrition.

Three steps, all public and unauthenticated:

1. `/us/en-us/full-menu.html` lists product page links.
2. Each product page carries `data-product-id="200463"` on `#page-root`.
3. `/dnaapp/itemDetails?country=US&language=en&item=<id>` returns the item,
   including a `nutrient_facts.nutrient` list.

Each nutrient entry carries both bases:

    {"nutrient_name_id": "protein", "value": "25",
     "hundred_g_per_product": "11.5", "uom": "g"}

`value` is per serving; `hundred_g_per_product` is per 100 g. The database
held 11.8 g for the Big Mac — the per-100 g figure — against a per-item
price. This reads `value`.
"""

from __future__ import annotations

import logging
import re
import time
from typing import Any, Iterator

import requests

from .base import PER_SERVING, ChainNutritionSource, NutritionFact

log = logging.getLogger(__name__)

MENU_URL = "https://www.mcdonalds.com/us/en-us/full-menu.html"
PRODUCT_URL = "https://www.mcdonalds.com{path}"
ITEM_DETAILS_URL = (
    "https://www.mcdonalds.com/dnaapp/itemDetails"
    "?country=US&language=en&showLiveData=true&item={item_id}"
)

_PRODUCT_LINK_RE = re.compile(r'href="(/us/en-us/product/[^"]+\.html)"')
_PRODUCT_ID_RE = re.compile(r'data-product-id="(\d+)"')

# `nutrient_name_id` values we keep. The names are stable; the display `name`
# is not ("Calories" vs "Energy" by locale).
_CALORIES = "calories"
_PROTEIN = "protein"
_CARBS = "carbohydrates"
_FAT = "fat"


def _number(raw: Any) -> float | None:
    """Parse a nutrient value. Returns None for `{}`, "", "N/A" and friends."""
    if raw is None or isinstance(raw, (dict, list)):
        return None
    text = str(raw).strip().replace(",", "")
    if not text:
        return None
    match = re.search(r"-?\d+(?:\.\d+)?", text)
    return float(match.group()) if match else None


class McDonaldsNutritionSource(ChainNutritionSource):
    chain_slug = "mcdonalds"
    chain_name = "McDonald's"

    def __init__(self, *, delay: float = 0.3, limit: int | None = None) -> None:
        #: Politeness gap between requests. The menu is ~150 items.
        self.delay = delay
        #: Cap the number of items, for smoke tests.
        self.limit = limit
        self._session = requests.Session()
        self._session.headers.update(
            {"User-Agent": self.user_agent, "Accept-Language": "en-US,en;q=0.9"}
        )

    # -- fetch steps ---------------------------------------------------

    def product_paths(self) -> list[str]:
        response = self._session.get(MENU_URL, timeout=30)
        response.raise_for_status()
        seen: dict[str, None] = {}
        for path in _PRODUCT_LINK_RE.findall(response.text):
            seen.setdefault(path, None)
        return list(seen)

    def product_id(self, path: str) -> str | None:
        response = self._session.get(PRODUCT_URL.format(path=path), timeout=30)
        response.raise_for_status()
        match = _PRODUCT_ID_RE.search(response.text)
        return match.group(1) if match else None

    def item_payload(self, item_id: str) -> dict[str, Any] | None:
        response = self._session.get(
            ITEM_DETAILS_URL.format(item_id=item_id), timeout=30
        )
        response.raise_for_status()
        body = response.json()
        if "item" not in body:
            log.warning("McDonald's itemDetails %s: %s", item_id, body.get("error"))
            return None
        return body["item"]

    # -- parsing -------------------------------------------------------

    @staticmethod
    def fact_from_payload(item: dict[str, Any], item_id: str = "") -> NutritionFact | None:
        """Build a per-serving fact from one `itemDetails` payload."""
        name = (item.get("item_name") or "").strip()
        if not name:
            return None

        facts = (item.get("nutrient_facts") or {}).get("nutrient") or []
        values: dict[str, float | None] = {}
        for entry in facts:
            key = (entry.get("nutrient_name_id") or "").lower()
            if key in (_CALORIES, _PROTEIN, _CARBS, _FAT):
                # `value` is per serving. `hundred_g_per_product` is not.
                values[key] = _number(entry.get("value"))

        if _CALORIES not in values and _PROTEIN not in values:
            return None

        return NutritionFact(
            item_name=name,
            calories=values.get(_CALORIES),
            protein_g=values.get(_PROTEIN),
            carbs_g=values.get(_CARBS),
            fat_g=values.get(_FAT),
            serving_size_g=_number(item.get("default_size_serving")),
            basis=PER_SERVING,
            source_url=ITEM_DETAILS_URL.format(item_id=item_id),
            chain_item_id=str(item_id),
        )

    # -- driver --------------------------------------------------------

    def iter_facts(self) -> Iterator[NutritionFact]:
        paths = self.product_paths()
        if self.limit:
            paths = paths[: self.limit]
        log.info("McDonald's: %d product pages", len(paths))

        for path in paths:
            try:
                item_id = self.product_id(path)
                if not item_id:
                    log.warning("no data-product-id on %s", path)
                    continue
                payload = self.item_payload(item_id)
                if payload is None:
                    continue
                fact = self.fact_from_payload(payload, item_id)
                if fact is not None:
                    yield fact
            except requests.RequestException as exc:
                log.warning("McDonald's %s: %s", path, exc)
            finally:
                if self.delay:
                    time.sleep(self.delay)
