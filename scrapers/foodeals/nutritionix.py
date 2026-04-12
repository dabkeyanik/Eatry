"""
nutritionix.py — USDA FoodData Central client for nutrition enrichment.

Add to backend/.env:
    USDA_API_KEY=your_key_here

Free API key: https://fdc.nal.usda.gov/api-guide.html

Note: USDA SR Legacy data for fast food chains is reported per 100g, not per serving.
Values are stored as-is (per 100g). Rankings by protein/$ are still valid for
items of similar size; serving-size scaling can be added later.
"""

from __future__ import annotations

import logging
import os
import time
from pathlib import Path

import requests
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / "backend" / ".env", override=False)

log = logging.getLogger(__name__)

_BASE_URL = "https://api.nal.usda.gov/fdc/v1"

# USDA nutrient IDs
_NUTRIENT_CALORIES = 1008
_NUTRIENT_PROTEIN  = 1003
_NUTRIENT_CARBS    = 1005
_NUTRIENT_FAT      = 1004


class NutritionixClient:
    """
    Wrapper around the USDA FoodData Central API.
    Named NutritionixClient to avoid touching the rest of the codebase.
    """

    def __init__(self) -> None:
        self.api_key = os.environ.get("USDA_API_KEY", "").strip()
        if not self.api_key:
            raise RuntimeError(
                "USDA_API_KEY not set. Add it to backend/.env. "
                "Get a free key at https://fdc.nal.usda.gov/api-guide.html"
            )

    def get_nutrition(
        self,
        item_name: str,
        brand: str = "",
        delay: float = 0.25,
    ) -> dict | None:
        """
        Look up nutrition for a named item.

        For chains like McDonald's, the USDA SR Legacy database uses the format
        "MCDONALD'S, BIG MAC" — so we try a branded query first, then fall back
        to a prefixed query using the brand name.

        Returns a dict with keys: calories, protein_g, carbs_g, fat_g, serving_size_g.
        Returns None if not found or on API error.
        """
        try:
            result = None

            # Try "BRAND, ITEM" format (matches SR Legacy records)
            if brand:
                result = self._search(f"{brand.upper()}, {item_name}")

            # Fall back to plain item name
            if result is None:
                result = self._search(item_name)

            return result

        except requests.RequestException as exc:
            log.warning("USDA API error for %r: %s", item_name, exc)
            return None
        finally:
            if delay:
                time.sleep(delay)

    def _search(self, query: str) -> dict | None:
        params = {
            "query": query,
            "pageSize": 5,
            "api_key": self.api_key,
        }
        resp = requests.get(f"{_BASE_URL}/foods/search", params=params, timeout=15)
        resp.raise_for_status()

        foods = resp.json().get("foods", [])
        if not foods:
            log.warning("USDA: no result for %r", query)
            return None

        # Prefer exact/close matches that have all four nutrient values
        for food in foods:
            nutrients = {n["nutrientId"]: n["value"] for n in food.get("foodNutrients", [])}
            if all(nutrients.get(nid) is not None for nid in [
                _NUTRIENT_CALORIES, _NUTRIENT_PROTEIN, _NUTRIENT_CARBS, _NUTRIENT_FAT
            ]):
                return {
                    "calories":       nutrients[_NUTRIENT_CALORIES],
                    "protein_g":      nutrients[_NUTRIENT_PROTEIN],
                    "carbs_g":        nutrients[_NUTRIENT_CARBS],
                    "fat_g":          nutrients[_NUTRIENT_FAT],
                    "serving_size_g": food.get("servingSize"),
                }

        log.warning("USDA: no complete nutrition record for %r", query)
        return None
