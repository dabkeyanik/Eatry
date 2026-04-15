from __future__ import annotations

import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRAPERS_ROOT = ROOT / "scrapers"
if str(SCRAPERS_ROOT) not in sys.path:
    sys.path.insert(0, str(SCRAPERS_ROOT))

from foodeals.deal_linker import (  # noqa: E402
    BaseDealEngine,
    DealComponent,
    MenuItemSnapshot,
    normalize_menu_text,
)


class HarnessEngine(BaseDealEngine):
    chain_slug = "test_chain"


def make_snapshot(
    item_id: int,
    name: str,
    *,
    price: float | None,
    protein: float | None,
    calories: float | None,
    item_kind: str = "entree",
    is_food: bool = True,
    is_beverage: bool = False,
    protein_eligible: bool = True,
) -> MenuItemSnapshot:
    return MenuItemSnapshot(
        id=item_id,
        name=name,
        canonical_key=normalize_menu_text(name).replace(" ", "_"),
        normalized_name=normalize_menu_text(name),
        item_kind=item_kind,
        is_food=is_food,
        is_beverage=is_beverage,
        protein_ranking_eligible=protein_eligible,
        calories=calories,
        protein_g=protein,
        price_amount=price,
    )


def make_component(
    component_id: int,
    name: str,
    *,
    role: str,
    snapshot: MenuItemSnapshot | None,
    quantity: float = 1.0,
    selection_group: str | None = None,
    benefit_price_amount: float | None = None,
    resolution_score: float = 0.95,
    alias_type: str | None = None,
    alias_notes: str | None = None,
) -> DealComponent:
    return DealComponent(
        deal_menu_item_id=component_id,
        menu_item_id=snapshot.id if snapshot else None,
        item_name_text=name,
        item_role=role,
        quantity=quantity,
        selection_group=selection_group,
        benefit_price_amount=benefit_price_amount,
        discount_kind=None,
        resolution_method="test",
        resolution_score=resolution_score,
        alias_type=alias_type,
        alias_notes=alias_notes,
        snapshot=snapshot,
    )


def make_deal(
    *,
    title: str = "Test Deal",
    deal_type: str,
    effective_price_amount: float | None = None,
    headline_price_amount: float | None = None,
    min_purchase_amount: float | None = None,
    discount_amount: float | None = None,
    equal_or_lesser_value: bool = False,
) -> dict:
    return {
        "title": title,
        "deal_type": deal_type,
        "effective_price_amount": effective_price_amount,
        "headline_price_amount": headline_price_amount,
        "min_purchase_amount": min_purchase_amount,
        "discount_amount": discount_amount,
        "equal_or_lesser_value": equal_or_lesser_value,
    }


class RecommendationEngineSimulationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.engine = HarnessEngine()

    def setUp(self) -> None:
        self.entree = make_snapshot(1, "Grilled Chicken Sandwich", price=5.00, protein=25, calories=500)
        self.burger = make_snapshot(2, "Double Stack", price=3.00, protein=18, calories=390)
        self.side = make_snapshot(3, "Natural-Cut Fries", price=2.50, protein=4, calories=300, item_kind="side")
        self.shake = make_snapshot(
            4,
            "Chocolate Frosty",
            price=2.00,
            protein=10,
            calories=350,
            item_kind="shake",
            is_food=False,
            is_beverage=True,
            protein_eligible=True,
        )
        self.coffee = make_snapshot(
            5,
            "Iced Coffee",
            price=1.00,
            protein=12,
            calories=120,
            item_kind="beverage",
            is_food=False,
            is_beverage=True,
            protein_eligible=False,
        )
        self.cookie = make_snapshot(
            6,
            "Chocolate Chunk Cookie",
            price=1.50,
            protein=2,
            calories=290,
            item_kind="dessert",
            is_food=True,
            is_beverage=False,
            protein_eligible=False,
        )
        self.sauce = make_snapshot(
            7,
            "BBQ Sauce",
            price=0.50,
            protein=0,
            calories=60,
            item_kind="sauce",
            is_food=False,
            is_beverage=False,
            protein_eligible=False,
        )
        self.breakfast = make_snapshot(
            8,
            "Breakfast Burrito",
            price=4.00,
            protein=20,
            calories=460,
            item_kind="breakfast",
        )
        self.combo = make_snapshot(
            9,
            "Chicken Combo Meal",
            price=8.00,
            protein=30,
            calories=900,
            item_kind="combo",
        )
        self.nuggets = make_snapshot(
            10,
            "6 Pc. Nuggets",
            price=3.00,
            protein=15,
            calories=270,
            item_kind="snack",
        )
        self.no_price = make_snapshot(11, "Mystery Burger", price=None, protein=30, calories=600)
        self.no_nutrition = make_snapshot(12, "Secret Shake", price=4.0, protein=None, calories=None)
        self.zero_price = make_snapshot(13, "Free Water", price=0.0, protein=0, calories=0, item_kind="beverage", is_food=False, is_beverage=True, protein_eligible=False)
        self.pricier_entree = make_snapshot(14, "Baconator", price=6.50, protein=34, calories=950)
        self.premium_entree = make_snapshot(15, "Asiago Ranch Chicken Club", price=5.50, protein=29, calories=690)
        self.unknown = make_snapshot(16, "Chef Special", price=4.00, protein=21, calories=510, item_kind="unknown")

    def _basket_options(self, snapshots: list[MenuItemSnapshot], *, min_spend: float = 20, discount: float = 3):
        return self.engine._build_basket_discount_options(
            make_deal(
                title="$3 Off $20+ Purchase",
                deal_type="fixed_off",
                min_purchase_amount=min_spend,
                discount_amount=discount,
            ),
            snapshots,
        )

    def _option_labels(self, options: list[dict]) -> list[str]:
        return [option["option_label"] for option in options]

    # Basket realism and gating: 1-20
    def test_01_beverage_only_menu_returns_no_basket_options(self):
        options = self._basket_options([self.coffee, self.zero_price])
        self.assertEqual(options, [])

    def test_02_coffee_is_not_present_in_basket_labels(self):
        options = self._basket_options([self.entree, self.coffee, self.side, self.premium_entree])
        self.assertTrue(options)
        self.assertFalse(any("coffee" in label.lower() for label in self._option_labels(options)))

    def test_03_shake_can_still_appear_with_food_basket(self):
        options = self._basket_options([self.entree, self.shake, self.side, self.premium_entree], min_spend=12, discount=2)
        self.assertTrue(any("Chocolate Frosty" in label for label in self._option_labels(options)))

    def test_04_dessert_is_excluded_from_basket_candidates(self):
        options = self._basket_options([self.entree, self.cookie, self.side, self.premium_entree], min_spend=12, discount=2)
        self.assertFalse(any("Cookie" in label for label in self._option_labels(options)))

    def test_05_sauce_is_excluded_from_basket_candidates(self):
        options = self._basket_options([self.entree, self.sauce, self.side, self.premium_entree], min_spend=12, discount=2)
        self.assertFalse(any("Sauce" in label for label in self._option_labels(options)))

    def test_06_missing_price_items_do_not_generate_baskets(self):
        options = self._basket_options([self.no_price, self.entree, self.side, self.premium_entree], min_spend=12, discount=2)
        self.assertFalse(any("Mystery Burger" in label for label in self._option_labels(options)))

    def test_07_missing_nutrition_items_do_not_generate_baskets(self):
        options = self._basket_options([self.no_nutrition, self.entree, self.side, self.premium_entree], min_spend=12, discount=2)
        self.assertFalse(any("Secret Shake" in label for label in self._option_labels(options)))

    def test_08_zero_price_items_do_not_generate_baskets(self):
        options = self._basket_options([self.zero_price, self.entree, self.side, self.premium_entree], min_spend=12, discount=2)
        self.assertFalse(any("Free Water" in label for label in self._option_labels(options)))

    def test_09_noneligible_beverage_with_high_protein_is_still_excluded(self):
        options = self._basket_options([self.coffee, self.entree, self.pricier_entree], min_spend=12, discount=2)
        self.assertFalse(any("Iced Coffee" in label for label in self._option_labels(options)))

    def test_10_basket_requires_entree_breakfast_or_combo(self):
        options = self._basket_options([self.side, self.nuggets, self.shake], min_spend=10, discount=2)
        self.assertEqual(options, [])

    def test_11_basket_respects_overshoot_limit(self):
        expensive = make_snapshot(17, "Family Feast", price=23.50, protein=90, calories=2400, item_kind="combo")
        options = self._basket_options([expensive], min_spend=20, discount=3)
        self.assertEqual(options, [])

    def test_12_basket_quantity_cap_prevents_extreme_single_item_spam(self):
        options = self._basket_options([self.burger, self.entree, self.pricier_entree])
        self.assertTrue(options)
        self.assertFalse(any("7x " in label or "8x " in label for label in self._option_labels(options)))

    def test_13_basket_top_n_is_capped_at_five(self):
        menu = [self.entree, self.burger, self.side, self.shake, self.breakfast, self.combo, self.nuggets, self.pricier_entree, self.premium_entree]
        options = self._basket_options(menu, min_spend=15, discount=2)
        self.assertLessEqual(len(options), 5)

    def test_14_basket_can_include_side_when_food_is_present(self):
        options = self._basket_options([self.entree, self.side, self.premium_entree], min_spend=10, discount=2)
        self.assertTrue(any("Natural-Cut Fries" in label for label in self._option_labels(options)))

    def test_15_basket_option_keys_are_unique(self):
        menu = [self.entree, self.burger, self.side, self.breakfast, self.combo, self.premium_entree]
        options = self._basket_options(menu, min_spend=15, discount=2)
        keys = [option["option_key"] for option in options]
        self.assertEqual(len(keys), len(set(keys)))

    def test_16_basket_effective_cost_applies_discount(self):
        options = self._basket_options([self.entree, self.pricier_entree, self.premium_entree], min_spend=15, discount=3)
        self.assertTrue(options)
        for option in options:
            self.assertAlmostEqual(
                option["estimated_out_of_pocket_amount"],
                round(option["regular_menu_total_amount"] - 3, 2),
            )

    def test_17_basket_candidate_pool_keeps_pricier_entrees_available(self):
        options = self._basket_options([self.entree, self.burger, self.pricier_entree, self.premium_entree], min_spend=16, discount=2)
        labels = self._option_labels(options)
        self.assertTrue(any("Baconator" in label or "Asiago Ranch Chicken Club" in label for label in labels))

    def test_18_combo_quantity_is_capped_at_two(self):
        options = self._basket_options([self.combo, self.entree, self.side], min_spend=16, discount=2)
        self.assertTrue(options)
        self.assertFalse(any("3x Chicken Combo Meal" in label for label in self._option_labels(options)))

    def test_19_shake_quantity_is_capped_at_two(self):
        options = self._basket_options([self.shake, self.entree, self.pricier_entree], min_spend=12, discount=2)
        self.assertFalse(any("3x Chocolate Frosty" in label for label in self._option_labels(options)))

    def test_20_total_item_count_is_capped(self):
        options = self._basket_options([self.entree, self.burger, self.side, self.breakfast, self.premium_entree], min_spend=20, discount=3)
        for option in options:
            self.assertLessEqual(option["raw_payload"]["total_quantity"], 8)

    # Deal type option builders: 21-35
    def test_21_free_item_out_of_pocket_uses_min_purchase(self):
        component = make_component(1, "Chocolate Frosty", role="discounted_item", snapshot=self.shake)
        options = self.engine._build_free_item_options(
            make_deal(title="Free Frosty", deal_type="free_item", min_purchase_amount=5),
            [component],
        )
        self.assertEqual(options[0]["estimated_out_of_pocket_amount"], 5)

    def test_22_free_item_counts_only_the_free_item_nutrition(self):
        component = make_component(1, "Chocolate Frosty", role="discounted_item", snapshot=self.shake)
        option = self.engine._build_free_item_options(
            make_deal(title="Free Frosty", deal_type="free_item", min_purchase_amount=5),
            [component],
        )[0]
        self.assertEqual(option["total_protein_g"], 10)
        self.assertEqual(option["total_calories"], 350)

    def test_23_free_item_regular_total_includes_item_value(self):
        component = make_component(1, "Chocolate Frosty", role="discounted_item", snapshot=self.shake)
        option = self.engine._build_free_item_options(
            make_deal(title="Free Frosty", deal_type="free_item", min_purchase_amount=5),
            [component],
        )[0]
        self.assertEqual(option["regular_menu_total_amount"], 7)

    def test_24_bundle_creates_one_option_per_choice(self):
        fixed = make_component(1, "Natural-Cut Fries", role="included_item", snapshot=self.side)
        c1 = make_component(2, "Double Stack", role="choice_item", snapshot=self.burger)
        c2 = make_component(3, "Grilled Chicken Sandwich", role="choice_item", snapshot=self.entree)
        options = self.engine._build_bundle_options(
            make_deal(title="$5 Meal Deal", deal_type="bundle_price", effective_price_amount=5),
            [fixed, c1, c2],
        )
        self.assertEqual(len(options), 2)

    def test_25_bundle_uses_choice_benefit_price_when_present(self):
        fixed = make_component(1, "Natural-Cut Fries", role="included_item", snapshot=self.side)
        choice = make_component(2, "Double Stack", role="choice_item", snapshot=self.burger, benefit_price_amount=6.0)
        option = self.engine._build_bundle_options(
            make_deal(title="Meal Deal", deal_type="bundle_price", effective_price_amount=5),
            [fixed, choice],
        )[0]
        self.assertEqual(option["estimated_out_of_pocket_amount"], 6.0)

    def test_26_bundle_regular_total_sums_regular_prices(self):
        fixed = make_component(1, "Natural-Cut Fries", role="included_item", snapshot=self.side)
        choice = make_component(2, "Double Stack", role="choice_item", snapshot=self.burger)
        option = self.engine._build_bundle_options(
            make_deal(title="Meal Deal", deal_type="bundle_price", effective_price_amount=5),
            [fixed, choice],
        )[0]
        self.assertEqual(option["regular_menu_total_amount"], 5.5)

    def test_27_add_on_equal_or_lesser_blocks_expensive_second_item(self):
        eligible = make_component(1, "Double Stack", role="eligible_item", snapshot=self.burger, selection_group="g1")
        discounted = make_component(2, "Baconator", role="discounted_item", snapshot=self.pricier_entree, selection_group="g1", benefit_price_amount=1)
        options = self.engine._build_add_on_options(
            make_deal(title="Buy one add one", deal_type="add_on_price", equal_or_lesser_value=True),
            [eligible, discounted],
        )
        self.assertEqual(options, [])

    def test_28_add_on_allows_cheaper_second_item(self):
        eligible = make_component(1, "Baconator", role="eligible_item", snapshot=self.pricier_entree, selection_group="g1")
        discounted = make_component(2, "Double Stack", role="discounted_item", snapshot=self.burger, selection_group="g1", benefit_price_amount=1)
        options = self.engine._build_add_on_options(
            make_deal(title="Buy one add one", deal_type="add_on_price", equal_or_lesser_value=True),
            [eligible, discounted],
        )
        self.assertEqual(len(options), 1)

    def test_29_add_on_uses_promotional_price_for_second_item(self):
        eligible = make_component(1, "Baconator", role="eligible_item", snapshot=self.pricier_entree, selection_group="g1")
        discounted = make_component(2, "Double Stack", role="discounted_item", snapshot=self.burger, selection_group="g1", benefit_price_amount=1)
        option = self.engine._build_add_on_options(
            make_deal(title="Buy one add one", deal_type="add_on_price"),
            [eligible, discounted],
        )[0]
        self.assertEqual(option["estimated_out_of_pocket_amount"], 7.5)

    def test_30_fixed_price_computes_savings(self):
        component = make_component(1, "Baconator", role="discounted_item", snapshot=self.pricier_entree)
        option = self.engine._build_fixed_price_options(
            make_deal(title="$4 Baconator", deal_type="fixed_price", effective_price_amount=4),
            [component],
        )[0]
        self.assertEqual(option["estimated_savings_amount"], 2.5)

    def test_31_fixed_price_handles_missing_regular_price(self):
        component = make_component(1, "Mystery Burger", role="discounted_item", snapshot=self.no_price)
        option = self.engine._build_fixed_price_options(
            make_deal(title="$4 Mystery Burger", deal_type="fixed_price", effective_price_amount=4),
            [component],
        )[0]
        self.assertIsNone(option["regular_menu_total_amount"])

    def test_32_fixed_off_never_below_zero(self):
        component = make_component(1, "Natural-Cut Fries", role="discounted_item", snapshot=self.side)
        option = self.engine._build_fixed_off_options(
            make_deal(title="$5 off Fries", deal_type="fixed_off", discount_amount=5),
            [component],
        )[0]
        self.assertEqual(option["estimated_out_of_pocket_amount"], 0.0)

    def test_33_fixed_off_calculates_discounted_price(self):
        component = make_component(1, "Baconator", role="discounted_item", snapshot=self.pricier_entree)
        option = self.engine._build_fixed_off_options(
            make_deal(title="$2 off Baconator", deal_type="fixed_off", discount_amount=2),
            [component],
        )[0]
        self.assertEqual(option["estimated_out_of_pocket_amount"], 4.5)

    def test_34_discounted_item_fallback_uses_effective_price(self):
        component = make_component(1, "Baconator", role="discounted_item", snapshot=self.pricier_entree)
        option = self.engine._build_discounted_item_options(
            make_deal(title="Mystery Promo", deal_type="other", effective_price_amount=4.25),
            [component],
        )[0]
        self.assertEqual(option["estimated_out_of_pocket_amount"], 4.25)

    def test_35_free_delivery_builds_no_options(self):
        options = self.engine._build_options_for_deal(
            make_deal(title="Free Delivery", deal_type="free_delivery"),
            [],
        )
        self.assertEqual(options, [])

    # Payload, scoring, and resolution: 36-50
    def test_36_representative_soft_drink_excludes_nutrition(self):
        component = make_component(
            1,
            "Small Soft Drink",
            role="included_item",
            snapshot=self.coffee,
            alias_type="representative",
            alias_notes="Representative fountain drink.",
        )
        payload = self.engine._component_payload(component)
        self.assertIsNone(payload["calories"])
        self.assertIsNone(payload["protein_g"])

    def test_37_beverage_protein_exclusion_adds_note(self):
        component = make_component(1, "Iced Coffee", role="included_item", snapshot=self.coffee)
        payload = self.engine._component_payload(component)
        self.assertIn("Protein excluded from ranking", payload["notes"])

    def test_38_finalize_completeness_handles_missing_price(self):
        component = make_component(1, "Mystery Burger", role="included_item", snapshot=self.no_price)
        payload = self.engine._component_payload(component)
        option = self.engine._finalize_option(
            option_key="mystery",
            option_label="Mystery",
            evaluation_method="test",
            pricing_basis="test",
            nutrition_basis="test",
            items=[payload],
            estimated_out_of_pocket_amount=None,
            regular_menu_total_amount=None,
            estimated_savings_amount=None,
            notes=None,
        )
        self.assertLess(option["completeness_score"], 1.0)

    def test_39_finalize_confidence_uses_resolution_scores(self):
        high = dict(self.engine._component_payload(make_component(1, "Double Stack", role="included_item", snapshot=self.burger, resolution_score=0.99)))
        low = dict(self.engine._component_payload(make_component(2, "Double Stack", role="included_item", snapshot=self.burger, resolution_score=0.40)))
        high_option = self.engine._finalize_option(
            option_key="high",
            option_label="High",
            evaluation_method="test",
            pricing_basis="test",
            nutrition_basis="test",
            items=[high],
            estimated_out_of_pocket_amount=3,
            regular_menu_total_amount=3,
            estimated_savings_amount=None,
            notes=None,
        )
        low_option = self.engine._finalize_option(
            option_key="low",
            option_label="Low",
            evaluation_method="test",
            pricing_basis="test",
            nutrition_basis="test",
            items=[low],
            estimated_out_of_pocket_amount=3,
            regular_menu_total_amount=3,
            estimated_savings_amount=None,
            notes=None,
        )
        self.assertGreater(high_option["confidence_score"], low_option["confidence_score"])

    def test_40_finalize_value_score_is_none_without_savings(self):
        payload = self.engine._component_payload(make_component(1, "Double Stack", role="included_item", snapshot=self.burger))
        option = self.engine._finalize_option(
            option_key="nosave",
            option_label="No Save",
            evaluation_method="test",
            pricing_basis="test",
            nutrition_basis="test",
            items=[payload],
            estimated_out_of_pocket_amount=3,
            regular_menu_total_amount=3,
            estimated_savings_amount=None,
            notes=None,
        )
        self.assertIsNone(option["value_score"])

    def test_41_finalize_calories_per_dollar_is_computed(self):
        payload = self.engine._component_payload(make_component(1, "Double Stack", role="included_item", snapshot=self.burger))
        option = self.engine._finalize_option(
            option_key="cpd",
            option_label="CPD",
            evaluation_method="test",
            pricing_basis="test",
            nutrition_basis="test",
            items=[payload],
            estimated_out_of_pocket_amount=3,
            regular_menu_total_amount=3,
            estimated_savings_amount=1,
            notes=None,
        )
        self.assertEqual(option["calories_per_dollar"], 130.0)

    def test_42_resolve_exact_match_prefers_existing_item(self):
        result = self.engine._resolve_row(
            "Double Stack",
            aliases={},
            by_id={self.burger.id: self.burger},
            by_normalized_name={self.burger.normalized_name: [self.burger]},
            snapshots=[self.burger],
        )
        self.assertEqual(result["method"], "exact_existing")

    def test_43_resolve_alias_match_uses_alias_target(self):
        result = self.engine._resolve_row(
            "Small Fries",
            aliases={
                "small fries": {
                    "id": 55,
                    "menu_item_id": self.side.id,
                    "alias_type": "manual",
                    "confidence": "confirmed",
                    "notes": "Alias match",
                }
            },
            by_id={self.side.id: self.side},
            by_normalized_name={},
            snapshots=[self.side],
        )
        self.assertEqual(result["menu_item_id"], self.side.id)
        self.assertEqual(result["method"], "alias_manual")

    def test_44_resolve_fuzzy_match_can_match_nearby_spelling(self):
        result = self.engine._resolve_row(
            "Grild Chicken Sandwch",
            aliases={},
            by_id={self.entree.id: self.entree},
            by_normalized_name={},
            snapshots=[self.entree, self.burger],
        )
        self.assertEqual(result["method"], "fuzzy_existing")

    def test_45_resolve_returns_none_below_fuzzy_threshold(self):
        result = self.engine._resolve_row(
            "Totally Different Item",
            aliases={},
            by_id={self.entree.id: self.entree},
            by_normalized_name={},
            snapshots=[self.entree, self.burger],
        )
        self.assertIsNone(result)

    def test_46_normalize_menu_text_strips_trademarks(self):
        self.assertEqual(normalize_menu_text("Whopper® Jr.™"), "whopper jr")

    def test_47_discounted_item_option_label_preserved(self):
        component = make_component(1, "Baconator", role="discounted_item", snapshot=self.pricier_entree)
        option = self.engine._build_discounted_item_options(
            make_deal(title="Promo", deal_type="other"),
            [component],
        )[0]
        self.assertEqual(option["option_label"], "Baconator")

    def test_48_bundle_with_no_choices_returns_empty(self):
        fixed = make_component(1, "Natural-Cut Fries", role="included_item", snapshot=self.side)
        options = self.engine._build_bundle_options(
            make_deal(title="Meal", deal_type="bundle_price", effective_price_amount=5),
            [fixed],
        )
        self.assertEqual(options, [])

    def test_49_basket_raw_payload_contains_distinct_count_and_quantity(self):
        options = self._basket_options([self.entree, self.burger, self.side, self.premium_entree], min_spend=14, discount=2)
        self.assertTrue(options)
        self.assertIn("distinct_item_count", options[0]["raw_payload"])
        self.assertIn("total_quantity", options[0]["raw_payload"])

    def test_50_add_on_label_mentions_dollar_add_on(self):
        eligible = make_component(1, "Baconator", role="eligible_item", snapshot=self.pricier_entree, selection_group="g1")
        discounted = make_component(2, "Double Stack", role="discounted_item", snapshot=self.burger, selection_group="g1", benefit_price_amount=1)
        option = self.engine._build_add_on_options(
            make_deal(title="Buy one add one", deal_type="add_on_price"),
            [eligible, discounted],
        )[0]
        self.assertIn("($1 add-on)", option["option_label"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
