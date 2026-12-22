"""
writer.py — put chain-published nutrition into the database, per serving.

This is the half of Phase 1.1 that changes what the site shows. Reading
McDonald's correctly does nothing on its own while the database still holds
the per-100 g figure a fuzzy USDA match produced.

Three things happen between a fetched fact and a written row, and the middle
one is the layer the pipeline never had:

    fetch  ->  link  ->  verify  ->  write

`link` (see `linker.py`) refuses to guess which stored row a fact belongs to.
`verify` (see `verification.py`) refuses to write a value that does not make
sense for the item it landed on — a drink with 16 g of protein is a link
that went wrong, and catching it here is cheaper than catching it on the
home screen. Both refusals leave the row alone rather than writing something
plausible-looking, because a missing number is visibly missing and a wrong
one is not.

Dry run by default. `--apply` is a separate word you have to type.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Sequence

import psycopg2
import psycopg2.extras
from dotenv import load_dotenv

from .. import verification
from ..verification import Report
from .base import CONFIRMED, PER_SERVING, NutritionFact
from .linker import Link, LinkResult, link_facts

load_dotenv(Path(__file__).resolve().parents[3] / "backend" / ".env", override=False)


@dataclass
class WriteReport:
    brand_slug: str
    fetched: int = 0
    linked: int = 0
    unlinked: int = 0
    rejected: int = 0
    written: int = 0
    stale_per_100g: int = 0
    link_result: LinkResult | None = None
    findings: Report = field(default_factory=Report)

    def summary(self) -> str:
        return (
            f"{self.brand_slug}: fetched={self.fetched} linked={self.linked} "
            f"unlinked={self.unlinked} rejected={self.rejected} "
            f"written={self.written} blanked_per_100g={self.stale_per_100g}"
        )


def connect():
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL not set — add it to backend/.env")
    return psycopg2.connect(url, cursor_factory=psycopg2.extras.RealDictCursor)


def load_brand_menu(cur, brand_slug: str) -> list[dict[str, Any]]:
    cur.execute(
        """
        SELECT mi.id, mi.canonical_key, mi.name, mi.item_kind,
               mi.is_food, mi.is_beverage, mi.protein_ranking_eligible
        FROM menu_items mi
        JOIN brands b ON b.id = mi.brand_id
        WHERE b.slug = %s
        """,
        (brand_slug,),
    )
    return [dict(row) for row in cur.fetchall()]


def load_aliases(cur, brand_slug: str) -> dict[str, int]:
    """Alias text -> menu item, dropping any alias that names two items.

    `menu_item_aliases` is unique on (brand, alias, item), not on (brand,
    alias) — so one alias text may legitimately exist against two different
    items. Building a plain dict would silently keep whichever row came back
    last, and an arbitrary winner is the failure this whole module is built
    to avoid. An ambiguous alias resolves to nothing instead.
    """
    cur.execute(
        """
        SELECT a.normalized_alias, a.menu_item_id
        FROM menu_item_aliases a
        JOIN brands b ON b.id = a.brand_id
        WHERE b.slug = %s
        """,
        (brand_slug,),
    )
    claims: dict[str, set[int]] = {}
    for row in cur.fetchall():
        claims.setdefault(row["normalized_alias"], set()).add(row["menu_item_id"])
    return {
        alias: next(iter(ids)) for alias, ids in claims.items() if len(ids) == 1
    }


def verify_links(
    links: Sequence[Link], menu_items: Sequence[dict[str, Any]], brand_slug: str
) -> tuple[list[Link], Report]:
    """Split links into those safe to write and a report of the rest.

    The checks run against the *stored* item — its kind, whether it is a
    drink — and the *published* numbers, because that pairing is what a bad
    link looks like: correct nutrition attached to the wrong product.

    ## Why fan-out only warns here

    `check_nutrition_fanout` rejects items sharing a `(protein, calories)`
    pair, because sixteen McDonald's items sharing one tuple meant one USDA
    lookup had been sprayed across everything it half-matched. That failure
    cannot happen to this source: identity comes from the chain's own item
    id, not from a name match, so two facts sharing a tuple are two products
    that genuinely have the same rounded numbers — and McDonald's rounds
    calories to ten and protein to the gram, which makes collisions ordinary
    rather than suspicious.

    Blocking on it would mean the verification layer rejecting correct data
    from the authoritative source, which is how a verification layer gets
    switched off. So it is recorded as a warning, and the check that carries
    the same meaning for this source — two facts sharing a chain item id —
    is enforced instead.
    """
    by_id = {item["id"]: item for item in menu_items}
    report = Report()
    rows: list[dict[str, Any]] = []

    for link in links:
        item = by_id[link.menu_item_id]
        rows.append(
            {
                "name": item["name"],
                "item_kind": item["item_kind"],
                "is_beverage": item["is_beverage"],
                "protein_ranking_eligible": item["protein_ranking_eligible"],
                "calories": link.fact.calories,
                "protein_g": link.fact.protein_g,
                # A label that gives a real serving weight is per serving by
                # construction, so the per-100 g heuristic has nothing to
                # guess at. Without this, a light menu (Taco Bell, December
                # 2026: few items over 700 kcal) was refused wholesale as
                # "per 100 g". A fact with no weight, or exactly 100 g, is
                # still judged — a source can say per serving and be wrong.
                "serving_basis": (
                    PER_SERVING if _has_serving_weight(link.fact) else None
                ),
            }
        )

    per_row = [verification.check_nutrition_row(row) for row in rows]
    for row_report in per_row:
        report.extend(row_report)

    for finding in verification.check_nutrition_fanout(rows).findings:
        report.add("nutrition_fanout", verification.WARN, finding.subject, finding.detail)

    # Two facts on one chain item id is this source's version of fan-out, and
    # unlike a shared tuple it can only be a fetch bug.
    seen_ids: dict[str, str] = {}
    duplicate_ids: set[str] = set()
    for link in links:
        item_id = link.fact.chain_item_id
        if not item_id:
            continue
        if item_id in seen_ids:
            duplicate_ids.add(item_id)
            report.add(
                "nutrition_duplicate_chain_id", verification.ERROR, item_id,
                f"item id {item_id} fetched for both {seen_ids[item_id]!r} and "
                f"{link.fact.item_name!r}",
            )
        seen_ids[item_id] = link.fact.item_name

    # Per-100 g, over the values we are about to write. If this fires the
    # source is being read on the wrong basis and none of it should land.
    basis = verification.check_nutrition_basis(rows, brand_slug)
    report.extend(basis)
    if basis.errors:
        return [], report

    rejected = {
        finding.subject for row_report in per_row for finding in row_report.errors
    }

    safe: list[Link] = []
    for link, row in zip(links, rows):
        if link.fact.basis != PER_SERVING:
            report.add(
                "nutrition_not_per_serving",
                verification.ERROR,
                link.fact.item_name,
                f"basis is {link.fact.basis}, refusing to write it against a "
                "per-item price",
            )
            continue
        if row["name"] in rejected:
            continue
        if link.fact.chain_item_id in duplicate_ids:
            continue
        safe.append(link)
    return safe, report


def _has_serving_weight(fact: NutritionFact) -> bool:
    weight = fact.serving_size_g
    return (
        fact.basis == PER_SERVING
        and weight is not None
        and weight > 0
        and abs(weight - 100) > 0.5
    )


_UPSERT_SQL = """
INSERT INTO menu_item_nutrition (
    menu_item_id, nutrition_source_name, nutrition_source_url,
    serving_basis, serving_size_g, calories, protein_g, carbs_g, fat_g,
    nutrition_confidence, raw_payload, last_verified_at
)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW())
ON CONFLICT (menu_item_id) DO UPDATE
    SET nutrition_source_name = EXCLUDED.nutrition_source_name,
        nutrition_source_url = EXCLUDED.nutrition_source_url,
        serving_basis = EXCLUDED.serving_basis,
        serving_size_g = EXCLUDED.serving_size_g,
        calories = EXCLUDED.calories,
        protein_g = EXCLUDED.protein_g,
        carbs_g = EXCLUDED.carbs_g,
        fat_g = EXCLUDED.fat_g,
        nutrition_confidence = EXCLUDED.nutrition_confidence,
        raw_payload = EXCLUDED.raw_payload,
        last_verified_at = NOW(),
        updated_at = NOW()
"""


# Rows this brand still holds on the old basis after the chain's own figures
# have landed. Left alone they are worse than they were before: a brand that
# is uniformly per-100 g trips `check_nutrition_basis`, but a brand that is
# mostly per-serving does not — the wrong rows would hide behind the right
# ones, and a Big Mac at 580 kcal next to a Sausage Burrito at 277 looks
# entirely plausible.
#
# So they lose their numbers. The item stays, the claim about it goes, and
# it comes back when someone extends the source or adds an alias.
_QUARANTINE_STALE_SQL = """
UPDATE menu_item_nutrition n
   SET calories = NULL, protein_g = NULL, carbs_g = NULL, fat_g = NULL,
       serving_basis = 'unknown', updated_at = NOW()
  FROM menu_items mi, brands b
 WHERE n.menu_item_id = mi.id
   AND mi.brand_id = b.id
   AND b.slug = %s
   AND n.nutrition_confidence <> 'confirmed'
   AND n.serving_basis = 'per_100g'
   AND (n.calories IS NOT NULL OR n.protein_g IS NOT NULL)
"""


def count_stale_per_100g(cur, brand_slug: str) -> int:
    cur.execute(
        """
        SELECT count(*) AS n
        FROM menu_item_nutrition n
        JOIN menu_items mi ON mi.id = n.menu_item_id
        JOIN brands b ON b.id = mi.brand_id
        WHERE b.slug = %s
          AND n.nutrition_confidence <> 'confirmed'
          AND n.serving_basis = 'per_100g'
          AND (n.calories IS NOT NULL OR n.protein_g IS NOT NULL)
        """,
        (brand_slug,),
    )
    return cur.fetchone()["n"]


def write_links(
    cur, links: Sequence[Link], source_name: str, confidence: str = CONFIRMED
) -> int:
    for link in links:
        fact: NutritionFact = link.fact
        cur.execute(
            _UPSERT_SQL,
            (
                link.menu_item_id,
                source_name,
                fact.source_url or None,
                PER_SERVING,
                fact.serving_size_g,
                fact.calories,
                fact.protein_g,
                fact.carbs_g,
                fact.fat_g,
                confidence,
                psycopg2.extras.Json(
                    {
                        "basis": fact.basis,
                        "chain_item_id": fact.chain_item_id,
                        "published_name": fact.item_name,
                        "linked_by": link.method,
                    }
                ),
            ),
        )
    return len(links)


def apply_facts(
    *,
    brand_slug: str,
    source_name: str,
    facts: Sequence[NutritionFact],
    apply: bool = False,
    conn=None,
    confidence: str = CONFIRMED,
) -> WriteReport:
    """Link, verify and (optionally) write one chain's published nutrition.

    `confidence` is written to every row this call writes — CONFIRMED for a
    chain's own disclosure, ESTIMATED for a source that isn't (see
    `base.py`). Defaults to CONFIRMED so every existing caller is unchanged.
    """
    report = WriteReport(brand_slug=brand_slug, fetched=len(facts))
    owned = conn is None
    conn = conn or connect()
    try:
        with conn.cursor() as cur:
            menu_items = load_brand_menu(cur, brand_slug)
            if not menu_items:
                raise RuntimeError(f"no menu items stored for brand {brand_slug!r}")
            aliases = load_aliases(cur, brand_slug)

        linked = link_facts(
            facts, menu_items, brand_slug=brand_slug, aliases=aliases
        )
        report.link_result = linked
        report.linked = len(linked.links)
        report.unlinked = len(linked.unlinked)

        safe, findings = verify_links(linked.links, menu_items, brand_slug)
        report.findings = findings
        report.rejected = len(linked.links) - len(safe)

        if apply:
            with conn.cursor() as cur:
                report.written = write_links(cur, safe, source_name, confidence)
                cur.execute(_QUARANTINE_STALE_SQL, (brand_slug,))
                report.stale_per_100g = cur.rowcount
            conn.commit()
        else:
            report.written = 0
            with conn.cursor() as cur:
                # Counted before the write, so it over-reports by however many
                # of these rows the write is about to replace outright.
                report.stale_per_100g = count_stale_per_100g(cur, brand_slug)
        return report
    finally:
        if owned:
            conn.close()
