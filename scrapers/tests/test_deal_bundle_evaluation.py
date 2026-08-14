"""
`BaseDealEngine._build_bundle_options` — until 2026-08-14 this required at
least one `choice_item` component and returned `[]` otherwise, because
every `bundle_price` deal parsed so far (McDonald's meal deals) had one.
Domino's Perfect Combo doesn't: every item in it is fixed (2 named pizzas,
2 named sides, one price, nothing to choose). These tests build
`DealComponent`/`MenuItemSnapshot` objects directly rather than touching a
database, same approach `test_deal_bogo_evaluation.py`/
`test_deal_fixed_price_evaluation.py` use.
"""

from __future__ import annotations

from foodeals.deal_linker import BaseDealEngine, DealComponent, MenuItemSnapshot


def _snapshot(
    id: int, name: str, price: float | None, calories: float | None, protein_g: float | None
) -> MenuItemSnapshot:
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
    role: str = "included_item",
    snapshot: MenuItemSnapshot | None,
    item_name_text: str | None = None,
    quantity: float = 1,
) -> DealComponent:
    return DealComponent(
        deal_menu_item_id=snapshot.id if snapshot else 0,
        menu_item_id=snapshot.id if snapshot else None,
        item_name_text=item_name_text or (snapshot.name if snapshot else "Unresolved Item"),
        item_role=role,
        quantity=quantity,
        selection_group=None,
        benefit_price_amount=None,
        discount_kind=None,
        resolution_method="exact_existing" if snapshot else None,
        resolution_score=0.95 if snapshot else None,
        alias_type=None,
        alias_notes=None,
        snapshot=snapshot,
    )


class TestFixedBundleNoChoices:
    def test_no_components_at_all_yields_no_options(self):
        deal = {"headline_price_amount": 19.99}
        assert BaseDealEngine()._build_bundle_options(deal, []) == []

    def test_only_included_items_yields_exactly_one_option(self):
        pizza = _snapshot(1, "Medium Hand Tossed Pepperoni Pizza", price=None, calories=1600, protein_g=64)
        # Per-serving (one "4 pieces" order), scaled up by `quantity=4`
        # below to represent Perfect Combo's 16-piece Parmesan Bread Bites.
        bites = _snapshot(2, "Parmesan Bread Bites", price=2.99, calories=220, protein_g=5)
        deal = {"title": "Perfect Combo Deal", "headline_price_amount": 19.99, "effective_price_amount": 19.99}

        options = BaseDealEngine()._build_bundle_options(
            deal,
            [
                _component(snapshot=pizza, quantity=2),
                _component(snapshot=bites, quantity=4),
            ],
        )

        assert len(options) == 1
        option = options[0]
        assert option["estimated_out_of_pocket_amount"] == 19.99
        assert option["evaluation_method"] == "fixed_bundle"
        # 2x pizza (1600 cal, 64 g protein each) + 4x bites (220 cal, 5 g protein each)
        assert option["items"][0]["calories"] == 3200
        assert option["items"][0]["protein_g"] == 128
        assert option["items"][1]["calories"] == 880
        assert option["items"][1]["protein_g"] == 20

    def test_unresolved_component_contributes_nothing_but_does_not_break_the_option(self):
        # Domino's Perfect Combo's 2-Liter Coca-Cola: listed for visibility,
        # no confirmed nutrition/price source, must not silently drop the
        # option or crash -- it just contributes $0 / 0 cal / 0 g protein.
        pizza = _snapshot(1, "Medium Hand Tossed Pepperoni Pizza", price=None, calories=1600, protein_g=64)
        deal = {"title": "Perfect Combo Deal", "headline_price_amount": 19.99}

        options = BaseDealEngine()._build_bundle_options(
            deal,
            [
                _component(snapshot=pizza, quantity=2),
                _component(snapshot=None, item_name_text="2-Liter Coca-Cola", quantity=1),
            ],
        )

        assert len(options) == 1
        coke_item = options[0]["items"][1]
        assert coke_item["item_name_text"] == "2-Liter Coca-Cola"
        assert coke_item["calories"] is None
        assert coke_item["unit_price_amount"] is None

    def test_savings_computed_when_every_regular_price_is_known(self):
        pizza = _snapshot(1, "Cheese Pizza", price=6.0, calories=1200, protein_g=48)
        deal = {"title": "Two Pizza Bundle", "headline_price_amount": 10.0}

        options = BaseDealEngine()._build_bundle_options(
            deal, [_component(snapshot=pizza, quantity=2)]
        )

        # Regular: 2 x $6.00 = $12.00; bundle: $10.00; savings: $2.00.
        assert options[0]["regular_menu_total_amount"] == 12.0
        assert options[0]["estimated_savings_amount"] == 2.0

    def test_savings_omitted_not_guessed_when_a_regular_price_is_missing(self):
        pizza = _snapshot(1, "Medium Hand Tossed Pepperoni Pizza", price=None, calories=1600, protein_g=64)
        bites = _snapshot(2, "Parmesan Bread Bites", price=2.99, calories=880, protein_g=20)
        deal = {"title": "Perfect Combo Deal", "headline_price_amount": 19.99}

        options = BaseDealEngine()._build_bundle_options(
            deal,
            [
                _component(snapshot=pizza, quantity=2),
                _component(snapshot=bites, quantity=4),
            ],
        )

        # Pizza's regular price is unknown -- the bundle's true regular
        # total can't be computed, so this must not guess a partial sum.
        assert options[0]["regular_menu_total_amount"] is None
        assert options[0]["estimated_savings_amount"] is None


class TestBundleWithChoicesStillWorks:
    """Confirms the pre-existing choice-based path (McDonald's meal deals)
    is unaffected by adding the zero-choice branch above it."""

    def test_one_option_per_choice_unchanged(self):
        fries = _snapshot(1, "Fries", price=None, calories=320, protein_g=4)
        mcdouble = _snapshot(2, "McDouble", price=None, calories=400, protein_g=22)
        mcchicken = _snapshot(3, "McChicken", price=None, calories=360, protein_g=14)
        deal = {"title": "$3 Meal Deal", "headline_price_amount": 3.0}

        options = BaseDealEngine()._build_bundle_options(
            deal,
            [
                _component(role="included_item", snapshot=fries),
                _component(role="choice_item", snapshot=mcdouble),
                _component(role="choice_item", snapshot=mcchicken),
            ],
        )

        assert len(options) == 2
        assert {opt["items"][-1]["item_name_text"] for opt in options} == {"McDouble", "McChicken"}
