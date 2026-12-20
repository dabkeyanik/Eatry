"""
usda_client.py — USDA FoodData Central client for nutrition enrichment.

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
import re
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

# Words excluded from overlap matching (too generic to be meaningful)
_STOP_WORDS = {
    "a", "an", "and", "at", "by", "for", "from", "in", "of", "on",
    "or", "the", "to", "with", "hot", "cold", "fresh", "size",
    "regular", "large", "small", "medium", "value", "premium",
    "new", "original", "classic", "style",
}
_WORD_RE = re.compile(r"[a-z0-9]+")


def _meaningful_words(text: str) -> set[str]:
    return {w for w in _WORD_RE.findall(text.lower()) if w not in _STOP_WORDS and len(w) > 1}


# Consecutive request failures after which the client stops calling USDA for
# the rest of the run. In 2026-12 the FDC search endpoint answered every
# request with 400 (even USDA's own DEMO_KEY), and each menu run spent
# hundreds of calls and log lines on it. USDA figures are only a fallback —
# nothing ranks on them — so a dead API must not slow or drown a price run.
_MAX_CONSECUTIVE_FAILURES = 5


class USDAClient:
    def __init__(self) -> None:
        self.api_key = os.environ.get("USDA_API_KEY", "").strip()
        self._failures = 0
        self.disabled = False
        if not self.api_key:
            # Not fatal: the menu scrape's job is items and prices. USDA's
            # per-item numbers are a fallback that never ranks.
            log.warning(
                "USDA_API_KEY not set — skipping USDA fallback nutrition. "
                "Get a free key at https://fdc.nal.usda.gov/api-guide.html"
            )
            self.disabled = True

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
        if self.disabled:
            return None

        # Words from item name only (no brand) — used for match quality checks
        item_words = _meaningful_words(item_name)

        try:
            result = None

            # Try "BRAND, ITEM" format (matches SR Legacy records)
            if brand:
                result = self._search(f"{brand.upper()}, {item_name}", item_words)

            # Fall back to plain item name
            if result is None:
                result = self._search(item_name, item_words)

            self._failures = 0
            return result

        except requests.RequestException as exc:
            self._failures += 1
            log.warning("USDA API error for %r: %s", item_name, exc)
            if self._failures >= _MAX_CONSECUTIVE_FAILURES:
                self.disabled = True
                log.warning(
                    "USDA: %d failures in a row — skipping USDA for the rest of "
                    "this run. Items and prices are still written.",
                    self._failures,
                )
            return None
        finally:
            if delay:
                time.sleep(delay)

    def _search(self, query: str, item_words: set[str]) -> dict | None:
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

        for food in foods:
            desc = food.get("description", "")

            # Quality check: require ≥60% of the item's meaningful words to appear
            # in the matched description. This uses item_words (brand-free) so the
            # brand name alone can't satisfy the check.
            if item_words:
                overlap = item_words & _meaningful_words(desc)
                if len(overlap) / len(item_words) < 0.6:
                    log.debug("USDA: low overlap (%.0f%%) skipping %r for %r",
                              100 * len(overlap) / len(item_words), desc, query)
                    continue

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
