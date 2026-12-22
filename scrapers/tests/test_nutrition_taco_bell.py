"""
Tests for Taco Bell's published nutrition.

The label fixture is a real Nutritionix panel recorded from the URL Taco
Bell's own product page links to, on 2026-08-04. Tests run offline against
it, so a Taco Bell redesign fails the live run rather than these.
"""

from __future__ import annotations

import json
from pathlib import Path

from foodeals.nutrition import PER_SERVING, TacoBellNutritionSource
from foodeals.nutrition.taco_bell import _next_data

FIXTURES = Path(__file__).parent / "fixtures"
LABEL = (FIXTURES / "tacobell_nutrition_label.js").read_text(encoding="utf-8")


def values_from(body: str) -> dict[str, float | None]:
    """The parsing half of `label_values`; the fetch half is exercised live."""
    from foodeals.nutrition.taco_bell import _LABEL_VALUE_RE, _number

    return {m.group(1): _number(m.group(2)) for m in _LABEL_VALUE_RE.finditer(body)}


class TestLabelParsing:
    def test_reads_the_panel(self) -> None:
        fact = TacoBellNutritionSource.fact_from_label(
            values_from(LABEL),
            item_name="Crispy Chicken Chipotle Bacon Melt Burrito",
            displayed_calories=700,
            chain_item_id="1112751",
        )
        assert fact is not None
        assert fact.basis == PER_SERVING
        assert fact.calories == 696.9
        assert fact.protein_g == 26.7
        assert fact.carbs_g == 60.3
        assert fact.fat_g == 38.9
        assert fact.is_rankable

    def test_keeps_the_serving_weight(self) -> None:
        """The weight is what makes a per-100 g value convertible at all."""
        fact = TacoBellNutritionSource.fact_from_label(
            values_from(LABEL), item_name="Burrito", displayed_calories=700
        )
        assert fact.serving_size_g == 244.3

    def test_an_empty_label_yields_nothing(self) -> None:
        assert (
            TacoBellNutritionSource.fact_from_label({}, item_name="Mystery") is None
        )


class TestTheDisplayedCaloriesAreTheCheck:
    """Taco Bell links out to a vendor by id, so the page is the control.

    A label fetched for the wrong id would carry a complete, plausible,
    entirely unrelated panel — which is exactly the failure that is
    invisible without a second source to compare against.
    """

    def test_a_label_for_another_item_is_refused(self) -> None:
        fact = TacoBellNutritionSource.fact_from_label(
            values_from(LABEL),
            item_name="Cinnamon Twists",
            displayed_calories=170,  # the label says ~697
        )
        assert fact is None

    def test_exact_agreement_passes(self) -> None:
        """What a correct link looks like: both figures off one record."""
        fact = TacoBellNutritionSource.fact_from_label(
            values_from(LABEL),
            item_name="Crispy Chicken Chipotle Bacon Melt Burrito",
            displayed_calories=696.9351,
        )
        assert fact is not None

    def test_recipe_drift_is_tolerated(self) -> None:
        """Chicken Fajita Nacho Fries, live on 2026-08-04: 542.8 vs 504.0.

        7% apart, on a real product whose two figures were updated at
        different times. Discarding it would lose a correct item.
        """
        fact = TacoBellNutritionSource.fact_from_label(
            values_from(LABEL),
            item_name="Crispy Chicken Chipotle Bacon Melt Burrito",
            displayed_calories=650,  # ~7% under the label's 696.9
        )
        assert fact is not None

    def test_a_mislink_on_a_tiny_item_is_still_caught(self) -> None:
        """0 kcal against 45 is a percentage the absolute floor must not hide."""
        assert (
            TacoBellNutritionSource.fact_from_label(
                {"valueCalories": 0.0, "valueProteins": 0.0},
                item_name="Jalapeño Citrus Salsa Sauce Packet",
                displayed_calories=45,
            )
            is None
        )

    def test_rounding_near_zero_is_not_a_mislink(self) -> None:
        fact = TacoBellNutritionSource.fact_from_label(
            {"valueCalories": 0.0, "valueProteins": 0.0},
            item_name="Diet Pepsi",
            displayed_calories=2,
        )
        assert fact is not None

    def test_no_displayed_calories_means_no_check(self) -> None:
        fact = TacoBellNutritionSource.fact_from_label(
            values_from(LABEL), item_name="Burrito", displayed_calories=None
        )
        assert fact is not None


class TestNextData:
    def test_missing_blob_is_not_an_exception(self) -> None:
        assert _next_data("<html><body>nope</body></html>") is None

    def test_malformed_blob_is_not_an_exception(self) -> None:
        html = (
            '<script id="__NEXT_DATA__" type="application/json">{not json}</script>'
        )
        assert _next_data(html) is None

    def test_reads_a_well_formed_blob(self) -> None:
        payload = {"props": {"pageProps": {"product": {"name": "Bean Burrito"}}}}
        html = (
            '<script id="__NEXT_DATA__" type="application/json">'
            + json.dumps(payload)
            + "</script>"
        )
        assert _next_data(html) == payload


class TestProductsFallback:
    """`/food` lists bare product codes since December 2026; the category
    pages still carry the products with their page paths."""

    @staticmethod
    def _blob(page_props: dict) -> dict:
        return {"props": {"pageProps": page_props}}

    def _source(self, pages: dict[str, dict]) -> TacoBellNutritionSource:
        source = TacoBellNutritionSource(delay=0)
        source._page_data = lambda url: pages.get(url)  # type: ignore[method-assign]
        return source

    def test_reads_category_pages_when_food_lists_codes(self) -> None:
        site = "https://www.tacobell.com/food"
        food = self._blob({"menuCategoryProps": {"menuProductCategories": [
            {"code": "burritos", "products": [{"code": "1"}, {"code": "2"}]},
            {"code": "best-sellers", "products": [{"code": "1"}]},
        ]}})
        burritos = self._blob({"products": [
            {"code": "1", "url": "/food/burritos/bean-burrito", "name": "Bean Burrito"},
            {"code": "2", "url": "/food/burritos/beefy-5-layer", "name": "Beefy 5-Layer"},
        ]})
        best = self._blob({"products": [
            {"code": "1", "url": "/food/burritos/bean-burrito", "name": "Bean Burrito"},
        ]})
        source = self._source({site: food, f"{site}/burritos": burritos, f"{site}/best-sellers": best})
        paths = sorted(p["url"] for p in source.products())
        assert paths == ["/food/burritos/bean-burrito", "/food/burritos/beefy-5-layer"]

    def test_uses_food_page_when_it_still_has_paths(self) -> None:
        site = "https://www.tacobell.com/food"
        food = self._blob({"menuCategoryProps": {"menuProductCategories": [
            {"code": "tacos", "products": [{"code": "9", "url": "/food/tacos/crunchy-taco"}]},
        ]}})
        source = self._source({site: food})
        assert [p["url"] for p in source.products()] == ["/food/tacos/crunchy-taco"]

