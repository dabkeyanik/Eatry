"""
`BaseDealEngine._build_bogo_options` — the fix for a real gap: `deal_type
== "bogo"` had no dispatch branch, so it fell through to
`_build_discounted_item_options`, which priced only the discounted item and
silently dropped the eligible (purchased) item from both price and
nutrition entirely. These tests build `DealComponent`/`MenuItemSnapshot`
objects directly rather than touching a database — every method under test
here is a pure function of `(deal dict, components)`.
"""

from __future__ import annotations

from foodeals.deal_linker import BaseDealEngine, DealComponent, MenuItemSnapshot


def _snapshot(id: int, name: str, price: float, calories: float, protein_g: float) -> MenuItemSnapshot:
    return MenuItemSnapshot(
        id=id,
        name=name,
        canonical_key=name.lower().replace(" ", "_"),
        normalized_name=name.lower(),
        item_kind="food",
        is_food=True,
        is_beverage=False,
        protein_ranking_eligible=True,
        calories=calories,
        protein_g=protein_g,
        price_amount=price,
    )


def _component(
    *,
    role: str,
    snapshot: MenuItemSnapshot,
    benefit_price_amount: float | None = None,
    selection_group: str | None = None,
) -> DealComponent:
    return DealComponent(
        deal_menu_item_id=snapshot.id,
        menu_item_id=snapshot.id,
        item_name_text=snapshot.name,
        item_role=role,
        quantity=1,
        selection_group=selection_group,
        benefit_price_amount=benefit_price_amount,
        discount_kind=None,
        resolution_method="exact_existing",
        resolution_score=0.95,
        alias_type=None,
        alias_notes=None,
        snapshot=snapshot,
    )


def _deal(*, equal_or_lesser_value: bool = False) -> dict:
    return {"deal_type": "bogo", "equal_or_lesser_value": equal_or_lesser_value}


class TestBogoPairing:
    def test_same_item_bogo_sums_price_and_nutrition_for_both_units(self):
        whopper = _snapshot(1, "Whopper", price=6.0, calories=670, protein_g=28)
        components = [
            _component(role="eligible_item", snapshot=whopper),
            _component(role="discounted_item", snapshot=whopper),
        ]

        options = BaseDealEngine()._build_bogo_options(_deal(), components)

        assert len(options) == 1
        option = options[0]
        # The whole point of the fix: both units count, not just one.
        assert option["estimated_out_of_pocket_amount"] == 6.0
        assert option["total_calories"] == 1340
        assert option["total_protein_g"] == 56
        assert option["protein_per_dollar"] == round(56 / 6.0, 6)
        assert option["option_label"] == "Buy one Whopper, get one free"
        assert option["evaluation_method"] == "bogo_pair"

    def test_discounted_item_defaults_to_free_with_no_benefit_price(self):
        burger = _snapshot(1, "Burger", price=5.0, calories=500, protein_g=25)
        fries = _snapshot(2, "Fries", price=3.0, calories=340, protein_g=4)
        components = [
            _component(role="eligible_item", snapshot=burger),
            _component(role="discounted_item", snapshot=fries),
        ]

        options = BaseDealEngine()._build_bogo_options(_deal(), components)

        assert len(options) == 1
        option = options[0]
        # Fries priced at 0, not its $3 menu price — that's the "free" part
        # of buy-one-get-one-free.
        assert option["estimated_out_of_pocket_amount"] == 5.0
        assert option["regular_menu_total_amount"] == 8.0
        assert option["estimated_savings_amount"] == 3.0
        assert option["total_calories"] == 840
        assert option["total_protein_g"] == 29

    def test_explicit_benefit_price_overrides_the_free_default(self):
        # A hypothetical "BOGO 50% off" — a parser that computed a specific
        # benefit price should win over the bare "bogo" free assumption.
        burger = _snapshot(1, "Burger", price=6.0, calories=600, protein_g=30)
        components = [
            _component(role="eligible_item", snapshot=burger),
            _component(role="discounted_item", snapshot=burger, benefit_price_amount=3.0),
        ]

        options = BaseDealEngine()._build_bogo_options(_deal(), components)

        assert options[0]["estimated_out_of_pocket_amount"] == 9.0

    def test_equal_or_lesser_value_filters_out_illegal_pairings(self):
        # "Best legal pairing": the deal only lets the free item be paired
        # with an eligible item worth at least as much. Two eligible
        # candidates, one legal pairing, one not.
        big_burger = _snapshot(1, "Big Burger", price=6.0, calories=700, protein_g=35)
        small_burger = _snapshot(2, "Small Burger", price=2.0, calories=300, protein_g=15)
        fries = _snapshot(3, "Fries", price=3.0, calories=340, protein_g=4)
        components = [
            _component(role="eligible_item", snapshot=big_burger),
            _component(role="eligible_item", snapshot=small_burger),
            _component(role="discounted_item", snapshot=fries),
        ]

        options = BaseDealEngine()._build_bogo_options(
            _deal(equal_or_lesser_value=True), components
        )

        # Fries ($3) <= Big Burger ($6): legal. Fries ($3) <= Small Burger
        # ($2): not legal, filtered out — the customer can't get a $3 item
        # free by buying a cheaper $2 one.
        assert len(options) == 1
        assert options[0]["option_label"] == "Big Burger + Fries (BOGO)"
        assert options[0]["estimated_out_of_pocket_amount"] == 6.0

    def test_no_eligible_or_no_discounted_components_yields_no_options(self):
        burger = _snapshot(1, "Burger", price=6.0, calories=600, protein_g=30)
        only_eligible = [_component(role="eligible_item", snapshot=burger)]
        only_discounted = [_component(role="discounted_item", snapshot=burger)]

        assert BaseDealEngine()._build_bogo_options(_deal(), only_eligible) == []
        assert BaseDealEngine()._build_bogo_options(_deal(), only_discounted) == []

    def test_dispatch_routes_bogo_deal_type_to_the_bogo_builder(self):
        whopper = _snapshot(1, "Whopper", price=6.0, calories=670, protein_g=28)
        components = [
            _component(role="eligible_item", snapshot=whopper),
            _component(role="discounted_item", snapshot=whopper),
        ]

        options = BaseDealEngine()._build_options_for_deal(_deal(), components)

        assert len(options) == 1
        assert options[0]["evaluation_method"] == "bogo_pair"
