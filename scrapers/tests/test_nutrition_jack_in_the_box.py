"""
Tests for reading Jack in the Box's published nutrition sheet.

The fixture is the real word list — text plus x/y position — extracted from
the "2026 NUTRITION FACTS" PDF the chain's own API serves, recorded on
2026-08-04. It is the right-hand column block, which is where the awkward
cases live: wrapped names, section headings, and numbers inside names.

Tests run offline against it, so a redesign of the sheet fails the live run
rather than these.
"""

from __future__ import annotations

import json
from pathlib import Path

from foodeals.nutrition import PER_SERVING
from foodeals.nutrition.jack_in_the_box import (
    CALORIES,
    PROTEIN,
    SERVING_G,
    JackInTheBoxNutritionSource,
    energy_reconciles,
)

BLOCK = (640.0, 1296.0)
ROWS = json.loads(
    (Path(__file__).parent / "fixtures" / "jitb_nutrition_words.json").read_text(
        encoding="utf-8"
    )
)
WORDS = [word for row in ROWS for word in row]


def centres():
    rows = JackInTheBoxNutritionSource.rows_from_words(WORDS)
    return rows, JackInTheBoxNutritionSource.column_centres(rows, BLOCK)


def read_all() -> dict[str, dict[int, float]]:
    """Every item the fixture yields, name -> column values."""
    rows, cols = centres()
    out: dict[str, dict[int, float]] = {}
    pending = ""
    for row in rows:
        read = JackInTheBoxNutritionSource.read_row(row, BLOCK, cols)
        if read is None:
            continue
        name, values = read
        if CALORIES not in values and PROTEIN not in values:
            if name:
                pending = name
            continue
        name = name or pending
        pending = ""
        if any(ch.isalpha() for ch in name):  # as `facts_from_pdf` does
            out[name] = values
    return out


class TestColumnsAreLearnedNotAssumed:
    def test_thirteen_columns_are_found(self) -> None:
        _, cols = centres()
        assert cols is not None and len(cols) == 13

    def test_columns_are_ordered_and_evenly_spaced(self) -> None:
        _, cols = centres()
        gaps = [b - a for a, b in zip(cols, cols[1:])]
        assert all(gap > 0 for gap in gaps)
        assert max(gaps) - min(gaps) < 12

    def test_a_layout_with_no_complete_rows_returns_none(self) -> None:
        """Better to skip a block than to snap numbers to invented columns."""
        rows = JackInTheBoxNutritionSource.rows_from_words(WORDS)
        assert JackInTheBoxNutritionSource.column_centres(rows, (0.0, 10.0)) is None


class TestRowsSurviveTheLayout:
    def test_a_wrapped_name_keeps_its_numbers(self) -> None:
        """"Chicken Nuggets (4 pc.)" is on one line, its numbers on the next."""
        items = read_all()
        nuggets = [n for n in items if n.startswith("Chicken Nuggets (4")]
        assert nuggets, sorted(items)[:20]
        assert items[nuggets[0]][CALORIES] == 190
        assert items[nuggets[0]][PROTEIN] == 8

    def test_a_section_heading_is_not_glued_to_the_first_item(self) -> None:
        items = read_all()
        assert not any(name.startswith("Kids ") for name in items)
        assert any(name.startswith("Breakfast Jack") for name in items)

    def test_a_number_inside_a_name_is_not_a_value(self) -> None:
        """"- 16 oz" must not land in the serving-size column."""
        items = read_all()
        shakes = [n for n in items if "16 oz" in n or "16 fl" in n]
        for name in shakes:
            assert items[name].get(SERVING_G, 0) > 100, name

    def test_rows_are_never_split_into_fragments(self) -> None:
        """Sub-pixel `top` differences used to split one row into three.

        A fragment shows up as a row with calories but no protein or no
        serving weight, and it used to inherit the name above it.
        """
        for name, values in read_all().items():
            assert CALORIES in values, name
            assert PROTEIN in values, name
            assert SERVING_G in values, name
            assert any(ch.isalpha() for ch in name), name

    def test_the_sheet_prints_some_items_twice_and_that_is_collapsed(self) -> None:
        """"Chicken Nuggets (4 pc.)" is under Kids and again under sides.

        Identical numbers both times, so it is one item printed twice — not
        two products we would have to choose between.
        """
        from foodeals.nutrition.base import NutritionFact

        repeated = [
            NutritionFact(item_name="Chicken Nuggets (4 pc.)", calories=190, protein_g=8),
            NutritionFact(item_name="Chicken Nuggets (4 pc.)", calories=190, protein_g=8),
        ]
        assert len(JackInTheBoxNutritionSource._drop_repeated_rows(repeated)) == 1

    def test_a_shared_name_with_different_numbers_is_kept_for_the_writer(self) -> None:
        """Kids and regular Breakfast Jack differ, so neither may be guessed."""
        from foodeals.nutrition.base import NutritionFact

        rival = [
            NutritionFact(item_name="Breakfast Jack", calories=410, protein_g=16),
            NutritionFact(item_name="Breakfast Jack", calories=350, protein_g=16),
        ]
        assert len(JackInTheBoxNutritionSource._drop_repeated_rows(rival)) == 2


class TestKnownValues:
    """Spot checks against what Jack in the Box prints on the sheet."""

    def test_chocolate_overload_cake(self) -> None:
        items = read_all()
        row = next(v for k, v in items.items() if k.startswith("Chocolate Overload"))
        assert (row[SERVING_G], row[CALORIES], row[PROTEIN]) == (93, 300, 4)

    def test_new_york_style_cheesecake(self) -> None:
        items = read_all()
        row = next(v for k, v in items.items() if "Cheesecake" in k)
        assert (row[CALORIES], row[PROTEIN]) == (310, 7)


class TestEnergyReconciles:
    """The check that catches a column snap landing one place out.

    Calories and macros are separate columns of the same row, so they can be
    read against each other — this source is the only one that can check
    itself.
    """

    def test_a_real_row_reconciles(self) -> None:
        # Ultimate Cheeseburger: 840 kcal, 47 p, 31 c, 59 f
        assert energy_reconciles(840, 47, 31, 59)

    def test_a_shifted_column_does_not(self) -> None:
        """Protein read from the sugars column instead."""
        assert not energy_reconciles(840, 5, 31, 3)

    def test_a_row_that_fails_is_not_returned(self) -> None:
        assert (
            JackInTheBoxNutritionSource.fact_from_row(
                "Nonsense", {CALORIES: 590.0, PROTEIN: 28.0, 9: 0.0, 3: 8.0}
            )
            is None
        )

    def test_small_items_are_not_reconciled(self) -> None:
        """A 40 kcal cheese slice cannot be reconstructed from rounded macros."""
        assert energy_reconciles(40, 2, 0, 3)

    def test_a_good_row_becomes_a_per_serving_fact(self) -> None:
        fact = JackInTheBoxNutritionSource.fact_from_row(
            "Ultimate Cheeseburger",
            {SERVING_G: 254.0, CALORIES: 840.0, 3: 59.0, 9: 31.0, PROTEIN: 47.0},
        )
        assert fact is not None
        assert fact.basis == PER_SERVING
        assert fact.protein_g == 47
        assert fact.serving_size_g == 254
        assert fact.is_rankable
