"""Tests for the plausibility rules.

Cases are drawn from real production rows on 2026-08-03. Each one is something
that shipped to users because nothing checked it.
"""

from __future__ import annotations

from foodeals.verification import (
    ERROR,
    WARN,
    check_deal_is_rankable,
    check_deal_source,
    check_nutrition_basis,
    check_nutrition_fanout,
    check_nutrition_row,
    check_source_yield,
    verify_brand_menu,
)


def rules(report) -> set[str]:
    return {f.rule for f in report.findings}


def error_rules(report) -> set[str]:
    return {f.rule for f in report.errors}


class TestNutritionRow:
    def test_coffee_with_protein_is_an_error(self) -> None:
        """Wendy's "Hot Coffee" stored 16.5 g protein in production."""
        report = check_nutrition_row(
            {
                "name": "Hot Coffee (Regular or Decaf)",
                "item_kind": "beverage",
                "is_beverage": True,
                "calories": 326,
                "protein_g": 16.5,
            }
        )
        assert "beverage_protein" in error_rules(report)
        assert not report.ok

    def test_condiment_with_protein_is_an_error(self) -> None:
        """"Creamy Ranch Sauce" ranked #1 by protein per dollar."""
        report = check_nutrition_row(
            {
                "name": "Creamy Ranch Sauce",
                "item_kind": "sauce",
                "is_beverage": False,
                "calories": 275,
                "protein_g": 11.5,
            }
        )
        assert "condiment_protein" in error_rules(report)

    def test_a_real_burger_passes(self) -> None:
        report = check_nutrition_row(
            {
                "name": "Big Mac",
                "item_kind": "entree",
                "is_beverage": False,
                "calories": 563,
                "protein_g": 26,
            }
        )
        assert report.ok, report.summary()

    def test_a_shake_may_have_protein(self) -> None:
        report = check_nutrition_row(
            {
                "name": "Chocolate Shake",
                "item_kind": "shake",
                "is_beverage": True,
                "calories": 620,
                "protein_g": 13,
            }
        )
        assert report.ok, report.summary()

    def test_protein_cannot_exceed_energy(self) -> None:
        report = check_nutrition_row(
            {
                "name": "Impossible Item",
                "item_kind": "entree",
                "is_beverage": False,
                "calories": 50,
                "protein_g": 40,
            }
        )
        assert "protein_exceeds_energy" in error_rules(report)

    def test_a_dairy_drink_may_carry_protein(self) -> None:
        """McDonald's publishes 11 g for a large caramel frappe.

        Rejecting the chain's own correct number is the false positive that
        gets a verification layer turned off.
        """
        report = check_nutrition_row(
            {
                "name": "Frappe Caramel (Large)",
                "item_kind": "beverage",
                "is_beverage": True,
                "calories": 650,
                "protein_g": 11,
            }
        )
        assert report.ok, report.summary()

    def test_a_black_coffee_may_not(self) -> None:
        report = check_nutrition_row(
            {
                "name": "Premium Roast Coffee",
                "item_kind": "beverage",
                "is_beverage": True,
                "calories": 270,
                "protein_g": 13.49,
            }
        )
        assert "beverage_protein" in error_rules(report)

    def test_diet_soda_is_fine(self) -> None:
        report = check_nutrition_row(
            {
                "name": "Coke Zero",
                "item_kind": "beverage",
                "is_beverage": True,
                "calories": 0,
                "protein_g": 0,
            }
        )
        assert report.ok


class TestFanout:
    def test_sixteen_items_sharing_one_tuple(self) -> None:
        """The real McDonald's case: one lookup applied to sixteen items."""
        items = [
            {"name": f"Item {i}", "calories": 270, "protein_g": 13.49}
            for i in range(16)
        ]
        report = check_nutrition_fanout(items)
        assert "nutrition_fanout" in error_rules(report)

    def test_two_items_sharing_is_allowed(self) -> None:
        items = [
            {"name": "Hamburger", "calories": 250, "protein_g": 12},
            {"name": "Hamburger (combo)", "calories": 250, "protein_g": 12},
        ]
        assert check_nutrition_fanout(items).ok

    def test_zero_calorie_drinks_do_not_trip_it(self) -> None:
        items = [
            {"name": f"Diet {i}", "calories": 0, "protein_g": 0} for i in range(10)
        ]
        assert check_nutrition_fanout(items).ok


class TestNutritionBasis:
    def test_per_100g_menu_is_detected(self) -> None:
        """Production values: a whole menu clustered at 200-300 kcal."""
        items = [{"name": f"Item {i}", "calories": 220 + i} for i in range(60)]
        report = check_nutrition_basis(items, "mcdonald_s")
        assert "nutrition_per_100g" in error_rules(report)

    def test_a_real_per_serving_menu_passes(self) -> None:
        items = [{"name": f"Item {i}", "calories": 150 + i * 20} for i in range(60)]
        report = check_nutrition_basis(items, "mcdonald_s")
        assert report.ok, report.summary()

    def test_too_few_items_to_judge(self) -> None:
        items = [{"name": "Item", "calories": 250}]
        assert check_nutrition_basis(items, "tiny_brand").ok


class TestDealSource:
    def test_malaysia_is_rejected(self) -> None:
        """37 Burger King "deals" came from burgerking.com.my."""
        report = check_deal_source(
            {
                "title": "Coupon UD38",
                "source_url": "https://www.burgerking.com.my/offer/coupon",
            }
        )
        assert "deal_foreign_domain" in error_rules(report)

    def test_us_source_passes(self) -> None:
        report = check_deal_source(
            {
                "title": "$1 off Premium Combo",
                "source_url": "https://www.wendys.com/offers-coupons",
            }
        )
        assert report.ok


class TestDealRankability:
    def test_offer_naming_no_item_is_flagged(self) -> None:
        report = check_deal_is_rankable(
            {"title": "Wanna save $$? Do it with McValue", "deal_items": []}
        )
        assert "deal_no_items" in rules(report)

    def test_item_specific_deal_passes(self) -> None:
        report = check_deal_is_rankable(
            {
                "title": "$1 McChicken",
                "deal_items": [{"item_name_text": "McChicken"}],
                "effective_price_amount": 1.0,
            }
        )
        assert report.ok


class TestSourceYield:
    def test_going_to_zero_is_an_error(self) -> None:
        report = check_source_yield(
            source="wendys/offers_coupons", current_count=0, previous_count=4
        )
        assert "source_went_empty" in error_rules(report)

    def test_a_halving_is_a_warning(self) -> None:
        report = check_source_yield(
            source="burger_king/coupons", current_count=4, previous_count=37
        )
        assert "source_yield_drop" in rules(report)
        assert report.ok  # warn, not error

    def test_steady_yield_passes(self) -> None:
        report = check_source_yield(
            source="mcdonalds/deals", current_count=5, previous_count=5
        )
        assert report.ok


class TestBrandRollup:
    def test_verify_brand_menu_collects_everything(self) -> None:
        items = [
            {
                "name": "Hot Coffee",
                "item_kind": "beverage",
                "is_beverage": True,
                "calories": 326,
                "protein_g": 16.5,
            },
            {
                "name": "Big Mac",
                "item_kind": "entree",
                "is_beverage": False,
                "calories": 257,
                "protein_g": 11.8,
            },
        ]
        report = verify_brand_menu("mcdonald_s", items)
        assert "beverage_protein" in error_rules(report)
        assert not report.ok
