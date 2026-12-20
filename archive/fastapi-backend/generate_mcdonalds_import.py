from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path
from typing import Any, Iterable


REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = REPO_ROOT / "scrapers" / "data" / "normalized" / "mcdonalds" / "latest.json"
DEFAULT_OUTPUT = REPO_ROOT / "backend" / "mcdonalds_import.sql"

NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")
TRADEMARK_RE = re.compile(r"[®™]")


def normalize_key(text: str) -> str:
    lowered = TRADEMARK_RE.sub("", text).lower()
    lowered = unicodedata.normalize("NFD", lowered)
    lowered = "".join(ch for ch in lowered if not unicodedata.combining(ch))
    lowered = NON_ALNUM_RE.sub(" ", lowered)
    return " ".join(lowered.split())


def slugify(text: str) -> str:
    return normalize_key(text).replace(" ", "_")


def canonical_key(text: str) -> str:
    return normalize_key(text).replace(" ", "_")


def sql_str(value: str | None) -> str:
    if value is None:
        return "NULL"
    sanitized = value.replace("$$", "$ $")
    return "'" + sanitized.replace("'", "''") + "'"


def sql_num(value: Any) -> str:
    return "NULL" if value is None else str(value)


def sql_bool(value: Any) -> str:
    if value is None:
        return "NULL"
    return "TRUE" if value else "FALSE"


def sql_json(value: Any) -> str:
    payload = json.dumps(value or {}, ensure_ascii=False).replace("'", "''")
    return "'" + payload + "'::jsonb"


def confidence_score(confidence: str) -> str:
    mapping = {
        "low": 0.35,
        "medium": 0.65,
        "high": 0.85,
        "confirmed": 0.95,
    }
    return str(mapping.get(confidence, 0.5))


def headline_value_text(deal: dict[str, Any]) -> str | None:
    if deal.get("price_text"):
        return str(deal["price_text"])
    title = str(deal.get("title", ""))
    if "free" in title.lower():
        return "Free"
    return title or None


def collect_tag_slugs(deal: dict[str, Any]) -> list[str]:
    tags: set[str] = set()

    if deal.get("requires_app"):
        tags.add("app_required")
    if deal.get("requires_loyalty"):
        tags.add("loyalty_required")
    if deal.get("requires_new_user"):
        tags.add("new_user_only")
    if deal.get("one_time_use"):
        tags.add("one_time_use")
    if deal.get("limited_time"):
        tags.add("limited_time")
    if deal.get("min_purchase_amount") is not None:
        tags.add("min_purchase")
    if deal.get("meal_deal"):
        tags.add("meal_deal")

    text_blob = " ".join(
        str(deal.get(key, "")) for key in ("title", "summary", "offer_text")
    ).lower()
    if "breakfast" in text_blob:
        tags.add("breakfast")
    if "late night" in text_blob:
        tags.add("late_night")

    for item in deal.get("deal_items") or []:
        item_name = str(item.get("item_name_text", "")).lower()
        if "burger" in item_name or "mcdouble" in item_name or "cheeseburger" in item_name:
            tags.update({"burger", "beef"})
        if "chicken" in item_name or "mcnuggets" in item_name or "wrap" in item_name:
            tags.add("chicken")
        if "fries" in item_name or "hash brown" in item_name:
            tags.add("fries")
        if any(term in item_name for term in ("drink", "coffee", "coke", "sprite", "soft drink")):
            tags.add("drink")

    return sorted(tags)


def emit_insert(lines: list[str], prefix: str, columns: Iterable[str], values: Iterable[str], suffix: str = ");") -> None:
    lines.append(prefix)
    lines.append("        " + ", ".join(columns))
    lines.append("    ) VALUES (")
    lines.append("        " + ", ".join(values))
    lines.append("    " + suffix)


def build_sql(payload: dict[str, Any]) -> str:
    chain_name = payload["chain_name"]
    brand_slug = slugify(chain_name)
    deals = payload.get("deals", [])

    lines: list[str] = []
    lines.append("BEGIN;")
    lines.append("")
    lines.append("-- Generated from scrapers/data/normalized/mcdonalds/latest.json")
    lines.append("")
    lines.append("INSERT INTO brands (slug, name, category)")
    lines.append(f"VALUES ({sql_str(brand_slug)}, {sql_str(chain_name)}, 'fast_food')")
    lines.append("ON CONFLICT (slug) DO UPDATE SET name = EXCLUDED.name, updated_at = NOW();")
    lines.append("")
    lines.append("INSERT INTO source_definitions (")
    lines.append("    brand_id,")
    lines.append("    source_name,")
    lines.append("    source_kind,")
    lines.append("    source_url,")
    lines.append("    parser_name,")
    lines.append("    parser_version,")
    lines.append("    fetch_method,")
    lines.append("    is_active")
    lines.append(")")
    lines.append("SELECT")
    lines.append("    id,")
    lines.append("    'deals',")
    lines.append("    'offers_page',")
    lines.append("    'https://www.mcdonalds.com/us/en-us/deals.html',")
    lines.append("    'mcdonalds_parser',")
    lines.append("    'v2',")
    lines.append("    'http',")
    lines.append("    TRUE")
    lines.append("FROM brands")
    lines.append(f"WHERE slug = {sql_str(brand_slug)}")
    lines.append("ON CONFLICT (brand_id, source_name) DO UPDATE")
    lines.append("SET")
    lines.append("    source_url = EXCLUDED.source_url,")
    lines.append("    source_kind = EXCLUDED.source_kind,")
    lines.append("    parser_name = EXCLUDED.parser_name,")
    lines.append("    parser_version = EXCLUDED.parser_version,")
    lines.append("    updated_at = NOW();")
    lines.append("")
    lines.append("DO $mcd_import$")
    lines.append("DECLARE")
    lines.append("    v_brand_id BIGINT;")
    lines.append("    v_deal_id INTEGER;")
    lines.append("    v_menu_item_id INTEGER;")
    lines.append("    v_tag_id BIGINT;")
    lines.append("BEGIN")
    lines.append(f"    SELECT id INTO v_brand_id FROM brands WHERE slug = {sql_str(brand_slug)};")

    for deal in deals:
        title = str(deal["title"])
        key = f"{brand_slug}:{canonical_key(title)}"
        review_state = "auto_approved" if deal.get("confidence") in {"high", "confirmed"} else "pending"
        store_scope = (
            "participating_locations"
            if deal.get("participating_locations_only")
            else (deal.get("store_scope") or "national")
        )
        lines.append("")
        lines.append("    INSERT INTO deals (")
        lines.append("        brand_id, canonical_key, title, summary, offer_text, terms,")
        lines.append("        source_name, source_url, deal_type, store_scope, status, review_state,")
        lines.append("        confidence, parser_confidence_score, location_participation_confidence,")
        lines.append("        price_text, headline_value_text, headline_price_amount, effective_price_amount,")
        lines.append("        discount_amount, discount_percent, requires_app, requires_loyalty,")
        lines.append("        requires_new_user, requires_promo_code, requires_delivery, requires_pickup,")
        lines.append("        requires_dine_in, excludes_delivery, one_time_use, equal_or_lesser_value,")
        lines.append("        limited_time, meal_deal, min_purchase_amount, minimum_quantity,")
        lines.append("        start_at, end_at, last_seen_at, freshness_checked_at, raw_attributes")
        lines.append("    ) VALUES (")
        lines.append(
            "        "
            + ", ".join(
                [
                    "v_brand_id",
                    sql_str(key),
                    sql_str(title),
                    sql_str(deal.get("summary")),
                    sql_str(deal.get("offer_text")),
                    sql_str(deal.get("terms")),
                    sql_str(deal.get("source_name")),
                    sql_str(deal.get("source_url")),
                    sql_str(deal.get("deal_type")),
                    sql_str(store_scope),
                    "'active'",
                    sql_str(review_state),
                    sql_str(deal.get("confidence")),
                    confidence_score(str(deal.get("confidence", "medium"))),
                    "0.65" if deal.get("participating_locations_only") else "0.95",
                    sql_str(deal.get("price_text")),
                    sql_str(headline_value_text(deal)),
                    sql_num(deal.get("headline_price_amount")),
                    sql_num(deal.get("effective_price_amount")),
                    sql_num(deal.get("discount_amount")),
                    sql_num(deal.get("discount_percent")),
                    sql_bool(deal.get("requires_app")),
                    sql_bool(deal.get("requires_loyalty")),
                    sql_bool(deal.get("requires_new_user")),
                    sql_bool(deal.get("requires_promo_code")),
                    sql_bool(deal.get("requires_delivery")),
                    sql_bool(deal.get("requires_pickup")),
                    sql_bool(deal.get("requires_dine_in")),
                    sql_bool(deal.get("excludes_delivery")),
                    sql_bool(deal.get("one_time_use")),
                    sql_bool(deal.get("equal_or_lesser_value")),
                    sql_bool(deal.get("limited_time")),
                    sql_bool(deal.get("meal_deal")),
                    sql_num(deal.get("min_purchase_amount")),
                    sql_num(deal.get("minimum_quantity")),
                    sql_str(deal.get("start_at")),
                    sql_str(deal.get("end_at")),
                    "NOW()",
                    "NOW()",
                    sql_json(deal.get("raw_attributes") or {}),
                ]
            )
        )
        lines.append("    )")
        lines.append("    ON CONFLICT (canonical_key) DO UPDATE SET")
        lines.append("        title = EXCLUDED.title,")
        lines.append("        summary = EXCLUDED.summary,")
        lines.append("        offer_text = EXCLUDED.offer_text,")
        lines.append("        terms = EXCLUDED.terms,")
        lines.append("        source_name = EXCLUDED.source_name,")
        lines.append("        source_url = EXCLUDED.source_url,")
        lines.append("        deal_type = EXCLUDED.deal_type,")
        lines.append("        store_scope = EXCLUDED.store_scope,")
        lines.append("        status = 'active',")
        lines.append("        review_state = EXCLUDED.review_state,")
        lines.append("        confidence = EXCLUDED.confidence,")
        lines.append("        parser_confidence_score = EXCLUDED.parser_confidence_score,")
        lines.append("        location_participation_confidence = EXCLUDED.location_participation_confidence,")
        lines.append("        price_text = EXCLUDED.price_text,")
        lines.append("        headline_value_text = EXCLUDED.headline_value_text,")
        lines.append("        headline_price_amount = EXCLUDED.headline_price_amount,")
        lines.append("        effective_price_amount = EXCLUDED.effective_price_amount,")
        lines.append("        discount_amount = EXCLUDED.discount_amount,")
        lines.append("        discount_percent = EXCLUDED.discount_percent,")
        lines.append("        requires_app = EXCLUDED.requires_app,")
        lines.append("        requires_loyalty = EXCLUDED.requires_loyalty,")
        lines.append("        requires_new_user = EXCLUDED.requires_new_user,")
        lines.append("        requires_promo_code = EXCLUDED.requires_promo_code,")
        lines.append("        requires_delivery = EXCLUDED.requires_delivery,")
        lines.append("        requires_pickup = EXCLUDED.requires_pickup,")
        lines.append("        requires_dine_in = EXCLUDED.requires_dine_in,")
        lines.append("        excludes_delivery = EXCLUDED.excludes_delivery,")
        lines.append("        one_time_use = EXCLUDED.one_time_use,")
        lines.append("        equal_or_lesser_value = EXCLUDED.equal_or_lesser_value,")
        lines.append("        limited_time = EXCLUDED.limited_time,")
        lines.append("        meal_deal = EXCLUDED.meal_deal,")
        lines.append("        min_purchase_amount = EXCLUDED.min_purchase_amount,")
        lines.append("        minimum_quantity = EXCLUDED.minimum_quantity,")
        lines.append("        start_at = EXCLUDED.start_at,")
        lines.append("        end_at = EXCLUDED.end_at,")
        lines.append("        last_seen_at = NOW(),")
        lines.append("        freshness_checked_at = NOW(),")
        lines.append("        raw_attributes = EXCLUDED.raw_attributes,")
        lines.append("        updated_at = NOW()")
        lines.append("    RETURNING id INTO v_deal_id;")
        lines.append("")
        lines.append("    DELETE FROM deal_menu_items WHERE deal_id = v_deal_id;")
        lines.append("    DELETE FROM deal_conditions WHERE deal_id = v_deal_id;")
        lines.append("    DELETE FROM deal_tags WHERE deal_id = v_deal_id;")

        for item in deal.get("deal_items") or []:
            item_name = str(item.get("item_name_text", "")).strip()
            if not item_name:
                continue
            clean_name = TRADEMARK_RE.sub("", item_name).strip()
            item_key = canonical_key(clean_name)
            lines.append("")
            lines.append("    INSERT INTO menu_items (brand_id, canonical_key, name, category, description)")
            lines.append(
                "    VALUES ("
                + ", ".join(
                    [
                        "v_brand_id",
                        sql_str(item_key),
                        sql_str(clean_name),
                        "NULL",
                        "NULL",
                    ]
                )
                + ")"
            )
            lines.append("    ON CONFLICT (brand_id, canonical_key) DO UPDATE")
            lines.append("        SET name = EXCLUDED.name, updated_at = NOW()")
            lines.append("    RETURNING id INTO v_menu_item_id;")
            lines.append("")
            lines.append("    INSERT INTO deal_menu_items (")
            lines.append("        deal_id, menu_item_id, item_name_text, item_role, quantity, size_text,")
            lines.append("        selection_group, discount_kind, benefit_price_amount, benefit_text,")
            lines.append("        match_confidence, notes")
            lines.append("    ) VALUES (")
            lines.append(
                "        "
                + ", ".join(
                    [
                        "v_deal_id",
                        "v_menu_item_id",
                        sql_str(item_name),
                        sql_str(item.get("item_role")),
                        sql_num(item.get("quantity", 1)),
                        sql_str(item.get("size_text")),
                        sql_str(item.get("selection_group")),
                        sql_str(item.get("discount_kind")),
                        sql_num(item.get("benefit_price_amount")),
                        sql_str(item.get("benefit_text")),
                        sql_str(item.get("match_confidence") or "medium"),
                        sql_str(item.get("notes")),
                    ]
                )
            )
            lines.append("    );")

        for index, condition in enumerate(deal.get("conditions") or [], start=1):
            lines.append("")
            lines.append("    INSERT INTO deal_conditions (")
            lines.append("        deal_id, condition_group, condition_type, operator_text,")
            lines.append("        value_text, value_numeric, unit, display_text, raw_text, sort_order")
            lines.append("    ) VALUES (")
            lines.append(
                "        "
                + ", ".join(
                    [
                        "v_deal_id",
                        sql_str(condition.get("condition_group")),
                        sql_str(condition.get("condition_type")),
                        sql_str(condition.get("operator_text")),
                        sql_str(condition.get("value_text")),
                        sql_num(condition.get("value_numeric")),
                        sql_str(condition.get("unit")),
                        sql_str(condition.get("display_text")),
                        sql_str(condition.get("raw_text")),
                        str(index),
                    ]
                )
            )
            lines.append("    );")

        for slug in collect_tag_slugs(deal):
            lines.append("")
            lines.append(f"    SELECT id INTO v_tag_id FROM tags WHERE slug = {sql_str(slug)};")
            lines.append("    IF v_tag_id IS NOT NULL THEN")
            lines.append("        INSERT INTO deal_tags (deal_id, tag_id) VALUES (v_deal_id, v_tag_id) ON CONFLICT DO NOTHING;")
            lines.append("    END IF;")

    lines.append("END $mcd_import$;")
    lines.append("")
    active_keys = ", ".join(sql_str(f"{brand_slug}:{canonical_key(deal['title'])}") for deal in deals)
    lines.append("UPDATE deals")
    lines.append("SET status = 'expired', updated_at = NOW()")
    lines.append(f"WHERE brand_id = (SELECT id FROM brands WHERE slug = {sql_str(brand_slug)})")
    lines.append("  AND status = 'active'")
    lines.append(f"  AND canonical_key NOT IN ({active_keys});")
    lines.append("")
    lines.append("COMMIT;")
    lines.append("")
    return "\n".join(lines)


def main() -> None:
    payload = json.loads(DEFAULT_INPUT.read_text(encoding="utf-8"))
    sql = build_sql(payload)
    DEFAULT_OUTPUT.write_text(sql, encoding="utf-8")
    print(DEFAULT_OUTPUT)


if __name__ == "__main__":
    main()
