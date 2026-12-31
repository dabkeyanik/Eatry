"""
db_writer.py - writes parsed deals and menu items into the current FoodDeals schema.

Expected database objects come from backend/schema.sql.
"""

from __future__ import annotations

import os
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import psycopg2
import psycopg2.extras
from dotenv import load_dotenv

from .classification import classify_menu_item
from .deal_linker import (
    BaseDealEngine,
    BurgerKingDealEngine,
    DominosDealEngine,
    JackInTheBoxDealEngine,
    McDonaldsDealEngine,
    SonicDealEngine,
    TacoBellDealEngine,
    WendysDealEngine,
    WhataburgerDealEngine,
)
from .models import DealRecord, MenuItem

_DEAL_ENGINES: dict[str, BaseDealEngine] = {
    "mcdonald_s": McDonaldsDealEngine(),
    "burger_king": BurgerKingDealEngine(),
    "jack_in_the_box": JackInTheBoxDealEngine(),
    "wendy_s": WendysDealEngine(),
    "sonic_drive_in": SonicDealEngine(),
    "whataburger": WhataburgerDealEngine(),
    "taco_bell": TacoBellDealEngine(),
    "domino_s": DominosDealEngine(),
}

_BACKEND_ENV = Path(__file__).resolve().parents[2] / "backend" / ".env"
load_dotenv(_BACKEND_ENV, override=False)

_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")
_PRICE_RE = re.compile(r"\$(\d+(?:\.\d{1,2})?)")
_TRADEMARK_RE = re.compile(r"[®™]")

# Every chain's price observations come from this one aggregator today
# (roadmap §1.5) — recorded here rather than only in a code comment so it
# reaches the database (step 1.4).
_PRICE_SOURCE_NAME = "fastfoodmenuprices.com"


@dataclass
class WriteResult:
    chain_name: str
    brands_inserted: int = 0
    source_definitions_touched: int = 0
    menu_items_upserted: int = 0
    nutrition_upserted: int = 0
    price_observations_inserted: int = 0
    deals_upserted: int = 0
    deal_items_inserted: int = 0
    deal_conditions_inserted: int = 0
    deal_tags_inserted: int = 0
    aliases_seeded: int = 0
    deal_items_resolved: int = 0
    evaluated_options_written: int = 0
    skipped_no_price: int = 0

    def __str__(self) -> str:
        return (
            f"brands={self.brands_inserted} "
            f"source_defs={self.source_definitions_touched} "
            f"menu_items={self.menu_items_upserted} "
            f"nutrition={self.nutrition_upserted} "
            f"price_obs={self.price_observations_inserted} "
            f"deals={self.deals_upserted} "
            f"deal_items={self.deal_items_inserted} "
            f"deal_conditions={self.deal_conditions_inserted} "
            f"deal_tags={self.deal_tags_inserted} "
            f"aliases={self.aliases_seeded} "
            f"resolved={self.deal_items_resolved} "
            f"evaluated={self.evaluated_options_written} "
            f"skipped_no_price={self.skipped_no_price}"
        )


def _normalize_key(text: str) -> str:
    lowered = _TRADEMARK_RE.sub("", text).lower()
    lowered = unicodedata.normalize("NFD", lowered)
    lowered = "".join(ch for ch in lowered if not unicodedata.combining(ch))
    lowered = _NON_ALNUM_RE.sub(" ", lowered)
    return " ".join(lowered.split())


def _slugify(text: str) -> str:
    return _normalize_key(text).replace(" ", "_")


def _canonical_key(text: str) -> str:
    return _normalize_key(text).replace(" ", "_")


def _parse_price(price_text: str) -> float | None:
    match = _PRICE_RE.search(price_text or "")
    return float(match.group(1)) if match else None


def _confidence_score(confidence: str) -> float:
    mapping = {
        "low": 0.35,
        "medium": 0.65,
        "high": 0.85,
        "confirmed": 0.95,
    }
    return mapping.get(confidence, 0.5)


def _infer_deal_type(deal: DealRecord) -> str:
    if deal.deal_type and deal.deal_type != "other":
        return deal.deal_type

    text = f"{deal.title} {deal.offer_text}".lower()
    if "buy one, add one" in text:
        return "add_on_price"
    if "meal deal" in text:
        return "bundle_price"
    if "bogo" in text or "buy one" in text:
        return "bogo"
    if "free deliver" in text:
        return "free_delivery"
    if "free" in text:
        return "free_item"
    if "% off" in text:
        return "percent_off"
    if "value" in text:
        return "value_menu"
    return "fixed_off"


def _headline_value_text(deal: DealRecord) -> str:
    if deal.price_text:
        return deal.price_text
    if "free" in deal.title.lower():
        return "Free"
    return deal.title


class DBWriter:
    def __init__(self) -> None:
        database_url = os.environ.get("DATABASE_URL", "").strip()
        if not database_url:
            raise RuntimeError(
                f"DATABASE_URL not set. Add it to {_BACKEND_ENV} or set it as an environment variable."
            )
        self.con = psycopg2.connect(
            database_url,
            cursor_factory=psycopg2.extras.RealDictCursor,
        )

    def close(self) -> None:
        self.con.close()

    def __enter__(self) -> DBWriter:
        return self

    def __exit__(self, *_) -> None:
        self.close()

    def write_deals(
        self,
        chain_name: str,
        deals: list[DealRecord],
        *,
        expire_source_like: str | None = None,
    ) -> WriteResult:
        """Upsert `deals` and expire the brand's other active deals.

        expire_source_like limits the expiry to deals whose source_url
        matches it (SQL LIKE): a second source for a chain (the reviewed
        promotions page) must not expire the official scraper's deals, nor
        they its. With it, an empty `deals` expires just that source's."""
        result = WriteResult(chain_name=chain_name)
        with self.con.cursor() as cur:
            brand_id = self._get_or_create_brand(cur, chain_name, result)
            tag_ids = self._load_tag_ids(cur)
            seen_keys: list[str] = []

            for deal in deals:
                self._upsert_source_definition(cur, brand_id, deal, result)
                deal_id, canonical_key = self._upsert_deal(cur, brand_id, deal, result)
                seen_keys.append(canonical_key)
                self._replace_deal_children(cur, brand_id, deal_id, deal, tag_ids, result)

            if expire_source_like is not None:
                cur.execute(
                    """
                    UPDATE deals
                       SET status = 'expired',
                           updated_at = NOW()
                     WHERE brand_id = %s
                       AND status = 'active'
                       AND source_url LIKE %s
                       AND NOT (canonical_key = ANY(%s))
                    """,
                    (brand_id, expire_source_like, seen_keys),
                )
            elif seen_keys:
                cur.execute(
                    """
                    UPDATE deals
                       SET status = 'expired',
                           updated_at = NOW()
                     WHERE brand_id = %s
                       AND status = 'active'
                       AND NOT (canonical_key = ANY(%s))
                    """,
                    (brand_id, seen_keys),
                )
            else:
                cur.execute(
                    "UPDATE deals SET status = 'expired', updated_at = NOW() WHERE brand_id = %s AND status = 'active'",
                    (brand_id,),
                )

            self._run_post_write_enrichment(cur, chain_name, brand_id, result)

        self.con.commit()
        return result

    def active_menu_item_ids(self, brand_slug: str) -> dict[str, int]:
        """Exact menu name -> id for a brand's active items (read only)."""
        with self.con.cursor() as cur:
            cur.execute(
                """
                SELECT mi.name, mi.id FROM menu_items mi JOIN brands b ON b.id = mi.brand_id
                 WHERE b.slug = %s AND mi.is_active
                """,
                (brand_slug,),
            )
            return {row["name"]: row["id"] for row in cur.fetchall()}

    def write_menu_items(
        self,
        chain_name: str,
        items: list[MenuItem],
        price_source_url: str | None = None,
        price_source_name: str | None = None,
        observed_at: str | None = None,
    ) -> WriteResult:
        """Upsert items, their nutrition, and one price observation each.

        `price_source_name` defaults to fastfoodmenuprices.com whenever a
        source URL is given. `observed_at` (ISO date or timestamp) is for a
        dated, reviewed price list: the observation keeps the date the price
        was seen instead of now, and an identical observation already stored
        is not written again, so re-running the weekly job adds nothing.
        """
        result = WriteResult(chain_name=chain_name)
        with self.con.cursor() as cur:
            brand_id = self._get_or_create_brand(cur, chain_name, result)

            for item in items:
                item_id = self._upsert_menu_item(
                    cur,
                    brand_id=brand_id,
                    item_name=item.name,
                    category=item.category,
                    description=item.description,
                    result=result,
                )
                if item.calories is not None:
                    self._upsert_menu_item_nutrition(cur, item_id, item, result)
                if item.price is not None:
                    self._insert_price_observation(
                        cur, item_id, item.price, result,
                        price_source_url=price_source_url,
                        price_source_name=price_source_name,
                        observed_at=observed_at,
                    )
                else:
                    result.skipped_no_price += 1

        self.con.commit()
        return result

    def write_external_prices(
        self,
        brand_slug: str,
        prices: list[tuple[str, float, bool]],
        *,
        source_name: str,
        source_url: str,
        observed_at: str,
        max_ratio: float = 1.8,
    ) -> dict:
        """Add one dated price observation per (canonical_key, price) to
        items that already exist and are active. Never creates an item.

        A price more than `max_ratio` times above or below the item's
        newest price is not written but reported: a match that pairs two
        different items (a sandwich with its meal) shows up as a jump like
        that. The third element of each tuple lets one reviewed row past it. The newest observation wins in `get_top_items`, so a dated
        price here replaces an older one from another source.
        """
        report = {"written": 0, "unchanged": 0, "missing": [], "suspicious": []}
        with self.con.cursor() as cur:
            for ckey, price, jump_reviewed in prices:
                cur.execute(
                    """
                    SELECT mi.id, mi.name,
                           (SELECT p.price_amount FROM menu_item_price_observations p
                             WHERE p.menu_item_id = mi.id AND p.price_kind = 'base_menu'
                               AND p.price_amount > 0
                             ORDER BY p.observed_at DESC, p.id DESC LIMIT 1) AS latest
                    FROM menu_items mi JOIN brands b ON b.id = mi.brand_id
                    WHERE b.slug = %s AND mi.canonical_key = %s AND mi.is_active
                    """,
                    (brand_slug, ckey),
                )
                row = cur.fetchone()
                if not row:
                    report["missing"].append(ckey)
                    continue
                latest = float(row["latest"]) if row["latest"] is not None else None
                if latest and not jump_reviewed and not (1 / max_ratio <= price / latest <= max_ratio):
                    report["suspicious"].append(f"{row['name']}: {latest:.2f} -> {price:.2f}")
                    continue
                result = WriteResult(chain_name=brand_slug)
                self._insert_price_observation(
                    cur, row["id"], price, result,
                    price_source_url=source_url,
                    price_source_name=source_name,
                    observed_at=observed_at,
                )
                if result.price_observations_inserted:
                    report["written"] += 1
                else:
                    report["unchanged"] += 1
        self.con.commit()
        return report

    def retire_unlisted(self, chain_name: str, listed_names: list[str]) -> list[str]:
        """Mark the brand's active items that `listed_names` leaves out inactive.

        For a scraper that reads the chain's whole menu from one page: an item
        the page no longer lists (Subway's Flatizzas, or Hardee's items that a
        mislabelled page once wrote onto Carl's Jr.) otherwise keeps ranking on
        its last price forever. Nothing is deleted; prices and nutrition stay,
        and the upsert turns an item back on if the page lists it again.
        Returns the names it retired.
        """
        keys = sorted({_canonical_key(_TRADEMARK_RE.sub("", n).strip()) for n in listed_names})
        if not keys:
            return []
        with self.con.cursor() as cur:
            brand_id = self._get_or_create_brand(cur, chain_name, WriteResult(chain_name=chain_name))
            cur.execute(
                """
                UPDATE menu_items
                   SET is_active = FALSE, updated_at = NOW()
                 WHERE brand_id = %s
                   AND is_active
                   AND NOT (canonical_key = ANY(%s))
                RETURNING name
                """,
                (brand_id, keys),
            )
            retired = sorted(row["name"] for row in cur.fetchall())
        self.con.commit()
        return retired

    def evaluate_deals(self, chain_name: str) -> WriteResult:
        result = WriteResult(chain_name=chain_name)
        with self.con.cursor() as cur:
            brand_id = self._get_or_create_brand(cur, chain_name, result)
            self._run_post_write_enrichment(cur, chain_name, brand_id, result)
        self.con.commit()
        return result

    def _run_post_write_enrichment(
        self,
        cur,
        chain_name: str,
        brand_id: int,
        result: WriteResult,
    ) -> None:
        # A chain with no engine of its own (no aliases to seed) still gets
        # its deals priced: everything an engine does beyond aliases is in
        # the base class.
        engine = _DEAL_ENGINES.get(_slugify(chain_name)) or BaseDealEngine()
        result.aliases_seeded += engine.seed_aliases(cur, brand_id)
        result.deal_items_resolved += engine.resolve_deal_items(cur, brand_id)
        result.evaluated_options_written += engine.evaluate_deals(cur, brand_id)

    def _get_or_create_brand(self, cur, chain_name: str, result: WriteResult) -> int:
        slug = _slugify(chain_name)
        cur.execute("SELECT id FROM brands WHERE slug = %s", (slug,))
        row = cur.fetchone()
        if row:
            return row["id"]

        cur.execute(
            """
            INSERT INTO brands (slug, name, category)
            VALUES (%s, %s, %s)
            RETURNING id
            """,
            (slug, chain_name, "fast_food"),
        )
        result.brands_inserted += 1
        return cur.fetchone()["id"]

    def _upsert_source_definition(
        self,
        cur,
        brand_id: int,
        deal: DealRecord,
        result: WriteResult,
    ) -> None:
        source_kind = "offers_page"
        name_lower = (deal.source_name or "").lower()
        if "reward" in name_lower:
            source_kind = "rewards_page"
        elif "menu" in name_lower:
            source_kind = "menu_page"

        cur.execute(
            """
            INSERT INTO source_definitions (
                brand_id,
                source_name,
                source_kind,
                source_url,
                parser_name,
                parser_version,
                fetch_method,
                is_active
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, TRUE)
            ON CONFLICT (brand_id, source_name) DO UPDATE
                SET source_url = EXCLUDED.source_url,
                    source_kind = EXCLUDED.source_kind,
                    parser_name = EXCLUDED.parser_name,
                    parser_version = EXCLUDED.parser_version,
                    updated_at = NOW()
            """,
            (
                brand_id,
                deal.source_name,
                source_kind,
                deal.source_url,
                f"{deal.chain_slug}_parser",
                "v2",
                "http",
            ),
        )
        result.source_definitions_touched += 1

    def _upsert_menu_item(
        self,
        cur,
        *,
        brand_id: int,
        item_name: str,
        category: str | None = None,
        description: str | None = None,
        result: WriteResult,
    ) -> int:
        clean_name = _TRADEMARK_RE.sub("", item_name).strip()
        canonical_key = _canonical_key(clean_name)
        classification = classify_menu_item(
            item_name=clean_name,
            category=category,
            description=description,
        )
        cur.execute(
            """
            INSERT INTO menu_items (
                brand_id,
                canonical_key,
                name,
                category,
                description,
                item_kind,
                is_food,
                is_beverage,
                protein_ranking_eligible
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (brand_id, canonical_key) DO UPDATE
                SET name = EXCLUDED.name,
                    category = COALESCE(EXCLUDED.category, menu_items.category),
                    description = COALESCE(EXCLUDED.description, menu_items.description),
                    -- The classifier reads the item's name, and no rule in it
                    -- finds the head noun — which is how "Spicy Ranch" ranked
                    -- as food while "Avocado Ranch Sauce" beside it did not.
                    -- Where a human has since decided, that decision wins;
                    -- otherwise this rerun would quietly undo it and nobody
                    -- would look at the problem twice.
                    item_kind = CASE
                        WHEN menu_items.classification_source = 'manual'
                        THEN menu_items.item_kind ELSE EXCLUDED.item_kind END,
                    is_food = CASE
                        WHEN menu_items.classification_source = 'manual'
                        THEN menu_items.is_food ELSE EXCLUDED.is_food END,
                    is_beverage = CASE
                        WHEN menu_items.classification_source = 'manual'
                        THEN menu_items.is_beverage ELSE EXCLUDED.is_beverage END,
                    protein_ranking_eligible = CASE
                        WHEN menu_items.classification_source = 'manual'
                        THEN menu_items.protein_ranking_eligible
                        ELSE EXCLUDED.protein_ranking_eligible END,
                    -- Listed again: an item retire_unlisted retired comes back.
                    is_active = TRUE,
                    updated_at = NOW()
            RETURNING id
            """,
            (
                brand_id,
                canonical_key,
                clean_name,
                category or None,
                description or None,
                classification["item_kind"],
                classification["is_food"],
                classification["is_beverage"],
                classification["protein_ranking_eligible"],
            ),
        )
        result.menu_items_upserted += 1
        return cur.fetchone()["id"]

    def _upsert_menu_item_nutrition(
        self,
        cur,
        item_id: int,
        item: MenuItem,
        result: WriteResult,
    ) -> None:
        """Write a USDA-derived estimate — but never over a chain's own number.

        USDA FoodData Central reports generic foods per 100 g, and this path
        labels it honestly as such. It is a fallback, and it must lose to
        `nutrition/` — a chain publishing its own per-serving figure under the
        FDA labelling rule beats a fuzzy match against a generic food, always.
        That includes the `estimated` tier (a hand-transcribed third-party
        figure): still a real per-serving number for the right product, and
        still strictly better than a generic 100 g USDA guess.

        Without the WHERE clause below, one `menu --write-db` run would put
        the per-100 g numbers back on top of every item Phase 1.1 (or the
        nutrition/ pipeline's estimated-tier brands) re-sourced, silently,
        and the Big Mac would go back to reading 257 kcal.
        """
        cur.execute(
            """
            INSERT INTO menu_item_nutrition (
                menu_item_id,
                nutrition_source_name,
                serving_basis,
                serving_size_g,
                calories,
                protein_g,
                carbs_g,
                fat_g,
                nutrition_confidence,
                last_verified_at
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, NOW())
            ON CONFLICT (menu_item_id) DO UPDATE
                SET nutrition_source_name = EXCLUDED.nutrition_source_name,
                    serving_basis = EXCLUDED.serving_basis,
                    serving_size_g = EXCLUDED.serving_size_g,
                    calories = EXCLUDED.calories,
                    protein_g = EXCLUDED.protein_g,
                    carbs_g = EXCLUDED.carbs_g,
                    fat_g = EXCLUDED.fat_g,
                    nutrition_confidence = EXCLUDED.nutrition_confidence,
                    last_verified_at = NOW(),
                    updated_at = NOW()
            WHERE menu_item_nutrition.nutrition_confidence NOT IN ('confirmed', 'estimated')
            """,
            (
                item_id,
                "USDA FoodData Central",
                "per_100g",
                item.serving_size_g,
                item.calories,
                item.protein_g,
                item.carbs_g,
                item.fat_g,
                "medium",
            ),
        )
        result.nutrition_upserted += cur.rowcount

    def _insert_price_observation(
        self,
        cur,
        item_id: int,
        price_amount: float,
        result: WriteResult,
        price_source_url: str | None = None,
        price_source_name: str | None = None,
        observed_at: str | None = None,
    ) -> None:
        source_name = price_source_name or (_PRICE_SOURCE_NAME if price_source_url else None)
        if observed_at is not None:
            cur.execute(
                """
                SELECT 1 FROM menu_item_price_observations
                WHERE menu_item_id = %s AND price_kind = 'base_menu'
                  AND price_amount = %s AND observed_at = %s::timestamptz
                LIMIT 1
                """,
                (item_id, price_amount, observed_at),
            )
            if cur.fetchone():
                return
        cur.execute(
            """
            INSERT INTO menu_item_price_observations (
                menu_item_id,
                price_kind,
                price_amount,
                currency_code,
                observed_at,
                is_estimated,
                price_source_name,
                price_source_url
            )
            VALUES (%s, %s, %s, %s, COALESCE(%s::timestamptz, NOW()), %s, %s, %s)
            """,
            (
                item_id,
                "base_menu",
                price_amount,
                "USD",
                observed_at,
                True,
                source_name,
                price_source_url,
            ),
        )
        result.price_observations_inserted += 1

    def _upsert_deal(
        self,
        cur,
        brand_id: int,
        deal: DealRecord,
        result: WriteResult,
    ) -> tuple[int, str]:
        canonical_key = f"{_slugify(deal.chain_name)}:{_canonical_key(deal.title)}"
        deal_type = _infer_deal_type(deal)
        review_state = "auto_approved" if deal.confidence in {"high", "confirmed"} else "pending"
        headline_price = (
            deal.headline_price_amount
            if deal.headline_price_amount is not None
            else _parse_price(deal.price_text)
        )
        cur.execute(
            """
            INSERT INTO deals (
                brand_id,
                canonical_key,
                title,
                summary,
                offer_text,
                terms,
                source_name,
                source_url,
                deal_type,
                store_scope,
                status,
                review_state,
                confidence,
                parser_confidence_score,
                location_participation_confidence,
                price_text,
                headline_value_text,
                headline_price_amount,
                effective_price_amount,
                discount_amount,
                discount_percent,
                requires_app,
                requires_loyalty,
                requires_new_user,
                requires_promo_code,
                requires_delivery,
                requires_pickup,
                requires_dine_in,
                excludes_delivery,
                one_time_use,
                equal_or_lesser_value,
                limited_time,
                meal_deal,
                min_purchase_amount,
                minimum_quantity,
                start_at,
                end_at,
                last_seen_at,
                freshness_checked_at,
                raw_attributes
            )
            VALUES (
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'active', %s, %s, %s, %s,
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s, %s, NOW(), NOW(), %s
            )
            ON CONFLICT (canonical_key) DO UPDATE
                SET title = EXCLUDED.title,
                    summary = EXCLUDED.summary,
                    offer_text = EXCLUDED.offer_text,
                    terms = EXCLUDED.terms,
                    source_name = EXCLUDED.source_name,
                    source_url = EXCLUDED.source_url,
                    deal_type = EXCLUDED.deal_type,
                    store_scope = EXCLUDED.store_scope,
                    status = 'active',
                    review_state = EXCLUDED.review_state,
                    confidence = EXCLUDED.confidence,
                    parser_confidence_score = EXCLUDED.parser_confidence_score,
                    location_participation_confidence = EXCLUDED.location_participation_confidence,
                    price_text = EXCLUDED.price_text,
                    headline_value_text = EXCLUDED.headline_value_text,
                    headline_price_amount = EXCLUDED.headline_price_amount,
                    effective_price_amount = EXCLUDED.effective_price_amount,
                    discount_amount = EXCLUDED.discount_amount,
                    discount_percent = EXCLUDED.discount_percent,
                    requires_app = EXCLUDED.requires_app,
                    requires_loyalty = EXCLUDED.requires_loyalty,
                    requires_new_user = EXCLUDED.requires_new_user,
                    requires_promo_code = EXCLUDED.requires_promo_code,
                    requires_delivery = EXCLUDED.requires_delivery,
                    requires_pickup = EXCLUDED.requires_pickup,
                    requires_dine_in = EXCLUDED.requires_dine_in,
                    excludes_delivery = EXCLUDED.excludes_delivery,
                    one_time_use = EXCLUDED.one_time_use,
                    equal_or_lesser_value = EXCLUDED.equal_or_lesser_value,
                    limited_time = EXCLUDED.limited_time,
                    meal_deal = EXCLUDED.meal_deal,
                    min_purchase_amount = EXCLUDED.min_purchase_amount,
                    minimum_quantity = EXCLUDED.minimum_quantity,
                    start_at = EXCLUDED.start_at,
                    end_at = EXCLUDED.end_at,
                    last_seen_at = NOW(),
                    freshness_checked_at = NOW(),
                    raw_attributes = EXCLUDED.raw_attributes,
                    updated_at = NOW()
            RETURNING id
            """,
            (
                brand_id,
                canonical_key,
                deal.title,
                deal.summary or None,
                deal.offer_text or None,
                deal.terms or None,
                deal.source_name or None,
                deal.source_url or None,
                deal_type,
                "participating_locations"
                if deal.participating_locations_only
                else (deal.store_scope or "national"),
                review_state,
                deal.confidence,
                _confidence_score(deal.confidence),
                0.65 if deal.participating_locations_only else 0.95,
                deal.price_text or None,
                _headline_value_text(deal),
                headline_price,
                deal.effective_price_amount,
                deal.discount_amount,
                deal.discount_percent,
                deal.requires_app,
                deal.requires_loyalty,
                deal.requires_new_user,
                deal.requires_promo_code,
                deal.requires_delivery,
                deal.requires_pickup,
                deal.requires_dine_in,
                deal.excludes_delivery,
                deal.one_time_use,
                deal.equal_or_lesser_value,
                deal.limited_time,
                deal.meal_deal,
                deal.min_purchase_amount,
                deal.minimum_quantity,
                deal.start_at,
                deal.end_at,
                psycopg2.extras.Json(deal.raw_attributes or {}),
            ),
        )
        result.deals_upserted += 1
        return cur.fetchone()["id"], canonical_key

    def _replace_deal_children(
        self,
        cur,
        brand_id: int,
        deal_id: int,
        deal: DealRecord,
        tag_ids: dict[str, int],
        result: WriteResult,
    ) -> None:
        cur.execute("DELETE FROM deal_menu_items WHERE deal_id = %s", (deal_id,))
        cur.execute("DELETE FROM deal_conditions WHERE deal_id = %s", (deal_id,))
        cur.execute("DELETE FROM deal_tags WHERE deal_id = %s", (deal_id,))

        for item in deal.deal_items:
            item_name = str(item.get("item_name_text", "")).strip()
            if not item_name:
                continue
            # A caller that already knows the menu row (reviewed promotions,
            # matched by exact name) passes its id: upserting by name would
            # re-run the classifier on a row the menu scrape owns.
            menu_item_id = item.get("menu_item_id") or self._upsert_menu_item(
                cur,
                brand_id=brand_id,
                item_name=item_name,
                result=result,
            )
            cur.execute(
                """
                INSERT INTO deal_menu_items (
                    deal_id,
                    menu_item_id,
                    item_name_text,
                    item_role,
                    quantity,
                    size_text,
                    selection_group,
                    discount_kind,
                    benefit_price_amount,
                    benefit_text,
                    match_confidence,
                    notes
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    deal_id,
                    menu_item_id,
                    item_name,
                    item.get("item_role"),
                    item.get("quantity", 1),
                    item.get("size_text"),
                    item.get("selection_group"),
                    item.get("discount_kind"),
                    item.get("benefit_price_amount"),
                    item.get("benefit_text"),
                    item.get("match_confidence", "medium"),
                    item.get("notes"),
                ),
            )
            result.deal_items_inserted += 1

        for index, condition in enumerate(deal.conditions, start=1):
            cur.execute(
                """
                INSERT INTO deal_conditions (
                    deal_id,
                    condition_group,
                    condition_type,
                    operator_text,
                    value_text,
                    value_numeric,
                    unit,
                    display_text,
                    raw_text,
                    sort_order
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    deal_id,
                    condition.get("condition_group"),
                    condition.get("condition_type"),
                    condition.get("operator_text"),
                    condition.get("value_text"),
                    condition.get("value_numeric"),
                    condition.get("unit"),
                    condition.get("display_text"),
                    condition.get("raw_text"),
                    index,
                ),
            )
            result.deal_conditions_inserted += 1

        for slug in self._collect_deal_tag_slugs(deal):
            tag_id = tag_ids.get(slug)
            if tag_id is None:
                continue
            cur.execute(
                "INSERT INTO deal_tags (deal_id, tag_id) VALUES (%s, %s) ON CONFLICT DO NOTHING",
                (deal_id, tag_id),
            )
            result.deal_tags_inserted += 1

    def _load_tag_ids(self, cur) -> dict[str, int]:
        cur.execute("SELECT id, slug FROM tags")
        return {row["slug"]: row["id"] for row in cur.fetchall()}

    def _collect_deal_tag_slugs(self, deal: DealRecord) -> set[str]:
        tags: set[str] = set()

        if deal.requires_app:
            tags.add("app_required")
        if deal.requires_loyalty:
            tags.add("loyalty_required")
        if deal.requires_promo_code:
            tags.add("coupon_required")
        if deal.requires_new_user:
            tags.add("new_user_only")
        if deal.one_time_use:
            tags.add("one_time_use")
        if deal.limited_time:
            tags.add("limited_time")
        if deal.min_purchase_amount is not None:
            tags.add("min_purchase")
        if deal.meal_deal:
            tags.add("meal_deal")

        title_and_text = f"{deal.title} {deal.summary} {deal.offer_text}".lower()
        if "breakfast" in title_and_text:
            tags.add("breakfast")
        if "late night" in title_and_text:
            tags.add("late_night")

        for item in deal.deal_items:
            item_name = str(item.get("item_name_text", "")).lower()
            if "burger" in item_name or "mcdouble" in item_name or "cheeseburger" in item_name:
                tags.add("burger")
                tags.add("beef")
            if "chicken" in item_name or "mcnuggets" in item_name or "wrap" in item_name:
                tags.add("chicken")
            if "fries" in item_name or "hash brown" in item_name:
                tags.add("fries")
            if "drink" in item_name or "coffee" in item_name or "coke" in item_name or "sprite" in item_name:
                tags.add("drink")

        return tags
