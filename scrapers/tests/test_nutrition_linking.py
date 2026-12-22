"""
Tests for linking published nutrition onto stored menu items, and for the
checks that stand between a link and a write.

The cases are the real ones: every stored name here is a row that exists in
the live database, and every published name is one McDonald's actually
returned on 2026-08-04.
"""

from __future__ import annotations

import pytest

from foodeals.nutrition import PER_100G, PER_SERVING, NutritionFact, link_facts
from foodeals.nutrition.linker import (
    AMBIGUOUS_FACTS,
    AMBIGUOUS_STORED,
    DB_ALIAS,
    EXACT_KEY,
    NO_MATCH,
    TOKEN_SET,
    TOKEN_SET_SUB_BRAND,
    Link,
    token_set,
)
from foodeals.nutrition.writer import verify_links

BRAND = "mcdonald_s"


def stored(item_id: int, name: str, **overrides) -> dict:
    row = {
        "id": item_id,
        "name": name,
        "canonical_key": name.lower()
        .replace("®", "")
        .replace("'", "")
        .replace("-", " ")
        .replace(",", "")
        .replace("&", "")
        .strip()
        .replace("  ", " ")
        .replace(" ", "_"),
        "item_kind": "entree",
        "is_food": True,
        "is_beverage": False,
        "protein_ranking_eligible": True,
    }
    row.update(overrides)
    return row


def fact(name: str, calories=500.0, protein=25.0, **overrides) -> NutritionFact:
    return NutritionFact(
        item_name=name,
        calories=calories,
        protein_g=protein,
        chain_item_id=overrides.pop("chain_item_id", name),
        **overrides,
    )


class TestExactAndAlias:
    def test_exact_canonical_key(self) -> None:
        items = [stored(1, "Big Mac")]
        result = link_facts([fact("Big Mac")], items, brand_slug=BRAND)
        assert [l.method for l in result.links] == [EXACT_KEY]
        assert result.links[0].menu_item_id == 1

    def test_trademark_symbols_do_not_block_a_match(self) -> None:
        items = [stored(1, "McCrispy")]
        result = link_facts([fact("McCrispy®")], items, brand_slug=BRAND)
        assert result.links[0].method == EXACT_KEY

    def test_database_alias(self) -> None:
        items = [stored(1, "Small World Famous Fries")]
        result = link_facts(
            [fact("Small French Fries", 230, 3)],
            items,
            brand_slug=BRAND,
            aliases={"small french fries": 1},
        )
        assert result.links[0].method == DB_ALIAS

    def test_alias_pointing_at_another_brands_item_is_ignored(self) -> None:
        items = [stored(1, "Small World Famous Fries")]
        result = link_facts(
            [fact("Small French Fries", 230, 3)],
            items,
            brand_slug=BRAND,
            aliases={"small french fries": 999},
        )
        assert not result.links
        assert result.unlinked[0].reason == NO_MATCH


class TestTokenSet:
    def test_word_order_does_not_matter(self) -> None:
        """The stored row says "4 Piece Chicken McNuggets"; the chain says
        "Chicken McNuggets (4 piece)". Same tokens, same product."""
        items = [stored(1, "4 Piece Chicken McNuggets")]
        result = link_facts(
            [fact("Chicken McNuggets® (4 piece)", 170, 9)], items, brand_slug=BRAND
        )
        assert result.links[0].method == TOKEN_SET

    def test_connectives_are_dropped(self) -> None:
        items = [stored(1, "Sausage, Egg & Cheese Bagel")]
        result = link_facts(
            [fact("Sausage Egg and Cheese Bagel", 710, 27)], items, brand_slug=BRAND
        )
        assert result.links[0].method == TOKEN_SET

    def test_a_trailing_size_is_dropped(self) -> None:
        items = [stored(1, "Strawberry Shake")]
        result = link_facts(
            [fact("Strawberry Shake (Small)", 470, 10)], items, brand_slug=BRAND
        )
        assert result.links[0].method == TOKEN_SET

    def test_with_is_kept_so_two_products_stay_apart(self) -> None:
        """The bug this module exists to prevent, in one case.

        "Sausage McMuffin" and "Sausage McMuffin with Egg" are different
        products with different protein. A rule that dropped "with" would put
        the egg version's nutrition on the plain one.
        """
        items = [stored(1, "Sausage McMuffin")]
        result = link_facts(
            [fact("Sausage McMuffin with Egg", 480, 20)], items, brand_slug=BRAND
        )
        assert not result.links
        assert result.unlinked[0].reason == NO_MATCH

    def test_a_missing_token_is_not_a_match(self) -> None:
        items = [stored(1, "Baked Apple Pie")]
        result = link_facts(
            [fact("Baked Hot Apple Pie", 230, 2)], items, brand_slug=BRAND
        )
        assert not result.links


class TestSubBrand:
    def test_mccafe_is_a_label_not_an_ingredient(self) -> None:
        items = [stored(1, "McCafe Iced Coffee", is_beverage=True, item_kind="beverage")]
        result = link_facts(
            [fact("Iced Coffee (Small)", 150, 1)], items, brand_slug=BRAND
        )
        assert result.links[0].method == TOKEN_SET_SUB_BRAND

    def test_sub_brand_stripping_is_per_chain(self) -> None:
        items = [stored(1, "McCafe Iced Coffee")]
        result = link_facts(
            [fact("Iced Coffee (Small)", 150, 1)], items, brand_slug="wendy_s"
        )
        assert not result.links

    def test_sub_brand_does_not_collapse_different_drinks(self) -> None:
        items = [stored(1, "McCafe Latte"), stored(2, "McCafe Caramel Latte")]
        result = link_facts(
            [fact("Latte (Small)", 190, 10), fact("Latte Caramel (Small)", 250, 9)],
            items,
            brand_slug=BRAND,
        )
        assert {l.menu_item_id for l in result.links} == {1, 2}


class TestAmbiguityIsRefused:
    def test_two_stored_items_normalizing_alike_are_left_alone(self) -> None:
        """Both spellings are in the live data; dropping "and" merges them.

        `egg_and_cheese_bagel` and `egg_cheese_bagel` are distinct rows with
        distinct canonical keys that reduce to the same token set. Since we
        cannot tell which one the chain meant, neither gets written.
        """
        items = [stored(1, "Egg and Cheese Bagel"), stored(2, "Egg & Cheese Bagel")]
        assert items[0]["canonical_key"] != items[1]["canonical_key"]
        result = link_facts([fact("Cheese & Egg Bagel", 520, 21)], items, brand_slug=BRAND)
        assert not result.links
        assert result.unlinked[0].reason == AMBIGUOUS_STORED

    def test_an_exact_key_is_never_ambiguous(self) -> None:
        """Contested token sets do not disturb a row that matched outright."""
        items = [stored(1, "Egg and Cheese Bagel"), stored(2, "Egg & Cheese Bagel")]
        result = link_facts([fact("Egg & Cheese Bagel", 520, 21)], items, brand_slug=BRAND)
        assert [(l.menu_item_id, l.method) for l in result.links] == [(2, EXACT_KEY)]

    def test_two_facts_claiming_one_row_both_lose(self) -> None:
        """Small and large of the same drink both normalize to the row."""
        items = [stored(1, "Chocolate Shake")]
        result = link_facts(
            [
                fact("Chocolate Shake (Small)", 520, 12),
                fact("Chocolate Shake (Large)", 830, 19),
            ],
            items,
            brand_slug=BRAND,
        )
        assert not result.links
        assert {u.reason for u in result.unlinked} == {AMBIGUOUS_FACTS}

    def test_an_exact_key_beats_a_normalized_rival(self) -> None:
        items = [stored(1, "Chocolate Shake")]
        result = link_facts(
            [
                fact("Chocolate Shake", 520, 12),
                fact("Chocolate Shake (Large)", 830, 19),
            ],
            items,
            brand_slug=BRAND,
        )
        assert len(result.links) == 1
        assert result.links[0].method == EXACT_KEY
        assert result.links[0].fact.calories == 520

    def test_unmatched_items_are_reported_not_dropped(self) -> None:
        items = [stored(1, "Big Mac")]
        result = link_facts([fact("Caesar Dip Cup", 120, 0)], items, brand_slug=BRAND)
        assert [u.reason for u in result.unlinked] == [NO_MATCH]
        assert "caesar_dip_cup" in result.unlinked[0].detail


class TestTokenSetHelper:
    def test_size_parentheticals_only(self) -> None:
        assert token_set("Iced Coffee (Small)") == frozenset({"iced", "coffee"})
        assert "4" in token_set("Chicken McNuggets (4 piece)")

    def test_accents_fold(self) -> None:
        assert token_set("McCafé Latte") == token_set("McCafe Latte")


class TestVerifyBeforeWriting:
    def _link(self, item, fact_):
        return Link(fact_, item["id"], item["name"], EXACT_KEY)

    def test_a_drink_with_meat_protein_is_refused(self) -> None:
        """What a bad link looks like: real nutrition, wrong product."""
        item = stored(1, "Premium Roast Coffee", is_beverage=True, item_kind="beverage")
        links = [self._link(item, fact("Premium Roast Coffee", 300, 16.5))]
        safe, report = verify_links(links, [item], BRAND)
        assert not safe
        assert any(f.rule == "beverage_protein" for f in report.errors)

    def test_a_dairy_drink_keeps_its_protein(self) -> None:
        item = stored(1, "McCafe Caramel Frappe", is_beverage=True, item_kind="beverage")
        links = [self._link(item, fact("Frappe Caramel (Small)", 420, 8))]
        safe, report = verify_links(links, [item], BRAND)
        assert len(safe) == 1
        assert not report.errors

    def test_per_100g_values_are_never_written(self) -> None:
        item = stored(1, "Big Mac")
        stale = NutritionFact(
            item_name="Big Mac", calories=257, protein_g=11.8, basis=PER_100G
        )
        safe, report = verify_links([self._link(item, stale)], [item], BRAND)
        assert not safe
        assert any(f.rule == "nutrition_not_per_serving" for f in report.errors)

    def test_rounded_collisions_are_a_warning_not_a_rejection(self) -> None:
        """McDonald's rounds calories to ten and protein to the gram.

        Three sauces at (0 g, 50 kcal) is arithmetic, not the fan-out bug —
        identity here comes from the chain's item id, not a name match.
        """
        items = [stored(i, f"Sauce {i}", item_kind="sauce") for i in (1, 2, 3)]
        links = [
            self._link(item, fact(item["name"], 50, 0, chain_item_id=str(item["id"])))
            for item in items
        ]
        safe, report = verify_links(links, items, BRAND)
        assert len(safe) == 3
        assert not report.errors
        assert any(f.rule == "nutrition_fanout" for f in report.warnings)

    def test_one_chain_id_fetched_twice_rejects_both(self) -> None:
        items = [stored(1, "Big Mac"), stored(2, "Double Cheeseburger")]
        links = [
            self._link(items[0], fact("Big Mac", 580, 25, chain_item_id="200463")),
            self._link(
                items[1], fact("Double Cheeseburger", 440, 25, chain_item_id="200463")
            ),
        ]
        safe, report = verify_links(links, items, BRAND)
        assert not safe
        assert any(f.rule == "nutrition_duplicate_chain_id" for f in report.errors)

    def test_a_whole_batch_on_the_wrong_basis_writes_nothing(self) -> None:
        """The §1.4 bug arriving through the new path instead of the old one."""
        items = [stored(i, f"Item {i}") for i in range(1, 31)]
        links = [
            self._link(item, fact(item["name"], 250 + item["id"], 12))
            for item in items
        ]
        safe, report = verify_links(links, items, BRAND)
        assert not safe
        assert any(f.rule == "nutrition_per_100g" for f in report.errors)

    def test_a_light_menu_with_real_serving_weights_writes(self) -> None:
        """Taco Bell, December 2026: few items over 700 kcal, every label
        with its own serving weight. Not per 100 g, and not refused as such."""
        items = [stored(i, f"Item {i}") for i in range(1, 31)]
        links = [
            self._link(
                item,
                fact(item["name"], 250 + item["id"], 12, serving_size_g=150.0 + item["id"]),
            )
            for item in items
        ]
        safe, report = verify_links(links, items, BRAND)
        assert len(safe) == 30
        assert not any(f.rule == "nutrition_per_100g" for f in report.errors)

    def test_a_100g_serving_weight_is_still_judged(self) -> None:
        items = [stored(i, f"Item {i}") for i in range(1, 31)]
        links = [
            self._link(item, fact(item["name"], 250 + item["id"], 12, serving_size_g=100.0))
            for item in items
        ]
        safe, report = verify_links(links, items, BRAND)
        assert not safe
        assert any(f.rule == "nutrition_per_100g" for f in report.errors)

    def test_good_data_writes(self) -> None:
        items = [
            stored(1, "Big Mac"),
            stored(2, "Egg McMuffin"),
            stored(3, "McChicken"),
        ]
        links = [
            self._link(items[0], fact("Big Mac", 580, 25, chain_item_id="1")),
            self._link(items[1], fact("Egg McMuffin", 310, 17, chain_item_id="2")),
            self._link(items[2], fact("McChicken", 390, 14, chain_item_id="3")),
        ]
        safe, report = verify_links(links, items, BRAND)
        assert len(safe) == 3
        assert not report.errors
        assert all(link.fact.basis == PER_SERVING for link in safe)


class TestTheAuditAgreesWithTheWriter:
    """Chain-published rows must not trip the rules once they are stored.

    A brand that has been re-sourced correctly has to be able to pass the
    audit, or the exit criterion for phase 1 can never be met.
    """

    def test_rounded_collisions_do_not_fail_a_confirmed_brand(self) -> None:
        from foodeals.verification import check_nutrition_fanout

        rows = [
            {"name": n, "calories": 530, "protein_g": 27,
             "nutrition_confidence": "confirmed"}
            for n in ("Deluxe McCrispy", "Spicy McCrispy", "Spicy Deluxe McCrispy")
        ]
        assert not check_nutrition_fanout(rows).errors

    def test_an_unconfirmed_source_is_still_caught(self) -> None:
        from foodeals.verification import check_nutrition_fanout

        rows = [
            {"name": n, "calories": 270, "protein_g": 13.49}
            for n in ("Ketchup Packet", "McCafe Latte", "McCrispy", "Mocha Frappe")
        ]
        assert check_nutrition_fanout(rows).errors

    def test_a_declared_per_serving_menu_is_not_second_guessed(self) -> None:
        from foodeals.verification import check_nutrition_basis

        rows = [
            {"name": f"Item {i}", "calories": 300, "serving_basis": "per_serving"}
            for i in range(30)
        ]
        assert not check_nutrition_basis(rows, "mcdonald_s").errors

    def test_an_undeclared_per_100g_menu_is_still_caught(self) -> None:
        from foodeals.verification import check_nutrition_basis

        rows = [{"name": f"Item {i}", "calories": 300} for i in range(30)]
        assert check_nutrition_basis(rows, "mcdonald_s").errors


class TestUSDACannotOverwriteChainData:
    def test_the_fallback_write_skips_confirmed_and_estimated_rows(self) -> None:
        """One `menu --write-db` run must not undo phase 1.1 or nutrition/.

        The USDA path stores per-100 g values. Without the guard it would put
        257 kcal back on the Big Mac the next time anyone refreshed a menu —
        and, since the guard originally only excluded 'confirmed', it would
        just as silently have put USDA's per-100g guess back on every
        estimated-tier brand (Wendy's, Burger King, ...) the next time their
        menu (not just their nutrition) was re-scraped.
        """
        from foodeals.db_writer import DBWriter, WriteResult
        from foodeals.models import MenuItem

        class FakeCursor:
            def __init__(self) -> None:
                self.sql = ""
                self.rowcount = 0

            def execute(self, sql, params=None) -> None:
                self.sql = sql

        cur = FakeCursor()
        result = WriteResult(chain_name="McDonald's")
        item = MenuItem(
            chain_slug="mcdonalds",
            chain_name="McDonald's",
            name="Big Mac",
            calories=257,
            protein_g=11.8,
        )
        DBWriter._upsert_menu_item_nutrition(None, cur, 1, item, result)
        assert "nutrition_confidence NOT IN ('confirmed', 'estimated')" in cur.sql
        assert result.nutrition_upserted == 0
