"""
`BaseDealEngine._build_fixed_price_options` — `fixed_price` is the whole
option's cost, not a per-unit price. Every fixed_price deal live today has
`quantity == 1`, so the bug (re-multiplying the full price by quantity
inside `_component_payload`) has never fired in production, but nothing in
the schema stops a `quantity` > 1 component from reaching here. These tests
build `DealComponent`/`MenuItemSnapshot` objects directly, the same
approach `test_deal_bogo_evaluation.py` uses, rather than touching a
database.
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
    snapshot: MenuItemSnapshot,
    quantity: float = 1,
) -> DealComponent:
    return DealComponent(
        deal_menu_item_id=snapshot.id,
        menu_item_id=snapshot.id,
        item_name_text=snapshot.name,
        item_role="discounted_item",
        quantity=quantity,
        selection_group=None,
        benefit_price_amount=None,
        discount_kind=None,
        resolution_method="exact_existing",
        resolution_score=0.95,
        alias_type=None,
        alias_notes=None,
        snapshot=snapshot,
    )


class TestFixedPriceQuantity:
    def test_quantity_one_prices_at_the_stated_fixed_price(self):
        # "$1.99 JR DOUBLE CHEESEBURGERS" shape — the only case live today.
        cheeseburger = _snapshot(1, "Jr Double Cheeseburger", price=2.79, calories=340, protein_g=17)
        deal = {"effective_price_amount": 1.99, "headline_price_amount": 1.99}

        options = BaseDealEngine()._build_fixed_price_options(deal, [_component(snapshot=cheeseburger)])

        assert len(options) == 1
        option = options[0]
        assert option["estimated_out_of_pocket_amount"] == 1.99
        assert option["regular_menu_total_amount"] == 2.79
        assert option["estimated_savings_amount"] == 0.8
        assert option["total_calories"] == 340
        assert option["total_protein_g"] == 17

    def test_quantity_two_divides_the_fixed_price_across_both_units(self):
        # "2 for $5.50 Sausage Croissants" shape — the bug this fixes: the
        # deal's total cost is $5.50, not $5.50 per croissant.
        croissant = _snapshot(1, "Sausage Croissant", price=3.29, calories=470, protein_g=15)
        deal = {"effective_price_amount": 5.50, "headline_price_amount": 5.50}

        options = BaseDealEngine()._build_fixed_price_options(
            deal, [_component(snapshot=croissant, quantity=2)]
        )

        assert len(options) == 1
        option = options[0]
        # The whole point of the fix: $5.50 total, not $11.
        assert option["estimated_out_of_pocket_amount"] == 5.50
        # Nutrition and regular price both scale by quantity.
        assert option["total_calories"] == 940
        assert option["total_protein_g"] == 30
        assert option["regular_menu_total_amount"] == 6.58
        assert option["estimated_savings_amount"] == 1.08
        assert option["option_label"] == "2x Sausage Croissant at fixed price"

    def test_quantity_two_item_price_rolls_up_correctly_in_the_payload(self):
        croissant = _snapshot(1, "Sausage Croissant", price=3.29, calories=470, protein_g=15)
        deal = {"effective_price_amount": 5.50, "headline_price_amount": 5.50}

        options = BaseDealEngine()._build_fixed_price_options(
            deal, [_component(snapshot=croissant, quantity=2)]
        )

        item = options[0]["items"][0]
        # Per-unit price is halved so `_component_payload`'s own
        # quantity-multiplication recovers the true $5.50 total instead of
        # doubling it again.
        assert item["unit_price_amount"] == 2.75
        assert item["total_price_amount"] == 5.50

    def test_no_discounted_components_yields_no_options(self):
        deal = {"effective_price_amount": 5.50}
        assert BaseDealEngine()._build_fixed_price_options(deal, []) == []


class TestMixAndMatch:
    """
    `mix_and_match` ("choose any 2+ of these, $X each") dispatches to the
    same `_build_fixed_price_options` as plain `fixed_price` -- found
    2026-08-14 that the real-world shape (a flat *per-item* price, not a
    bundle total split across N items) needs no combinatorial evaluator at
    all, unlike the "$X total for any N" shape `planning/architecture.md`
    had flagged this gap against. Each eligible item is independently
    priced at the deal's flat price, same as if each were its own
    single-item fixed_price deal -- the only thing distinguishing this
    from `fixed_price` is the `deal_type` string itself (for visibility)
    and `deals.minimum_quantity`, which this function doesn't consume.
    """

    def test_dispatches_through_build_options_for_deal(self):
        pizza = _snapshot(1, "Pepperoni Pizza (Hand Tossed)", price=7.99, calories=2240, protein_g=88)
        deal = {
            "deal_type": "mix_and_match",
            "effective_price_amount": 6.99,
            "headline_price_amount": 6.99,
        }

        options = BaseDealEngine()._build_options_for_deal(deal, [_component(snapshot=pizza)])

        assert len(options) == 1
        assert options[0]["estimated_out_of_pocket_amount"] == 6.99
        assert options[0]["estimated_savings_amount"] == 1.0

    def test_each_eligible_item_is_priced_independently_not_split(self):
        # Two different eligible items under one Mix & Match price: each
        # gets its own option at the FULL $6.99, not $6.99 divided between
        # them -- this is what actually distinguishes "any 2+ of these,
        # $X each" from "2 for $X" (one item, quantity 2, price divided).
        pizza = _snapshot(1, "Pepperoni Pizza (Hand Tossed)", price=7.99, calories=2240, protein_g=88)
        bread_twists = _snapshot(2, "Cinnamon Bread Twists", price=6.49, calories=1200, protein_g=16)
        deal = {
            "deal_type": "mix_and_match",
            "effective_price_amount": 6.99,
            "headline_price_amount": 6.99,
        }

        options = BaseDealEngine()._build_options_for_deal(
            deal, [_component(snapshot=pizza), _component(snapshot=bread_twists)]
        )

        assert len(options) == 2
        by_name = {opt["items"][0]["item_name_text"]: opt for opt in options}
        assert by_name["Pepperoni Pizza (Hand Tossed)"]["estimated_out_of_pocket_amount"] == 6.99
        assert by_name["Cinnamon Bread Twists"]["estimated_out_of_pocket_amount"] == 6.99
