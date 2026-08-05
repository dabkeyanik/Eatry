"""
audit.py — run the verification rules over the live database, read-only.

Answers "what would change if the rules in `verification.py` were enforced?"
without changing anything. `--fix` is offered separately and prints the exact
SQL it would run first.

    python3 -m foodeals.cli audit
    python3 -m foodeals.cli audit --brand mcdonald_s --verbose
"""

from __future__ import annotations

import json
import os
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import psycopg2
import psycopg2.extras
from dotenv import load_dotenv

from .classification import classify_menu_item
from .verification import Report, check_price_provenance, verify_brand_menu

_REPO_ROOT = Path(__file__).resolve().parents[2]

load_dotenv(_REPO_ROOT / "backend" / ".env", override=False)

#: Every row this command is about to change, as it was before. `audit-fix`
#: rewrites 462 of 1,124 menu items and blanks 51 nutrition rows in one
#: transaction; being able to say exactly what each of them held an instant
#: earlier is the difference between a correction and a leap.
RESTORE_POINT = _REPO_ROOT / ".phase0-restore-point.json"


def _connect():
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL not set — add it to backend/.env")
    return psycopg2.connect(url, cursor_factory=psycopg2.extras.RealDictCursor)


def _fetch_menu(cur, brand: str | None) -> dict[str, list[dict[str, Any]]]:
    sql = """
        SELECT b.slug AS brand_slug, mi.id, mi.name, mi.category, mi.description,
               mi.item_kind, mi.is_food, mi.is_beverage,
               mi.protein_ranking_eligible, mi.classification_source,
               n.calories, n.protein_g, n.serving_basis, n.nutrition_confidence
        FROM menu_items mi
        JOIN brands b ON b.id = mi.brand_id
        LEFT JOIN menu_item_nutrition n ON n.menu_item_id = mi.id
    """
    params: tuple[Any, ...] = ()
    if brand:
        sql += " WHERE b.slug = %s"
        params = (brand,)
    cur.execute(sql, params)

    by_brand: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in cur.fetchall():
        by_brand[row["brand_slug"]].append(dict(row))
    return by_brand


def _fetch_price_provenance(cur, brand: str | None) -> dict[str, list[dict[str, Any]]]:
    sql = """
        SELECT b.slug AS brand_slug, p.price_source_url
        FROM menu_item_price_observations p
        JOIN menu_items mi ON mi.id = p.menu_item_id
        JOIN brands b ON b.id = mi.brand_id
    """
    params: tuple[Any, ...] = ()
    if brand:
        sql += " WHERE b.slug = %s"
        params = (brand,)
    cur.execute(sql, params)

    by_brand: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in cur.fetchall():
        by_brand[row["brand_slug"]].append(dict(row))
    return by_brand


def _reclassification_diff(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Rows whose stored classification disagrees with the fixed classifier.

    Rows a human has already ruled on are skipped. They disagree with the
    classifier permanently and on purpose — that is the whole point of
    `classification_source = 'manual'` — so counting them here would leave a
    number that never goes to zero, and a number that never goes to zero stops
    being read.
    """
    changed = []
    for item in items:
        if item.get("classification_source") == "manual":
            continue
        fresh = classify_menu_item(
            item_name=item.get("name") or "",
            category=item.get("category"),
            description=item.get("description"),
        )
        if (
            fresh["item_kind"] != item.get("item_kind")
            or fresh["is_beverage"] != item.get("is_beverage")
            or fresh["protein_ranking_eligible"] != item.get("protein_ranking_eligible")
        ):
            changed.append({**item, "fresh": fresh})
    return changed


def run_audit(brand: str | None = None, verbose: bool = False) -> int:
    conn = _connect()
    try:
        with conn.cursor() as cur:
            by_brand = _fetch_menu(cur, brand)
            prices_by_brand = _fetch_price_provenance(cur, brand)

            print("=" * 72)
            print("MENU DATA AUDIT — read-only, nothing is written")
            print("=" * 72)

            total = Report()
            reclassified_total = 0
            newly_ineligible_total = 0

            for slug in sorted(by_brand):
                items = by_brand[slug]
                report = verify_brand_menu(slug, items)
                report.extend(
                    check_price_provenance(prices_by_brand.get(slug, []), slug)
                )
                changed = _reclassification_diff(items)
                reclassified_total += len(changed)
                newly_ineligible = [
                    c
                    for c in changed
                    if c["protein_ranking_eligible"]
                    and not c["fresh"]["protein_ranking_eligible"]
                ]
                newly_ineligible_total += len(newly_ineligible)
                total.extend(report)

                flag = "FAIL" if report.errors else ("warn" if report.warnings else "ok")
                print(
                    f"\n{slug:20} items={len(items):5} {flag:5} "
                    f"reclassified={len(changed):4} newly_ineligible={len(newly_ineligible)}"
                )
                if report.findings:
                    print(f"  {report.summary()}")
                if verbose:
                    for f in report.findings[:12]:
                        print(f"    {f}")
                    if len(report.findings) > 12:
                        print(f"    … {len(report.findings) - 12} more")
                    for c in newly_ineligible[:8]:
                        print(
                            f"    reclass: {c['name'][:44]:44} "
                            f"{c['item_kind']} -> {c['fresh']['item_kind']}"
                        )

            print("\n" + "=" * 72)
            print(f"errors   {len(total.errors)}")
            print(f"warnings {len(total.warnings)}")
            print(f"items whose classification changes  {reclassified_total}")
            print(f"items that stop being rankable      {newly_ineligible_total}")
            print("=" * 72)

            # The headline number: how much of the ranking survives the rules.
            with conn.cursor() as cur2:
                cur2.execute(
                    """
                    SELECT count(*) AS n FROM menu_items mi
                    JOIN menu_item_nutrition nt ON nt.menu_item_id = mi.id
                    WHERE mi.protein_ranking_eligible
                      AND EXISTS (SELECT 1 FROM menu_item_price_observations p
                                  WHERE p.menu_item_id = mi.id)
                    """
                )
                print(f"\nitems currently rankable: {cur2.fetchone()['n']}")

            print(
                "\nNote: `nutrition_per_100g` is a whole-brand error. Where it "
                "fires, no item from that brand can be ranked by protein per "
                "dollar until nutrition is re-sourced per serving (roadmap "
                "Phase 1.1)."
            )
            return 1 if total.errors else 0
    finally:
        conn.close()


def _reclassification_statements(by_brand: dict[str, list[dict[str, Any]]]) -> list[tuple[str, tuple]]:
    statements: list[tuple[str, tuple]] = []
    for items in by_brand.values():
        for change in _reclassification_diff(items):
            fresh = change["fresh"]
            statements.append(
                (
                    "UPDATE menu_items SET item_kind = %s, is_food = %s, "
                    "is_beverage = %s, protein_ranking_eligible = %s, "
                    "updated_at = NOW() WHERE id = %s",
                    (
                        fresh["item_kind"],
                        fresh["is_food"],
                        fresh["is_beverage"],
                        fresh["protein_ranking_eligible"],
                        change["id"],
                    ),
                )
            )
    return statements


# Nutrition rows that failed a plausibility rule are nulled rather than
# deleted: the item stays, the claim about it does not. Re-sourcing in Phase
# 1.1 fills them back in.
_QUARANTINE_SQL = """
UPDATE menu_item_nutrition SET calories = NULL, protein_g = NULL
WHERE menu_item_id = ANY(%s)
"""


def _write_restore_point(
    conn,
    by_brand: dict[str, list[dict[str, Any]]],
    quarantine_ids: list[int],
) -> Path:
    """Snapshot every row about to change, before anything changes.

    Written to disk rather than a database table on purpose: if the thing you
    need to undo is a database write, the undo instructions should not live
    where the damage is.
    """
    changing_ids = {
        change["id"]
        for items in by_brand.values()
        for change in _reclassification_diff(items)
    }
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT id, name, item_kind, is_food, is_beverage,
                   protein_ranking_eligible
            FROM menu_items WHERE id = ANY(%s)
            """,
            (sorted(changing_ids),),
        )
        menu_items = [dict(row) for row in cur.fetchall()]

        cur.execute(
            """
            SELECT menu_item_id, calories, protein_g, carbs_g, fat_g,
                   serving_basis, nutrition_source_name, nutrition_confidence
            FROM menu_item_nutrition WHERE menu_item_id = ANY(%s)
            """,
            (sorted(quarantine_ids),),
        )
        nutrition = [dict(row) for row in cur.fetchall()]

    payload = {
        "written_at": datetime.now(timezone.utc).isoformat(),
        "note": (
            "Pre-change snapshot for `foodeals.cli audit-fix --apply`. "
            "menu_items rows are about to be reclassified; "
            "menu_item_nutrition rows are about to have calories and "
            "protein_g set to NULL."
        ),
        "menu_items": menu_items,
        "menu_item_nutrition": nutrition,
    }
    RESTORE_POINT.write_text(
        json.dumps(payload, indent=2, sort_keys=True, default=str), encoding="utf-8"
    )
    return RESTORE_POINT


def run_fix(brand: str | None = None, apply: bool = False) -> int:
    """Show, and optionally apply, the corrections the audit implies.

    Dry run by default. Nothing is written unless `apply` is true.
    """
    conn = _connect()
    try:
        with conn.cursor() as cur:
            by_brand = _fetch_menu(cur, brand)

        statements = _reclassification_statements(by_brand)

        quarantine_ids: list[int] = []
        for slug, items in by_brand.items():
            report = verify_brand_menu(slug, items)
            bad_names = {f.subject for f in report.errors if f.rule in {
                "beverage_protein", "condiment_protein", "protein_out_of_range",
                "calories_out_of_range", "protein_exceeds_energy",
                "protein_negative", "calories_negative",
            }}
            for item in items:
                if item.get("name") in bad_names and item.get("calories") is not None:
                    quarantine_ids.append(item["id"])

        print(f"reclassify        {len(statements)} menu_items")
        print(f"quarantine        {len(quarantine_ids)} nutrition rows")

        if not apply:
            print("\nDRY RUN — nothing written. Re-run with --apply to commit.")
            print("\nSample of what would run:")
            for sql, params in statements[:3]:
                print(f"  {sql % tuple(repr(p) for p in params)}")
            if quarantine_ids:
                print(f"  {_QUARANTINE_SQL.strip()}  -- ids: {quarantine_ids[:8]}…")
            return 0

        _write_restore_point(conn, by_brand, quarantine_ids)
        print(f"restore point     {RESTORE_POINT}")

        with conn.cursor() as cur:
            for sql, params in statements:
                cur.execute(sql, params)
            if quarantine_ids:
                cur.execute(_QUARANTINE_SQL, (quarantine_ids,))
        conn.commit()
        print(f"\nAPPLIED: {len(statements)} reclassified, "
              f"{len(quarantine_ids)} nutrition rows quarantined.")
        return 0
    finally:
        conn.close()
