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
    check_ranking_eligibility,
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

    def test_a_normal_item_over_2500_kcal_is_still_an_error(self) -> None:
        report = check_nutrition_row(
            {
                "name": "Absurd Burger Tower",
                "item_kind": "entree",
                "is_beverage": False,
                "calories": 2600,
                "protein_g": 80,
            }
        )
        assert "calories_out_of_range" in error_rules(report)

    def test_a_whole_pizza_over_2500_kcal_passes(self) -> None:
        # Found 2026-08-14: a real, hand-verified whole Medium Parmesan
        # Stuffed Crust 2-topping pizza (summed from Domino's own PDF,
        # nutrition/dominos_pizza.py) is 2960 kcal -- a real number for a
        # whole 8-slice pie, not implausible data, but the single-item
        # ceiling (built for one serving, not a shareable pizza) rejected
        # it before this exception existed.
        report = check_nutrition_row(
            {
                "name": "Medium Parmesan Stuffed Crust Pepperoni & Italian Sausage Pizza",
                "item_kind": "entree",
                "is_beverage": False,
                "calories": 2960,
                "protein_g": 112,
            }
        )
        assert report.ok, report.summary()

    def test_a_whole_pizza_still_has_a_ceiling(self) -> None:
        report = check_nutrition_row(
            {
                "name": "Absurd Pizza",
                "item_kind": "entree",
                "is_beverage": False,
                "calories": 4500,
                "protein_g": 100,
            }
        )
        assert "calories_out_of_range" in error_rules(report)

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

    def test_an_accented_dairy_drink_may_also_carry_protein(self) -> None:
        """The real, scraped name — "Frappé", not "Frappe".

        This check is a plain substring test, not a normalized token match,
        so the accent alone used to be enough to miss the dairy exception and
        quarantine 7 g of genuine McCafe protein as implausible.
        """
        report = check_nutrition_row(
            {
                "name": "McCafé Caramel Frappé",
                "item_kind": "beverage",
                "is_beverage": True,
                "calories": 420,
                "protein_g": 7,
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


class TestRankingEligibility:
    """Taco Bell's "Sauces & Extras" shelf, as stored on 2026-08-04.

    The classifier reads names, so it kept two of these four in the ranking
    and dropped the other two, purely on whether the word "Sauce" appears.
    """

    SHELF = [
        {
            "name": "Avocado Ranch Sauce", "category": "Sauces & Extras",
            "item_kind": "sauce", "is_food": False,
            "protein_ranking_eligible": False,
        },
        {
            "name": "Spicy Ranch", "category": "Sauces & Extras",
            "item_kind": "unknown", "is_food": True,
            "protein_ranking_eligible": True,
        },
        {
            "name": "Reduced-Fat Sour Cream", "category": "Sauces & Extras",
            "item_kind": "unknown", "is_food": True,
            "protein_ranking_eligible": True,
        },
        {
            "name": "Chicken Chipotle Melt", "category": "Sauces & Extras",
            "item_kind": "entree", "is_food": True,
            "protein_ranking_eligible": True,
        },
    ]

    def test_flags_the_condiments_the_name_rule_missed(self) -> None:
        report = check_ranking_eligibility(self.SHELF)
        flagged = {f.subject for f in report.findings}
        assert "Spicy Ranch" in flagged
        assert "Reduced-Fat Sour Cream" in flagged

    def test_does_not_flag_what_is_already_ineligible(self) -> None:
        report = check_ranking_eligibility(self.SHELF)
        assert "Avocado Ranch Sauce" not in {f.subject for f in report.findings}

    def test_flags_but_does_not_condemn_a_real_entree_in_a_sauce_category(
        self,
    ) -> None:
        """The category is sometimes the thing that is wrong.

        Taco Bell genuinely files Chicken Chipotle Melt under Sauces & Extras.
        Demoting on category alone would delete a real entree from the
        ranking, so this is a warning for a human — never an error.
        """
        report = check_ranking_eligibility(self.SHELF)
        assert "Chicken Chipotle Melt" in {f.subject for f in report.findings}
        assert report.ok
        assert {f.severity for f in report.findings} == {WARN}

    def test_ordinary_food_is_left_alone(self) -> None:
        report = check_ranking_eligibility(
            [
                {
                    "name": "Bean Burrito", "category": "Burritos",
                    "item_kind": "entree", "is_food": True,
                    "protein_ranking_eligible": True,
                },
                {
                    "name": "Ranch Snack Wrap", "category": "Chicken & Fish",
                    "item_kind": "entree", "is_food": True,
                    "protein_ranking_eligible": True,
                },
            ]
        )
        assert not report.findings

    def test_a_missing_category_is_not_an_accusation(self) -> None:
        report = check_ranking_eligibility(
            [
                {
                    "name": "Mystery Item", "category": None,
                    "item_kind": "unknown", "is_food": True,
                    "protein_ranking_eligible": True,
                }
            ]
        )
        assert not report.findings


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
