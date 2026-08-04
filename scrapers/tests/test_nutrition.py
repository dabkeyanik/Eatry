"""Tests for chain-published nutrition.

The fixture is a real `itemDetails` payload recorded from mcdonalds.com on
2026-08-04, trimmed to the nutrients we read. Tests run offline against it, so
a McDonald's redesign fails the live smoke test rather than these.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from foodeals.nutrition import (
    PER_100G,
    PER_SERVING,
    McDonaldsNutritionSource,
    NutritionFact,
)

FIXTURE = json.loads(
    (Path(__file__).parent / "fixtures" / "mcdonalds_item_details.json").read_text(
        encoding="utf-8"
    )
)


class TestMcDonaldsParsing:
    def test_reads_per_serving_not_per_100g(self) -> None:
        """The bug in one assertion.

        The database held 257 kcal / 11.8 g for the Big Mac, which is the
        per-100 g figure. The chain publishes 580 / 25 per serving.
        """
        entry = FIXTURE["big_mac"]
        fact = McDonaldsNutritionSource.fact_from_payload(
            entry["item"], entry["item_id"]
        )
        assert fact is not None
        assert fact.item_name == "Big Mac"
        assert fact.basis == PER_SERVING
        assert fact.calories == 580
        assert fact.protein_g == 25

        # The per-100 g values must not leak through.
        assert fact.calories != pytest.approx(267.8, abs=1)
        assert fact.protein_g != pytest.approx(11.5, abs=0.5)

    def test_beats_what_the_database_holds(self) -> None:
        entry = FIXTURE["big_mac"]
        fact = McDonaldsNutritionSource.fact_from_payload(
            entry["item"], entry["item_id"]
        )
        stored_calories, stored_protein = 257.0, 11.8
        assert fact.calories > stored_calories * 2
        assert fact.protein_g > stored_protein * 2

    def test_dairy_drink_keeps_its_protein(self) -> None:
        """A large caramel frappe really does carry protein."""
        entry = FIXTURE["frappe_caramel_large"]
        fact = McDonaldsNutritionSource.fact_from_payload(
            entry["item"], entry["item_id"]
        )
        assert fact.item_name.startswith("Frappe")
        assert fact.protein_g == 11
        assert fact.is_rankable

    def test_records_provenance(self) -> None:
        entry = FIXTURE["big_mac"]
        fact = McDonaldsNutritionSource.fact_from_payload(
            entry["item"], entry["item_id"]
        )
        assert fact.chain_item_id == "200463"
        assert "itemDetails" in fact.source_url

    def test_payload_without_a_name_is_skipped(self) -> None:
        assert McDonaldsNutritionSource.fact_from_payload({"item_name": ""}) is None

    def test_payload_without_nutrients_is_skipped(self) -> None:
        assert (
            McDonaldsNutritionSource.fact_from_payload(
                {"item_name": "Mystery", "nutrient_facts": {"nutrient": []}}
            )
            is None
        )

    def test_empty_dict_values_parse_as_none(self) -> None:
        """The API uses `{}` for absent values, which float() chokes on."""
        fact = McDonaldsNutritionSource.fact_from_payload(
            {
                "item_name": "Odd Item",
                "nutrient_facts": {
                    "nutrient": [
                        {"nutrient_name_id": "calories", "value": "100"},
                        {"nutrient_name_id": "protein", "value": {}},
                    ]
                },
            }
        )
        assert fact.calories == 100
        assert fact.protein_g is None
        assert not fact.is_rankable


class TestBasis:
    def test_per_100g_is_not_rankable(self) -> None:
        fact = NutritionFact(
            item_name="Big Mac", calories=267.8, protein_g=11.5, basis=PER_100G
        )
        assert not fact.is_rankable

    def test_conversion_needs_a_serving_weight(self) -> None:
        fact = NutritionFact(
            item_name="Big Mac", calories=267.8, protein_g=11.5, basis=PER_100G
        )
        with pytest.raises(ValueError, match="no serving weight"):
            fact.to_per_serving()

    def test_conversion_with_a_serving_weight(self) -> None:
        fact = NutritionFact(
            item_name="Big Mac",
            calories=267.8,
            protein_g=11.5,
            serving_size_g=217,
            basis=PER_100G,
        )
        converted = fact.to_per_serving()
        assert converted.basis == PER_SERVING
        assert converted.calories == pytest.approx(581, abs=2)
        assert converted.protein_g == pytest.approx(25, abs=0.5)
        assert converted.is_rankable

    def test_per_serving_conversion_is_a_no_op(self) -> None:
        fact = NutritionFact(item_name="X", calories=100, protein_g=5)
        assert fact.to_per_serving() is fact

    def test_unknown_basis_is_rejected(self) -> None:
        with pytest.raises(ValueError, match="unknown basis"):
            NutritionFact(item_name="X", calories=1, protein_g=1, basis="per_ounce")
