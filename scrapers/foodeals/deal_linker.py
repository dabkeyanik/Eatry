from __future__ import annotations

import difflib
import itertools
import math
import re
import unicodedata
from dataclasses import dataclass
from typing import Any

import psycopg2.extras


_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")
_TRADEMARK_RE = re.compile(r"[®™]")


@dataclass
class EvaluationSummary:
    aliases_seeded: int = 0
    deal_items_resolved: int = 0
    evaluated_options_written: int = 0


@dataclass
class MenuItemSnapshot:
    id: int
    name: str
    canonical_key: str
    normalized_name: str
    item_kind: str
    is_food: bool
    is_beverage: bool
    protein_ranking_eligible: bool
    calories: float | None
    protein_g: float | None
    price_amount: float | None

    @property
    def has_nutrition(self) -> bool:
        return self.calories is not None and self.protein_g is not None

    @property
    def completeness_points(self) -> int:
        return int(self.has_nutrition) + int(self.price_amount is not None)


@dataclass
class DealComponent:
    deal_menu_item_id: int
    menu_item_id: int | None
    item_name_text: str
    item_role: str
    quantity: float
    selection_group: str | None
    benefit_price_amount: float | None
    discount_kind: str | None
    resolution_method: str | None
    resolution_score: float | None
    alias_type: str | None
    alias_notes: str | None
    snapshot: MenuItemSnapshot | None


def normalize_menu_text(text: str) -> str:
    lowered = _TRADEMARK_RE.sub("", text).lower()
    lowered = unicodedata.normalize("NFD", lowered)
    lowered = "".join(ch for ch in lowered if not unicodedata.combining(ch))
    lowered = _NON_ALNUM_RE.sub(" ", lowered)
    return " ".join(lowered.split())


# ---------------------------------------------------------------------------
# Chain-specific alias tables
# ---------------------------------------------------------------------------

_MCDONALDS_ALIAS_ROWS: tuple[dict[str, str], ...] = (
    {
        "alias_text": "small fries",
        "target_name": "Small World Famous Fries",
        "alias_type": "manual",
        "confidence": "confirmed",
        "notes": "Deal copy uses shorthand while menu pricing uses the branded fries name.",
    },
    {
        "alias_text": "small soft drink",
        "target_name": "Coca-Cola",
        "alias_type": "representative",
        "confidence": "medium",
        "notes": "Representative fountain soft drink for price modeling only; nutrition varies by drink choice.",
    },
    {
        "alias_text": "fries",
        "target_name": "Small World Famous Fries",
        "alias_type": "manual",
        "confidence": "confirmed",
        "notes": "Bare 'Fries' after the deal parser strips a leading size word (small/medium/large).",
    },
    {
        "alias_text": "medium fries",
        "target_name": "Small World Famous Fries",
        "alias_type": "manual",
        "confidence": "confirmed",
        "notes": "'Free medium Fries' deal copy; menu pricing uses the branded fries name.",
    },
    {
        "alias_text": "soft drink",
        "target_name": "Coca-Cola",
        "alias_type": "representative",
        "confidence": "medium",
        "notes": "Bare 'Soft Drink' (e.g. Under $3 Menu) after size-word stripping; representative fountain drink only.",
    },
    {
        "alias_text": "premium roast coffee",
        "target_name": "McCafé Premium Roast Coffee",
        "alias_type": "manual",
        "confidence": "confirmed",
        "notes": "Deal copy drops the McCafé branding prefix; same coffee.",
    },
)

_JITB_ALIAS_ROWS: tuple[dict[str, str], ...] = (
    # "Small Curly Fries" / "Small Soft Drink" / "Medium Soft Drink" (this
    # tuple's original target names) don't exist as menu items -- the real
    # stored names are "Seasoned Curly Fries" and "Fountain Drink", so
    # `seed_aliases`' `by_name.get(target_name)` silently found nothing and
    # skipped all three rows on every run since they were written. Found
    # 2026-08-14 while adding "small fries"/"curly fries" for new deal
    # copy; retargeted to real item names rather than left broken.
    {
        "alias_text": "small curly fries",
        "target_name": "Seasoned Curly Fries",
        "alias_type": "representative",
        "confidence": "medium",
        "notes": "No plain/small 'Curly Fries' item exists; Seasoned is the default variant (vs. Spicy Nacho).",
    },
    {
        "alias_text": "small fries",
        "target_name": "Seasoned Curly Fries",
        "alias_type": "representative",
        "confidence": "medium",
        "notes": "Deal copy's generic 'small fries'; same representative choice as 'small curly fries'.",
    },
    {
        "alias_text": "curly fries",
        "target_name": "Seasoned Curly Fries",
        "alias_type": "representative",
        "confidence": "medium",
        "notes": "Deal copy's generic 'curly fries', no size stated; same representative choice.",
    },
    {
        "alias_text": "small drink",
        "target_name": "Fountain Drink",
        "alias_type": "representative",
        "confidence": "medium",
        "notes": "Only fountain-beverage item on the menu; nutrition varies by drink choice.",
    },
    {
        "alias_text": "medium drink",
        "target_name": "Fountain Drink",
        "alias_type": "representative",
        "confidence": "medium",
        "notes": "Only fountain-beverage item on the menu; nutrition varies by drink choice.",
    },
)

# NOTE: "Premium Combo" deals (e.g. "$1 off Premium Combo") cannot be evaluated
# because "Premium Combo" is a deal-copy concept, not a discrete scraped menu item —
# it has no nutrition or price in the DB. To unlock metrics for combo deals, the
# Wendy's parser would need to decompose the combo into its constituent items
# (e.g. sandwich + fries + drink) so each can be resolved individually.
_WENDYS_ALIAS_ROWS: tuple[dict[str, str], ...] = (
    {
        "alias_text": "any size fry",
        "target_name": "Natural-Cut Fries",
        "alias_type": "representative",
        "confidence": "medium",
        "notes": "Representative fry for price/nutrition modeling; actual size chosen by customer.",
    },
    {
        "alias_text": "small frosty",
        "target_name": "Classic Frosty (Chocolate or Vanilla)",
        "alias_type": "manual",
        "confidence": "confirmed",
        "notes": "Deal copy shorthand; maps to the Classic Frosty which carries price and nutrition.",
    },
    {
        "alias_text": "6 piece chicken nuggets",
        "target_name": "6 Pc. Regular or Spicy Chicken Nuggets",
        "alias_type": "manual",
        "confidence": "confirmed",
        "notes": "Deal copy uses '6 piece' while menu uses '6 Pc. Regular or Spicy' full name.",
    },
    {
        "alias_text": "crispy chicken",
        "target_name": "Crispy Chicken Sandwich",
        "alias_type": "manual",
        "confidence": "confirmed",
        "notes": "Deal copy shorthand for the full sandwich name.",
    },
    {
        "alias_text": "4-piece nuggets",
        "target_name": "4 Pc. Chicken Nuggets",
        "alias_type": "manual",
        "confidence": "confirmed",
        "notes": "Deal copy doesn't distinguish regular/spicy; maps to the plain 4 Pc. Chicken Nuggets combo item.",
    },
    {
        "alias_text": "small chili",
        "target_name": "Chili",
        "alias_type": "manual",
        "confidence": "confirmed",
        "notes": "Deal copy size shorthand; menu lists the base Chili item.",
    },
    {
        "alias_text": "any size soft drink",
        "target_name": "Soft Drink or Freshly Brewed Iced Tea",
        "alias_type": "representative",
        "confidence": "medium",
        "notes": "Representative soft drink for price/nutrition modeling; actual size/type chosen by customer.",
    },
)

_SONIC_ALIAS_ROWS: tuple[dict[str, str], ...] = (
    {
        "alias_text": "small float",
        "target_name": "Old School Floats",
        "alias_type": "representative",
        "confidence": "medium",
        "notes": "Named floats (Coca-Cola, Barq's, etc.) have no USDA nutrition data; Old School Floats is the best available proxy with protein and calorie data.",
    },
    {
        "alias_text": "coca-cola float",
        "target_name": "Old School Floats",
        "alias_type": "representative",
        "confidence": "medium",
        "notes": "No USDA nutrition data for branded floats; Old School Floats used as proxy.",
    },
    {
        "alias_text": "dr pepper float",
        "target_name": "Old School Floats",
        "alias_type": "representative",
        "confidence": "medium",
        "notes": "No USDA nutrition data for branded floats; Old School Floats used as proxy.",
    },
    {
        "alias_text": "barq's root beer float",
        "target_name": "Old School Floats",
        "alias_type": "representative",
        "confidence": "medium",
        "notes": "No USDA nutrition data for branded floats; Old School Floats used as proxy.",
    },
    {
        "alias_text": "fanta float",
        "target_name": "Old School Floats",
        "alias_type": "representative",
        "confidence": "medium",
        "notes": "No USDA nutrition data for branded floats; Old School Floats used as proxy.",
    },
)


# ---------------------------------------------------------------------------
# Base engine — all shared resolution, evaluation, and option-building logic
# ---------------------------------------------------------------------------

class BaseDealEngine:
    chain_slug: str  # set by each subclass
    _ALIAS_ROWS: tuple[dict[str, str], ...] = ()

    def seed_aliases(self, cur, brand_id: int) -> int:
        snapshots = self._load_menu_item_snapshots(cur, brand_id)
        by_name = {item.name: item for item in snapshots}
        inserted = 0

        for row in self._ALIAS_ROWS:
            target = by_name.get(row["target_name"])
            if not target:
                continue
            cur.execute(
                """
                INSERT INTO menu_item_aliases (
                    brand_id,
                    menu_item_id,
                    alias_text,
                    normalized_alias,
                    alias_type,
                    confidence,
                    notes
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (brand_id, normalized_alias, menu_item_id) DO UPDATE
                    SET alias_type = EXCLUDED.alias_type,
                        confidence = EXCLUDED.confidence,
                        notes = EXCLUDED.notes,
                        updated_at = NOW()
                """,
                (
                    brand_id,
                    target.id,
                    row["alias_text"],
                    normalize_menu_text(row["alias_text"]),
                    row["alias_type"],
                    row["confidence"],
                    row["notes"],
                ),
            )
            inserted += 1

        return inserted

    def resolve_deal_items(self, cur, brand_id: int) -> int:
        snapshots = self._load_menu_item_snapshots(cur, brand_id)
        by_id = {item.id: item for item in snapshots}
        by_normalized_name: dict[str, list[MenuItemSnapshot]] = {}
        for item in snapshots:
            by_normalized_name.setdefault(item.normalized_name, []).append(item)

        cur.execute(
            """
            SELECT
                mia.id,
                mia.menu_item_id,
                mia.normalized_alias,
                mia.alias_type,
                mia.confidence,
                mia.notes
            FROM menu_item_aliases mia
            WHERE mia.brand_id = %s
            """,
            (brand_id,),
        )
        aliases = {row["normalized_alias"]: row for row in cur.fetchall()}

        cur.execute(
            """
            SELECT
                dmi.id,
                dmi.item_name_text,
                dmi.menu_item_id
            FROM deal_menu_items dmi
            JOIN deals d ON d.id = dmi.deal_id
            WHERE d.brand_id = %s
              AND d.status = 'active'
            ORDER BY dmi.id
            """,
            (brand_id,),
        )

        resolved = 0
        for row in cur.fetchall():
            match = self._resolve_row(
                row["item_name_text"],
                aliases=aliases,
                by_id=by_id,
                by_normalized_name=by_normalized_name,
                snapshots=snapshots,
            )
            if match is None:
                continue

            current_id = row["menu_item_id"]
            if current_id == match["menu_item_id"] and match["method"] == "exact_existing":
                continue

            cur.execute(
                """
                UPDATE deal_menu_items
                   SET menu_item_id = %s,
                       resolved_via_alias_id = %s,
                       resolution_method = %s,
                       resolution_score = %s,
                       resolution_notes = %s
                 WHERE id = %s
                """,
                (
                    match["menu_item_id"],
                    match.get("alias_id"),
                    match["method"],
                    match["score"],
                    match.get("notes"),
                    row["id"],
                ),
            )
            resolved += 1

        return resolved

    def evaluate_deals(self, cur, brand_id: int) -> int:
        _snapshot_list = self._load_menu_item_snapshots(cur, brand_id)
        snapshots = {item.id: item for item in _snapshot_list}

        cur.execute(
            """
            DELETE FROM deal_evaluated_option_items
             WHERE deal_evaluated_option_id IN (
                SELECT deo.id
                FROM deal_evaluated_options deo
                JOIN deals d ON d.id = deo.deal_id
                WHERE d.brand_id = %s
             )
            """,
            (brand_id,),
        )
        cur.execute(
            """
            DELETE FROM deal_evaluated_options
             WHERE deal_id IN (
                SELECT id
                FROM deals
                WHERE brand_id = %s
             )
            """,
            (brand_id,),
        )

        cur.execute(
            """
            SELECT
                d.id,
                d.title,
                d.deal_type,
                d.headline_price_amount,
                d.effective_price_amount,
                d.discount_amount,
                d.min_purchase_amount,
                d.equal_or_lesser_value,
                d.raw_attributes
            FROM deals d
            WHERE d.brand_id = %s
              AND d.status = 'active'
            ORDER BY d.id
            """,
            (brand_id,),
        )
        deals = cur.fetchall()
        written = 0

        for deal in deals:
            components = self._load_deal_components(cur, deal["id"], snapshots)
            options = self._build_options_for_deal(deal, components)
            if not options and deal.get("min_purchase_amount"):
                options = self._build_basket_discount_options(deal, _snapshot_list)
            for option in options:
                option_id = self._insert_option(cur, deal["id"], option)
                for item in option["items"]:
                    cur.execute(
                        """
                        INSERT INTO deal_evaluated_option_items (
                            deal_evaluated_option_id,
                            deal_menu_item_id,
                            menu_item_id,
                            item_name_text,
                            item_role,
                            quantity,
                            unit_price_amount,
                            total_price_amount,
                            calories,
                            protein_g,
                            contributes_to_price,
                            contributes_to_nutrition,
                            notes
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        """,
                        (
                            option_id,
                            item["deal_menu_item_id"],
                            item["menu_item_id"],
                            item["item_name_text"],
                            item["item_role"],
                            item["quantity"],
                            item["unit_price_amount"],
                            item["total_price_amount"],
                            item["calories"],
                            item["protein_g"],
                            item["contributes_to_price"],
                            item["contributes_to_nutrition"],
                            item["notes"],
                        ),
                    )
                written += 1

        self._mark_best_options(cur, brand_id)
        return written

    # ------------------------------------------------------------------
    # Option building — dispatches by deal_type
    # ------------------------------------------------------------------

    def _build_options_for_deal(
        self,
        deal: dict[str, Any],
        components: list[DealComponent],
    ) -> list[dict[str, Any]]:
        deal_type = deal["deal_type"]
        if deal_type == "free_item":
            return self._build_free_item_options(deal, components)
        if deal_type == "bundle_price":
            return self._build_bundle_options(deal, components)
        if deal_type == "bogo":
            return self._build_bogo_options(deal, components)
        if deal_type == "add_on_price":
            return self._build_add_on_options(deal, components)
        if deal_type in ("fixed_price", "mix_and_match"):
            return self._build_fixed_price_options(deal, components)
        if deal_type == "fixed_off":
            return self._build_fixed_off_options(deal, components)
        if deal_type == "free_delivery":
            return []
        # "other" and anything unrecognised: best-effort from discounted_items
        return self._build_discounted_item_options(deal, components)

    def _build_free_item_options(self, deal: dict[str, Any], components: list[DealComponent]) -> list[dict[str, Any]]:
        options: list[dict[str, Any]] = []
        for component in components:
            if component.item_role != "discounted_item":
                continue
            item_payload = self._component_payload(component)
            out_of_pocket = self._first_amount(
                deal.get("effective_price_amount"),
                deal.get("min_purchase_amount"),
                0.0,
            )
            regular_total = None
            savings = None
            if component.snapshot and component.snapshot.price_amount is not None:
                savings = component.snapshot.price_amount
                if out_of_pocket is not None:
                    regular_total = out_of_pocket + component.snapshot.price_amount

            options.append(
                self._finalize_option(
                    option_key=normalize_menu_text(component.item_name_text).replace(" ", "_"),
                    option_label=f"{component.item_name_text} free item",
                    evaluation_method="free_item_choice",
                    pricing_basis="minimum_purchase_plus_free_item",
                    nutrition_basis="discounted_item_only",
                    items=[item_payload],
                    estimated_out_of_pocket_amount=out_of_pocket,
                    regular_menu_total_amount=regular_total,
                    estimated_savings_amount=savings,
                    notes="Nutrition excludes the qualifying purchase basket and only counts the free item.",
                )
            )
        return options

    def _build_bundle_options(self, deal: dict[str, Any], components: list[DealComponent]) -> list[dict[str, Any]]:
        fixed = [component for component in components if component.item_role != "choice_item"]
        choices = [component for component in components if component.item_role == "choice_item"]

        if not choices:
            # No "pick A or B" component at all -- every item in the bundle
            # is fixed (e.g. Domino's Perfect Combo: 2 named pizzas + 2
            # named sides, one price, nothing to choose). One option, not
            # zero -- found 2026-08-14 while adding that deal; every
            # `bundle_price` deal until then had at least one choice, so
            # this path had never been exercised.
            if not fixed:
                return []
            items = [self._component_payload(component) for component in fixed]
            bundle_price = self._first_amount(
                deal.get("effective_price_amount"), deal.get("headline_price_amount")
            )
            regular_total = self._sum_regular_prices(items)
            savings = None
            if regular_total is not None and bundle_price is not None and regular_total > bundle_price:
                savings = round(regular_total - bundle_price, 2)
            return [
                self._finalize_option(
                    option_key=normalize_menu_text(deal["title"]).replace(" ", "_"),
                    option_label=deal["title"],
                    evaluation_method="fixed_bundle",
                    pricing_basis="bundle_price",
                    nutrition_basis="resolved_components_only",
                    items=items,
                    estimated_out_of_pocket_amount=bundle_price,
                    regular_menu_total_amount=regular_total,
                    estimated_savings_amount=savings,
                    notes=None,
                )
            ]

        options: list[dict[str, Any]] = []
        for choice in choices:
            items = [self._component_payload(component) for component in [*fixed, choice]]
            option_price = self._first_amount(
                choice.benefit_price_amount,
                deal.get("effective_price_amount"),
                deal.get("headline_price_amount"),
            )
            options.append(
                self._finalize_option(
                    option_key=normalize_menu_text(choice.item_name_text).replace(" ", "_"),
                    option_label=f"{deal['title']} with {choice.item_name_text}",
                    evaluation_method="bundle_choice",
                    pricing_basis="bundle_price",
                    nutrition_basis="resolved_components_only",
                    items=items,
                    estimated_out_of_pocket_amount=option_price,
                    regular_menu_total_amount=self._sum_regular_prices(items),
                    estimated_savings_amount=None,
                    notes="Representative drink aliases contribute to price but not nutrition.",
                )
            )
        return options

    def _build_add_on_options(self, deal: dict[str, Any], components: list[DealComponent]) -> list[dict[str, Any]]:
        eligible = [component for component in components if component.item_role == "eligible_item"]
        discounted = [component for component in components if component.item_role == "discounted_item"]
        options: list[dict[str, Any]] = []

        for first, second in itertools.product(eligible, discounted):
            if first.selection_group and second.selection_group and first.selection_group != second.selection_group:
                continue
            if (
                deal.get("equal_or_lesser_value")
                and first.snapshot
                and second.snapshot
                and first.snapshot.price_amount is not None
                and second.snapshot.price_amount is not None
                and second.snapshot.price_amount > first.snapshot.price_amount
            ):
                continue

            item_a = self._component_payload(first)
            item_b = self._component_payload(second, override_price=second.benefit_price_amount or 1.0)
            option_price = None
            if item_a["unit_price_amount"] is not None and item_b["unit_price_amount"] is not None:
                option_price = round(item_a["total_price_amount"] + item_b["total_price_amount"], 2)

            regular_total = self._sum_regular_prices([item_a, self._component_payload(second)])
            savings = None
            if regular_total is not None and option_price is not None:
                savings = round(regular_total - option_price, 2)

            options.append(
                self._finalize_option(
                    option_key=(
                        normalize_menu_text(first.item_name_text).replace(" ", "_")
                        + "__"
                        + normalize_menu_text(second.item_name_text).replace(" ", "_")
                    ),
                    option_label=f"{first.item_name_text} + {second.item_name_text} ($1 add-on)",
                    evaluation_method="add_on_pair",
                    pricing_basis="eligible_plus_discounted_pair",
                    nutrition_basis="pair_components_only",
                    items=[item_a, item_b],
                    estimated_out_of_pocket_amount=option_price,
                    regular_menu_total_amount=regular_total,
                    estimated_savings_amount=savings,
                    notes="Second item is evaluated at the promotional add-on price.",
                )
            )
        return options

    def _build_bogo_options(self, deal: dict[str, Any], components: list[DealComponent]) -> list[dict[str, Any]]:
        """
        "Buy X, get Y" — was previously falling through to
        `_build_discounted_item_options`, which only ever priced the
        discounted item and silently dropped the eligible (purchased) item
        from both price and nutrition. Structurally identical to
        `_build_add_on_options` below (same eligible/discounted pairing,
        same `equal_or_lesser_value` constraint), except the discounted
        item's benefit price defaults to free (0.0) rather than a $1
        add-on — "bogo" with no stated fraction means buy-one-get-one-FREE,
        not a guess at some other discount. `component.benefit_price_amount`
        still overrides that default when a parser has one (e.g. a future
        "BOGO 50% off" deal).

        Every eligible x discounted pairing that survives the
        `equal_or_lesser_value` filter becomes its own option — the same
        approach `_build_add_on_options` already uses — so "which pairing is
        best" is answered by the existing best-option selection every other
        deal type already goes through, not decided here. In practice
        today's only BOGO parser (Burger King) always names the same item as
        both eligible and discounted, so there is usually exactly one
        pairing; the general case is handled anyway since nothing about the
        schema restricts it to that.
        """
        eligible = [component for component in components if component.item_role == "eligible_item"]
        discounted = [component for component in components if component.item_role == "discounted_item"]
        options: list[dict[str, Any]] = []

        for first, second in itertools.product(eligible, discounted):
            if first.selection_group and second.selection_group and first.selection_group != second.selection_group:
                continue
            if (
                deal.get("equal_or_lesser_value")
                and first.snapshot
                and second.snapshot
                and first.snapshot.price_amount is not None
                and second.snapshot.price_amount is not None
                and second.snapshot.price_amount > first.snapshot.price_amount
            ):
                continue

            benefit_price = (
                second.benefit_price_amount if second.benefit_price_amount is not None else 0.0
            )
            item_a = self._component_payload(first)
            item_b = self._component_payload(second, override_price=benefit_price)
            option_price = None
            if item_a["unit_price_amount"] is not None and item_b["unit_price_amount"] is not None:
                option_price = round(item_a["total_price_amount"] + item_b["total_price_amount"], 2)

            regular_total = self._sum_regular_prices([item_a, self._component_payload(second)])
            savings = None
            if regular_total is not None and option_price is not None:
                savings = round(regular_total - option_price, 2)

            same_item = normalize_menu_text(first.item_name_text) == normalize_menu_text(second.item_name_text)
            option_label = (
                f"Buy one {first.item_name_text}, get one free"
                if same_item
                else f"{first.item_name_text} + {second.item_name_text} (BOGO)"
            )

            options.append(
                self._finalize_option(
                    option_key=(
                        normalize_menu_text(first.item_name_text).replace(" ", "_")
                        + "__"
                        + normalize_menu_text(second.item_name_text).replace(" ", "_")
                    ),
                    option_label=option_label,
                    evaluation_method="bogo_pair",
                    pricing_basis="eligible_plus_bogo_benefit_pair",
                    nutrition_basis="pair_components_only",
                    items=[item_a, item_b],
                    estimated_out_of_pocket_amount=option_price,
                    regular_menu_total_amount=regular_total,
                    estimated_savings_amount=savings,
                    notes="Second item priced at its BOGO benefit price — free unless the deal specifies otherwise.",
                )
            )
        return options

    def _build_fixed_price_options(self, deal: dict[str, Any], components: list[DealComponent]) -> list[dict[str, Any]]:
        """
        Also handles `mix_and_match` ("choose any 2+ of these, $X each") —
        found 2026-08-14 that this needed no new evaluator at all, despite
        being flagged in planning/architecture.md as needing something
        `buildBasket()`-style. That framing fit a *different*, hypothetical
        shape ("$X total for any N items," where the bundle's value depends
        on which N you'd pick — genuinely a combinatorial problem). The real
        Domino's deal (and the only concrete example checked) is simpler: a
        flat *per-item* price with a minimum-quantity condition on the whole
        order, not on any one item's price. Each eligible item is already
        exactly what a `fixed_price` `discounted_item` component is — one
        item, one flat price — so a mix-and-match deal is just a `fixed_price`
        deal with more than one `discounted_item` component, each priced
        independently off the same `headline_price_amount`. The loop below
        already does that for every deal_type in this branch; `mix_and_match`
        exists as its own `deal_type` string only so it stays visibly
        distinguishable in the `deals` table and to callers, not because the
        math differs. The 2-item-minimum itself is recorded on `deals.
        minimum_quantity` and in `deal.terms`, not enforced or reflected in
        this per-item pricing — see the caller for why.

        `fixed_price` is the option's whole cost, not a per-unit price. For
        every fixed_price deal live today (`quantity` == 1 — single-item
        deals like "$1.99 JR DOUBLE CHEESEBURGERS"), those are the same
        number, so this bug has never fired in production. But nothing
        stops a `quantity` > 1 component from reaching here (a "2 for
        $5.50" style deal, once something upstream can produce one) — and
        without dividing by quantity first, `_component_payload` would
        re-multiply the full fixed price by quantity, pricing "2 for $5.50"
        at $11. Regular price is scaled by quantity the same way, so
        `savings` compares "N units at the deal price" against "N units at
        menu price," not against a single unit's price.
        """
        discounted = [c for c in components if c.item_role == "discounted_item"]
        if not discounted:
            return []
        fixed_price = self._first_amount(
            deal.get("effective_price_amount"),
            deal.get("headline_price_amount"),
        )
        options: list[dict[str, Any]] = []
        for component in discounted:
            quantity = component.quantity or 1
            unit_price = fixed_price / quantity if fixed_price is not None else None
            item_payload = self._component_payload(component, override_price=unit_price)
            regular_unit_price = component.snapshot.price_amount if component.snapshot else None
            regular_total = (
                round(regular_unit_price * quantity, 2) if regular_unit_price is not None else None
            )
            savings = None
            if regular_total is not None and fixed_price is not None and regular_total > fixed_price:
                savings = round(regular_total - fixed_price, 2)
            option_label = (
                f"{quantity:g}x {component.item_name_text} at fixed price"
                if quantity != 1
                else f"{component.item_name_text} at fixed price"
            )
            options.append(
                self._finalize_option(
                    option_key=normalize_menu_text(component.item_name_text).replace(" ", "_"),
                    option_label=option_label,
                    evaluation_method="fixed_price_item",
                    pricing_basis="fixed_price",
                    nutrition_basis="discounted_item_only",
                    items=[item_payload],
                    estimated_out_of_pocket_amount=fixed_price,
                    regular_menu_total_amount=regular_total,
                    estimated_savings_amount=savings,
                    notes=None,
                )
            )
        return options

    def _build_fixed_off_options(self, deal: dict[str, Any], components: list[DealComponent]) -> list[dict[str, Any]]:
        discounted = [c for c in components if c.item_role == "discounted_item"]
        if not discounted:
            return []
        discount = deal.get("discount_amount")
        options: list[dict[str, Any]] = []
        for component in discounted:
            regular_price = component.snapshot.price_amount if component.snapshot else None
            out_of_pocket = None
            if regular_price is not None and discount is not None:
                out_of_pocket = round(max(regular_price - float(discount), 0.0), 2)
            item_payload = self._component_payload(component, override_price=out_of_pocket)
            savings = float(discount) if discount is not None else None
            options.append(
                self._finalize_option(
                    option_key=normalize_menu_text(component.item_name_text).replace(" ", "_"),
                    option_label=f"{component.item_name_text} ${discount} off",
                    evaluation_method="fixed_discount_item",
                    pricing_basis="menu_price_minus_discount",
                    nutrition_basis="discounted_item_only",
                    items=[item_payload],
                    estimated_out_of_pocket_amount=out_of_pocket,
                    regular_menu_total_amount=regular_price,
                    estimated_savings_amount=savings,
                    notes=f"${discount} discount applied to menu price.",
                )
            )
        return options

    def _build_basket_discount_options(
        self,
        deal: dict[str, Any],
        snapshots: list[MenuItemSnapshot],
        *,
        top_n: int = 5,
        overshoot_limit: float = 2.0,
    ) -> list[dict[str, Any]]:
        """
        For basket-level discounts (e.g. "$3 off $20+ purchase"): enumerate realistic
        1-3 item baskets that hit the spend threshold without relying on extreme
        single-item spam such as "21 coffees" or "21 nuggets".
        """
        min_spend = float(deal["min_purchase_amount"])
        discount = float(deal.get("discount_amount") or 0)
        eligible_items = self._basket_candidate_items(snapshots)
        if not eligible_items:
            return []

        candidate_rows: list[dict[str, Any]] = []
        seen_option_keys: set[str] = set()

        for basket in self._iter_reasonable_baskets(
            eligible_items,
            min_spend=min_spend,
            overshoot_limit=overshoot_limit,
        ):
            total_price = round(sum(item.price_amount * qty for item, qty in basket), 2)
            effective_cost = round(total_price - discount, 2)
            if effective_cost <= 0:
                continue

            items_payload = []
            total_quantity = 0
            distinct_count = len(basket)
            for item, qty in basket:
                total_quantity += qty
                items_payload.append({
                    "deal_menu_item_id": None,
                    "menu_item_id": item.id,
                    "item_name_text": item.name,
                    "item_role": "basket_item",
                    "quantity": qty,
                    "unit_price_amount": item.price_amount,
                    "total_price_amount": round(item.price_amount * qty, 2),
                    "calories": round(item.calories * qty, 2) if item.calories is not None else None,
                    "protein_g": round(item.protein_g * qty, 2) if item.protein_g is not None else None,
                    "contributes_to_price": True,
                    "contributes_to_nutrition": True,
                    "resolution_score": 0.95,
                    "notes": f"{qty}x toward the ${min_spend:.0f} minimum.",
                })

            option = self._finalize_option(
                option_key="basket_" + "__".join(
                    f"{qty}x_{normalize_menu_text(item.name).replace(' ', '_')}"
                    for item, qty in basket
                ),
                option_label=" + ".join(f"{qty}x {item.name}" for item, qty in basket),
                evaluation_method="basket_optimization",
                pricing_basis=f"min_spend_{min_spend:.0f}_minus_discount",
                nutrition_basis="basket_items_only",
                items=items_payload,
                estimated_out_of_pocket_amount=effective_cost,
                regular_menu_total_amount=total_price,
                estimated_savings_amount=discount,
                notes=(
                    f"Basket optimisation: {' + '.join(f'{qty}x {item.name}' for item, qty in basket)} = "
                    f"${total_price:.2f}. ${discount:.0f} discount → ${effective_cost:.2f} effective."
                ),
            )
            option["confidence_score"] = min(0.9, max(option["confidence_score"], 0.84))
            option["raw_payload"].update({
                "basket_price": total_price,
                "effective_cost": effective_cost,
                "distinct_item_count": distinct_count,
                "total_quantity": total_quantity,
            })

            if option["option_key"] in seen_option_keys:
                continue
            seen_option_keys.add(option["option_key"])
            candidate_rows.append(option)

        candidate_rows.sort(
            key=lambda option: (
                option["protein_per_dollar"] or 0,
                option["raw_payload"]["distinct_item_count"],
                -option["raw_payload"]["total_quantity"],
                -(option["estimated_out_of_pocket_amount"] or 0),
            ),
            reverse=True,
        )
        return candidate_rows[:top_n]

    def _basket_candidate_items(self, snapshots: list[MenuItemSnapshot]) -> list[MenuItemSnapshot]:
        def basket_rank(item: MenuItemSnapshot) -> tuple[float, float]:
            protein_density = (item.protein_g / item.price_amount) if item.protein_g and item.price_amount else 0
            return (protein_density, item.price_amount or 0)

        eligible = []
        for item in snapshots:
            if item.price_amount is None or item.price_amount <= 0:
                continue
            if item.protein_g is None or item.calories is None:
                continue
            if not item.protein_ranking_eligible:
                continue
            if item.item_kind in {"sauce", "dessert"}:
                continue
            eligible.append(item)

        preferred = [item for item in eligible if item.item_kind in {"entree", "breakfast", "combo", "shake"}]
        secondary = [item for item in eligible if item.item_kind == "side"]
        preferred_by_protein = sorted(preferred, key=basket_rank, reverse=True)
        preferred_by_price = sorted(preferred, key=lambda item: item.price_amount or 0, reverse=True)
        secondary.sort(key=basket_rank, reverse=True)

        selected: list[MenuItemSnapshot] = []
        seen_ids: set[int] = set()
        for item in preferred_by_protein[:8] + preferred_by_price[:6] + secondary[:4]:
            if item.id in seen_ids:
                continue
            seen_ids.add(item.id)
            selected.append(item)
        return selected

    # An order one person actually places. The generator used to allow three
    # distinct items at up to three each — eight items in a basket — and then
    # sorted the results by protein per dollar and kept the best. Optimising
    # an invented order against the metric it is then ranked by is circular,
    # and it produced the app's top results for months:
    #
    #   "ORDER DELIVERY TODAY!"
    #   3x Jr. Double Cheeseburger + 2x Chicken Strip Sandwich
    #     + 2x Mozzarella Sticks — $10.04, 11.6 g/$
    #
    # Nobody ordered that. Five of the top eight deals were the same Sonic
    # promo with different invented baskets.
    MAX_BASKET_DISTINCT_ITEMS = 2
    MAX_BASKET_TOTAL_QUANTITY = 3

    def _max_reasonable_quantity(self, item: MenuItemSnapshot) -> int:
        if item.item_kind in {"entree", "breakfast", "combo", "shake"}:
            return 2
        return 2

    def _iter_reasonable_baskets(
        self,
        items: list[MenuItemSnapshot],
        *,
        min_spend: float,
        overshoot_limit: float,
    ) -> list[list[tuple[MenuItemSnapshot, int]]]:
        baskets: list[list[tuple[MenuItemSnapshot, int]]] = []

        for basket_size in range(1, self.MAX_BASKET_DISTINCT_ITEMS + 1):
            for item_group in itertools.combinations(items, basket_size):
                quantity_ranges = [
                    range(1, self._max_reasonable_quantity(item) + 1)
                    for item in item_group
                ]
                for quantity_combo in itertools.product(*quantity_ranges):
                    total_quantity = sum(quantity_combo)
                    if total_quantity > self.MAX_BASKET_TOTAL_QUANTITY:
                        continue
                    basket_price = round(
                        sum(item.price_amount * qty for item, qty in zip(item_group, quantity_combo)),
                        2,
                    )
                    if basket_price < min_spend or basket_price > min_spend + overshoot_limit:
                        continue
                    if not any(item.item_kind in {"entree", "breakfast", "combo"} for item in item_group):
                        continue
                    baskets.append(list(zip(item_group, quantity_combo)))

        return baskets

    def _build_discounted_item_options(self, deal: dict[str, Any], components: list[DealComponent]) -> list[dict[str, Any]]:
        """Catch-all for 'other' deal types: emit one option per discounted_item."""
        discounted = [c for c in components if c.item_role == "discounted_item"]
        if not discounted:
            return []
        out_of_pocket = self._first_amount(
            deal.get("effective_price_amount"),
            deal.get("headline_price_amount"),
        )
        options: list[dict[str, Any]] = []
        for component in discounted:
            regular_price = component.snapshot.price_amount if component.snapshot else None
            effective_price = out_of_pocket if out_of_pocket is not None else regular_price
            item_payload = self._component_payload(component, override_price=effective_price)
            options.append(
                self._finalize_option(
                    option_key=normalize_menu_text(component.item_name_text).replace(" ", "_"),
                    option_label=component.item_name_text,
                    evaluation_method="generic_discounted_item",
                    pricing_basis="effective_price_or_menu_price",
                    nutrition_basis="discounted_item_only",
                    items=[item_payload],
                    estimated_out_of_pocket_amount=effective_price,
                    regular_menu_total_amount=regular_price,
                    estimated_savings_amount=None,
                    notes="Generic option; deal type not fully structured.",
                )
            )
        return options

    # ------------------------------------------------------------------
    # Resolution helpers
    # ------------------------------------------------------------------

    def _resolve_row(
        self,
        item_name_text: str,
        *,
        aliases: dict[str, dict[str, Any]],
        by_id: dict[int, MenuItemSnapshot],
        by_normalized_name: dict[str, list[MenuItemSnapshot]],
        snapshots: list[MenuItemSnapshot],
    ) -> dict[str, Any] | None:
        normalized = normalize_menu_text(item_name_text)
        alias = aliases.get(normalized)
        if alias:
            target = by_id.get(alias["menu_item_id"])
            if target:
                return {
                    "menu_item_id": target.id,
                    "alias_id": alias["id"],
                    "method": f"alias_{alias['alias_type']}",
                    "score": self._confidence_score(alias["confidence"]),
                    "notes": alias["notes"],
                }

        exact = by_normalized_name.get(normalized)
        if exact:
            best = max(exact, key=lambda item: (item.completeness_points, item.id))
            return {
                "menu_item_id": best.id,
                "method": "exact_existing",
                "score": 0.95,
                "notes": "Matched by normalized menu item name.",
            }

        best_ratio = 0.0
        best_item: MenuItemSnapshot | None = None
        for item in snapshots:
            ratio = difflib.SequenceMatcher(a=normalized, b=item.normalized_name).ratio()
            if ratio > best_ratio:
                best_ratio = ratio
                best_item = item
        if best_item and best_ratio >= 0.84:
            return {
                "menu_item_id": best_item.id,
                "method": "fuzzy_existing",
                "score": round(best_ratio, 4),
                "notes": f"Fuzzy matched to {best_item.name}.",
            }

        return None

    def _load_menu_item_snapshots(self, cur, brand_id: int) -> list[MenuItemSnapshot]:
        cur.execute(
            """
            SELECT
                m.id,
                m.name,
                m.canonical_key,
                m.item_kind,
                m.is_food,
                m.is_beverage,
                m.protein_ranking_eligible,
                n.calories,
                n.protein_g,
                latest_price.price_amount
            FROM menu_items m
            LEFT JOIN menu_item_nutrition n ON n.menu_item_id = m.id
            LEFT JOIN LATERAL (
                SELECT p.price_amount
                FROM menu_item_price_observations p
                WHERE p.menu_item_id = m.id
                ORDER BY p.observed_at DESC, p.id DESC
                LIMIT 1
            ) latest_price ON TRUE
            WHERE m.brand_id = %s
            """,
            (brand_id,),
        )
        return [
            MenuItemSnapshot(
                id=row["id"],
                name=row["name"],
                canonical_key=row["canonical_key"],
                normalized_name=normalize_menu_text(row["name"]),
                item_kind=row["item_kind"] or "unknown",
                is_food=bool(row["is_food"]),
                is_beverage=bool(row["is_beverage"]),
                protein_ranking_eligible=bool(row["protein_ranking_eligible"]),
                calories=float(row["calories"]) if row["calories"] is not None else None,
                protein_g=float(row["protein_g"]) if row["protein_g"] is not None else None,
                price_amount=float(row["price_amount"]) if row["price_amount"] is not None else None,
            )
            for row in cur.fetchall()
        ]

    def _load_deal_components(
        self,
        cur,
        deal_id: int,
        snapshots: dict[int, MenuItemSnapshot],
    ) -> list[DealComponent]:
        cur.execute(
            """
            SELECT
                dmi.id,
                dmi.menu_item_id,
                dmi.item_name_text,
                dmi.item_role,
                dmi.quantity,
                dmi.selection_group,
                dmi.benefit_price_amount,
                dmi.discount_kind,
                dmi.resolution_method,
                dmi.resolution_score,
                mia.alias_type,
                mia.notes AS alias_notes
            FROM deal_menu_items dmi
            LEFT JOIN menu_item_aliases mia ON mia.id = dmi.resolved_via_alias_id
            WHERE dmi.deal_id = %s
            ORDER BY dmi.id
            """,
            (deal_id,),
        )
        components: list[DealComponent] = []
        for row in cur.fetchall():
            menu_item_id = row["menu_item_id"]
            snapshot = snapshots.get(menu_item_id) if menu_item_id is not None else None
            components.append(
                DealComponent(
                    deal_menu_item_id=row["id"],
                    menu_item_id=menu_item_id,
                    item_name_text=row["item_name_text"],
                    item_role=row["item_role"],
                    quantity=float(row["quantity"] or 1),
                    selection_group=row["selection_group"],
                    benefit_price_amount=float(row["benefit_price_amount"])
                    if row["benefit_price_amount"] is not None
                    else None,
                    discount_kind=row["discount_kind"],
                    resolution_method=row["resolution_method"],
                    resolution_score=float(row["resolution_score"])
                    if row["resolution_score"] is not None
                    else None,
                    alias_type=row["alias_type"],
                    alias_notes=row["alias_notes"],
                    snapshot=snapshot,
                )
            )
        return components

    def _component_payload(
        self,
        component: DealComponent,
        *,
        override_price: float | None = None,
    ) -> dict[str, Any]:
        snapshot = component.snapshot
        unit_price = override_price if override_price is not None else (snapshot.price_amount if snapshot else None)
        contributes_to_nutrition = True
        notes = component.alias_notes
        if component.alias_type == "representative" and "soft drink" in normalize_menu_text(component.item_name_text):
            contributes_to_nutrition = False
            notes = (
                f"{component.alias_notes} Nutrition excluded because beverage choice varies."
                if component.alias_notes
                else "Nutrition excluded because beverage choice varies."
            )

        calories = None
        protein = None
        if snapshot and contributes_to_nutrition:
            calories = snapshot.calories * component.quantity if snapshot.calories is not None else None
            if snapshot.protein_ranking_eligible:
                protein = snapshot.protein_g * component.quantity if snapshot.protein_g is not None else None
            else:
                notes = (
                    f"{notes} Protein excluded from ranking because this item is classified as a beverage."
                    if notes
                    else "Protein excluded from ranking because this item is classified as a beverage."
                )

        total_price = unit_price * component.quantity if unit_price is not None else None
        return {
            "deal_menu_item_id": component.deal_menu_item_id,
            "menu_item_id": component.menu_item_id,
            "item_name_text": component.item_name_text,
            "item_role": component.item_role,
            "quantity": component.quantity,
            "unit_price_amount": unit_price,
            "total_price_amount": total_price,
            "calories": calories,
            "protein_g": protein,
            "contributes_to_price": True,
            "contributes_to_nutrition": contributes_to_nutrition,
            "resolution_score": component.resolution_score,
            "notes": notes,
        }

    def _finalize_option(
        self,
        *,
        option_key: str,
        option_label: str,
        evaluation_method: str,
        pricing_basis: str,
        nutrition_basis: str,
        items: list[dict[str, Any]],
        estimated_out_of_pocket_amount: float | None,
        regular_menu_total_amount: float | None,
        estimated_savings_amount: float | None,
        notes: str | None,
    ) -> dict[str, Any]:
        price_component_count = len([item for item in items if item["contributes_to_price"]])
        resolved_price_component_count = len(
            [item for item in items if item["contributes_to_price"] and item["unit_price_amount"] is not None]
        )
        nutrition_component_count = len([item for item in items if item["contributes_to_nutrition"]])
        resolved_nutrition_component_count = len(
            [item for item in items if item["contributes_to_nutrition"] and item["calories"] is not None]
        )

        total_calories = round(
            sum(item["calories"] for item in items if item["calories"] is not None),
            2,
        ) if any(item["calories"] is not None for item in items) else None
        total_protein = round(
            sum(item["protein_g"] for item in items if item["protein_g"] is not None),
            2,
        ) if any(item["protein_g"] is not None for item in items) else None

        protein_per_dollar = None
        calories_per_dollar = None
        if estimated_out_of_pocket_amount and estimated_out_of_pocket_amount > 0:
            if total_protein is not None:
                protein_per_dollar = round(total_protein / estimated_out_of_pocket_amount, 6)
            if total_calories is not None:
                calories_per_dollar = round(total_calories / estimated_out_of_pocket_amount, 6)

        protein_per_calorie = None
        if total_protein is not None and total_calories and total_calories > 0:
            protein_per_calorie = round(total_protein / total_calories, 6)

        value_score = None
        if (
            estimated_savings_amount is not None
            and estimated_out_of_pocket_amount
            and estimated_out_of_pocket_amount > 0
        ):
            value_score = round(estimated_savings_amount / estimated_out_of_pocket_amount, 6)

        ratios = []
        if price_component_count:
            ratios.append(resolved_price_component_count / price_component_count)
        if nutrition_component_count:
            ratios.append(resolved_nutrition_component_count / nutrition_component_count)
        completeness = round(sum(ratios) / len(ratios), 4) if ratios else 0.0

        resolution_scores = [item["resolution_score"] for item in items if item["resolution_score"] is not None]
        avg_resolution = sum(resolution_scores) / len(resolution_scores) if resolution_scores else 0.6
        confidence = round((avg_resolution * 0.6) + (completeness * 0.4), 4)

        return {
            "option_key": option_key,
            "option_label": option_label,
            "evaluation_method": evaluation_method,
            "pricing_basis": pricing_basis,
            "nutrition_basis": nutrition_basis,
            "estimated_out_of_pocket_amount": estimated_out_of_pocket_amount,
            "regular_menu_total_amount": regular_menu_total_amount,
            "estimated_savings_amount": estimated_savings_amount,
            "total_calories": total_calories,
            "total_protein_g": total_protein,
            "protein_per_dollar": protein_per_dollar,
            "protein_per_calorie": protein_per_calorie,
            "calories_per_dollar": calories_per_dollar,
            "value_score": value_score,
            "confidence_score": confidence,
            "completeness_score": completeness,
            "price_component_count": price_component_count,
            "resolved_price_component_count": resolved_price_component_count,
            "nutrition_component_count": nutrition_component_count,
            "resolved_nutrition_component_count": resolved_nutrition_component_count,
            "notes": notes,
            "items": items,
            "raw_payload": {
                "item_names": [item["item_name_text"] for item in items],
            },
        }

    def _sum_regular_prices(self, items: list[dict[str, Any]]) -> float | None:
        prices = [item["unit_price_amount"] for item in items if item["unit_price_amount"] is not None]
        expected = len([item for item in items if item["contributes_to_price"]])
        if not expected or len(prices) != expected:
            return None
        return round(sum(item["total_price_amount"] for item in items if item["total_price_amount"] is not None), 2)

    def _insert_option(self, cur, deal_id: int, option: dict[str, Any]) -> int:
        cur.execute(
            """
            INSERT INTO deal_evaluated_options (
                deal_id,
                option_key,
                option_label,
                evaluation_method,
                pricing_basis,
                nutrition_basis,
                estimated_out_of_pocket_amount,
                regular_menu_total_amount,
                estimated_savings_amount,
                total_calories,
                total_protein_g,
                protein_per_dollar,
                protein_per_calorie,
                calories_per_dollar,
                value_score,
                confidence_score,
                completeness_score,
                price_component_count,
                resolved_price_component_count,
                nutrition_component_count,
                resolved_nutrition_component_count,
                notes,
                raw_payload
            )
            VALUES (
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s
            )
            RETURNING id
            """,
            (
                deal_id,
                option["option_key"],
                option["option_label"],
                option["evaluation_method"],
                option["pricing_basis"],
                option["nutrition_basis"],
                option["estimated_out_of_pocket_amount"],
                option["regular_menu_total_amount"],
                option["estimated_savings_amount"],
                option["total_calories"],
                option["total_protein_g"],
                option["protein_per_dollar"],
                option["protein_per_calorie"],
                option["calories_per_dollar"],
                option["value_score"],
                option["confidence_score"],
                option["completeness_score"],
                option["price_component_count"],
                option["resolved_price_component_count"],
                option["nutrition_component_count"],
                option["resolved_nutrition_component_count"],
                option["notes"],
                psycopg2.extras.Json(option["raw_payload"]),
            ),
        )
        return cur.fetchone()["id"]

    def _mark_best_options(self, cur, brand_id: int) -> None:
        cur.execute(
            """
            UPDATE deal_evaluated_options deo
               SET is_best_value = FALSE,
                   is_best_protein_per_dollar = FALSE,
                   is_best_protein_per_calorie = FALSE
             WHERE deo.deal_id IN (
                SELECT id
                FROM deals
                WHERE brand_id = %s
             )
            """,
            (brand_id,),
        )

        flag_queries = {
            "is_best_value": """
                SELECT deo.id
                FROM deal_evaluated_options deo
                JOIN deals d ON d.id = deo.deal_id
                WHERE d.brand_id = %s
                  AND deo.value_score IS NOT NULL
                ORDER BY deo.value_score DESC, deo.completeness_score DESC, deo.confidence_score DESC
                LIMIT 1
            """,
            "is_best_protein_per_dollar": """
                SELECT deo.id
                FROM deal_evaluated_options deo
                JOIN deals d ON d.id = deo.deal_id
                WHERE d.brand_id = %s
                  AND deo.protein_per_dollar IS NOT NULL
                ORDER BY deo.protein_per_dollar DESC, deo.completeness_score DESC, deo.confidence_score DESC
                LIMIT 1
            """,
            "is_best_protein_per_calorie": """
                SELECT deo.id
                FROM deal_evaluated_options deo
                JOIN deals d ON d.id = deo.deal_id
                WHERE d.brand_id = %s
                  AND deo.protein_per_calorie IS NOT NULL
                ORDER BY deo.protein_per_calorie DESC, deo.completeness_score DESC, deo.confidence_score DESC
                LIMIT 1
            """,
        }

        for column_name, query in flag_queries.items():
            cur.execute(query, (brand_id,))
            row = cur.fetchone()
            if not row:
                continue
            cur.execute(
                f"UPDATE deal_evaluated_options SET {column_name} = TRUE WHERE id = %s",
                (row["id"],),
            )

    def _confidence_score(self, confidence: str) -> float:
        mapping = {
            "low": 0.45,
            "medium": 0.65,
            "high": 0.82,
            "confirmed": 0.95,
        }
        return mapping.get(confidence, 0.6)

    def _first_amount(self, *values: Any) -> float | None:
        for value in values:
            if value is None:
                continue
            return float(value)
        return None


# ---------------------------------------------------------------------------
# Chain-specific engines
# ---------------------------------------------------------------------------

class McDonaldsDealEngine(BaseDealEngine):
    chain_slug = "mcdonald_s"
    _ALIAS_ROWS = _MCDONALDS_ALIAS_ROWS


class JackInTheBoxDealEngine(BaseDealEngine):
    chain_slug = "jack_in_the_box"
    _ALIAS_ROWS = _JITB_ALIAS_ROWS


class WendysDealEngine(BaseDealEngine):
    chain_slug = "wendy_s"
    _ALIAS_ROWS = _WENDYS_ALIAS_ROWS


class SonicDealEngine(BaseDealEngine):
    chain_slug = "sonic_drive_in"
    _ALIAS_ROWS = _SONIC_ALIAS_ROWS


_WHATABURGER_ALIAS_ROWS: tuple[dict[str, str], ...] = (
    {
        "alias_text": "small fries",
        "target_name": "French Fries",
        "alias_type": "representative",
        "confidence": "medium",
        "notes": "Menu lists a single 'French Fries' entry; used as representative for any fry size in deal copy.",
    },
    {
        "alias_text": "small drink",
        "target_name": "Soft Drinks & Tea",
        "alias_type": "representative",
        "confidence": "medium",
        "notes": "Representative beverage for price modeling; nutrition varies by drink choice.",
    },
    {
        "alias_text": "grilled chicken sandwich",
        "target_name": "Grilled Chicken Sandwich",
        "alias_type": "manual",
        "confidence": "confirmed",
        "notes": "Exact name match; alias ensures resolution even if deal copy omits capitalisation.",
    },
)


class WhataburgerDealEngine(BaseDealEngine):
    chain_slug = "whataburger"
    _ALIAS_ROWS = _WHATABURGER_ALIAS_ROWS


_BURGER_KING_ALIAS_ROWS: tuple[dict[str, str], ...] = (
    {
        "alias_text": "small fries",
        "target_name": "French Fries",
        "alias_type": "representative",
        "confidence": "medium",
        "notes": "Deal copy uses 'small fries'; menu lists a single French Fries entry used as representative.",
    },
    {
        "alias_text": "large fries",
        "target_name": "French Fries",
        "alias_type": "representative",
        "confidence": "medium",
        "notes": "Deal copy uses 'large fries'; menu lists a single French Fries entry used as representative.",
    },
    {
        "alias_text": "original chicken sandwich",
        "target_name": "Crispy Chicken Sandwich",
        "alias_type": "manual",
        "confidence": "medium",
        "notes": "BK deal copy uses 'Original Chicken Sandwich'; closest current menu item is Crispy Chicken Sandwich.",
    },
    {
        "alias_text": "vanilla shake",
        "target_name": "Hand-Spun Shakes (Vanilla, Strawberry, or Chocolate)",
        "alias_type": "representative",
        "confidence": "medium",
        "notes": "Representative shake for price modeling; nutrition varies by flavor.",
    },
    {
        "alias_text": "oreo cookie shake",
        "target_name": "Hand-Spun Shakes (Vanilla, Strawberry, or Chocolate)",
        "alias_type": "representative",
        "confidence": "medium",
        "notes": "Representative shake; Oreo variant may be seasonal.",
    },
    {
        "alias_text": "soft serve cup or cone",
        "target_name": "Soft Serve (Cup or Cone)",
        "alias_type": "manual",
        "confidence": "confirmed",
        "notes": "Exact menu name match; alias handles case normalization.",
    },
    {
        "alias_text": "10 piece nuggets",
        "target_name": "Chicken Nuggets",
        "alias_type": "manual",
        "confidence": "confirmed",
        "notes": "Deal copy specifies quantity; maps to the base Chicken Nuggets menu item.",
    },
)


class BurgerKingDealEngine(BaseDealEngine):
    chain_slug = "burger_king"
    _ALIAS_ROWS = _BURGER_KING_ALIAS_ROWS


_TACO_BELL_ALIAS_ROWS: tuple[dict[str, str], ...] = (
    {
        "alias_text": "medium fountain drink",
        "target_name": "Pepsi",
        "alias_type": "representative",
        "confidence": "medium",
        "notes": "Representative fountain soft drink for price modeling only; nutrition varies by drink choice.",
    },
    {
        "alias_text": "drinks",
        "target_name": "Pepsi",
        "alias_type": "representative",
        "confidence": "medium",
        "notes": "Deal copy just says 'drinks' (Party Pack); representative fountain soft drink for price modeling only.",
    },
    {
        "alias_text": "freeze",
        "target_name": "MTN DEW Baja Blast Freeze",
        "alias_type": "representative",
        "confidence": "medium",
        "notes": "Deal copy says 'Freeze' with no flavor specified; Taco Bell's flagship Freeze used as representative.",
    },
)


class TacoBellDealEngine(BaseDealEngine):
    chain_slug = "taco_bell"
    _ALIAS_ROWS = _TACO_BELL_ALIAS_ROWS


class DominosDealEngine(BaseDealEngine):
    chain_slug = "domino_s"
    # No alias rows: `dominos.py`'s deal_items text ("Pepperoni Pizza (Hand
    # Tossed)") is written to match the existing menu item's name exactly.
