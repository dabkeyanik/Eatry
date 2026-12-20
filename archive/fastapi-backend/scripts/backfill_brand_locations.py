#!/usr/bin/env python3
"""Backfill `brand_locations` from Postpass/OpenStreetMap.

Examples:
  venv/bin/python scripts/backfill_brand_locations.py \
    --preset sf-bay \
    --brand "McDonald's" \
    --brand "Burger King"

  venv/bin/python scripts/backfill_brand_locations.py \
    --latitude 40.741 \
    --longitude -73.989 \
    --radius-m 20000
"""

from __future__ import annotations

import argparse
import math
import re
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import httpx
import psycopg2
import psycopg2.extras

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import config


@dataclass(frozen=True)
class TargetArea:
    name: str
    latitude: float
    longitude: float
    radius_m: int


PRESETS = {
    "sf-bay": TargetArea("sf-bay", 37.7749, -122.4194, 25000),
    "nyc": TargetArea("nyc", 40.7410, -73.9890, 22000),
    "indianapolis": TargetArea("indianapolis", 39.7684, -86.1581, 22000),
    "west-lafayette": TargetArea("west-lafayette", 40.4259, -86.9081, 18000),
}


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--preset",
        action="append",
        choices=sorted(PRESETS),
        help="Named metro/area to seed. Can be passed multiple times.",
    )
    parser.add_argument("--latitude", type=float)
    parser.add_argument("--longitude", type=float)
    parser.add_argument(
        "--radius-m",
        type=int,
        help="Radius for the search area. Overrides preset defaults when provided.",
    )
    parser.add_argument(
        "--brand",
        action="append",
        dest="brands",
        help="Optional brand name or slug filter. Can be passed multiple times.",
    )
    parser.add_argument(
        "--include-no-deal-brands",
        action="store_true",
        help="Include tracked brands even if they currently have no active deals.",
    )
    return parser.parse_args()


def _normalize_name(value: str) -> str:
    return re.sub(r"[^a-z0-9\s]", "", value.lower()).strip()


def _bbox_from_radius(
    latitude: float,
    longitude: float,
    radius_m: int,
) -> tuple[float, float, float, float]:
    lat_delta = radius_m / 111320.0
    lon_divisor = max(111320.0 * math.cos(math.radians(latitude)), 1e-6)
    lon_delta = radius_m / lon_divisor
    return (
        longitude - lon_delta,
        latitude - lat_delta,
        longitude + lon_delta,
        latitude + lat_delta,
    )


def _postpass_query(
    min_lon: float,
    min_lat: float,
    max_lon: float,
    max_lat: float,
) -> str:
    return f"""
SELECT osm_id, osm_type, tags, st_centroid(geom)
FROM postpass_pointpolygon
WHERE tags->>'amenity' IN ('restaurant', 'fast_food')
  AND geom && st_makeenvelope({min_lon}, {min_lat}, {max_lon}, {max_lat}, 4326)
""".strip()


def _post_postpass(sql: str) -> dict:
    response = httpx.get(
        config.POSTPASS_API_URL,
        params={"data": sql, "options[pretty]": "false"},
        timeout=30.0,
    )
    response.raise_for_status()
    return response.json()


def _parse_osm_bool(value: object) -> bool | None:
    if value is None:
        return None
    normalized = str(value).strip().lower()
    if normalized in {"yes", "true", "1", "only"}:
        return True
    if normalized in {"no", "false", "0"}:
        return False
    return None


def _first_nonempty(*values: object) -> str:
    for value in values:
        text = str(value or "").strip()
        if text:
            return text
    return ""


def _load_brand_rows(
    selected_brands: list[str],
    include_no_deal_brands: bool,
) -> list[dict]:
    normalized_selected = {
        _normalize_name(value)
        for value in selected_brands
        if str(value).strip()
    }

    with psycopg2.connect(
        config.DATABASE_URL,
        cursor_factory=psycopg2.extras.RealDictCursor,
    ) as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT
                    b.id,
                    b.slug,
                    b.name,
                    COUNT(*) FILTER (
                        WHERE d.status = 'active'
                          AND (d.end_at IS NULL OR d.end_at > NOW())
                    ) AS active_deals
                FROM brands b
                LEFT JOIN deals d ON d.brand_id = b.id
                GROUP BY b.id, b.slug, b.name
                ORDER BY LENGTH(b.name) DESC, b.slug
                """
            )
            rows = cursor.fetchall()

    brands = []
    for row in rows:
        if not include_no_deal_brands and not row["active_deals"]:
            continue
        normalized_name = _normalize_name(row["name"])
        normalized_slug = _normalize_name(row["slug"])
        if normalized_selected and (
            normalized_name not in normalized_selected
            and normalized_slug not in normalized_selected
        ):
            continue
        brands.append(
            {
                "id": row["id"],
                "slug": row["slug"],
                "name": row["name"],
                "active_deals": int(row["active_deals"] or 0),
            }
        )
    return brands


def _match_brand(tags: dict, brands: list[dict]) -> dict | None:
    candidates = [
        _first_nonempty(tags.get("name")),
        _first_nonempty(tags.get("brand")),
        _first_nonempty(tags.get("operator")),
        " ".join(
            part
            for part in [
                _first_nonempty(tags.get("name")),
                _first_nonempty(tags.get("brand")),
                _first_nonempty(tags.get("operator")),
            ]
            if part
        ),
    ]

    normalized_candidates = {
        _normalize_name(candidate)
        for candidate in candidates
        if candidate.strip()
    }

    for brand in brands:
        normalized_brand = _normalize_name(brand["name"])
        if not normalized_brand:
            continue
        for candidate in normalized_candidates:
            if not candidate:
                continue
            if normalized_brand in candidate:
                return brand
            if len(candidate) >= 5 and candidate in normalized_brand:
                return brand
    return None


def _feature_to_location_row(feature: dict, brands: list[dict]) -> dict | None:
    properties = feature.get("properties") or {}
    tags = properties.get("tags") or {}
    geometry = feature.get("geometry") or {}
    coordinates = geometry.get("coordinates") or []
    if len(coordinates) < 2:
        return None

    brand = _match_brand(tags, brands)
    if brand is None:
        return None

    latitude = float(coordinates[1])
    longitude = float(coordinates[0])
    osm_id = properties.get("osm_id")
    osm_type = properties.get("osm_type")
    if osm_id is None or osm_type is None:
        return None

    store_name = _first_nonempty(tags.get("name"), tags.get("brand"), brand["name"])
    line1 = _first_nonempty(
        " ".join(
            part
            for part in [
                _first_nonempty(tags.get("addr:housenumber")),
                _first_nonempty(tags.get("addr:street")),
            ]
            if part
        ),
        tags.get("addr:full"),
        store_name,
        brand["name"],
    )
    city = _first_nonempty(
        tags.get("addr:city"),
        tags.get("addr:town"),
        tags.get("addr:village"),
        tags.get("addr:hamlet"),
        tags.get("is_in:city"),
    )
    state_code = _first_nonempty(tags.get("addr:state")).upper() or None
    postal_code = _first_nonempty(tags.get("addr:postcode")) or None
    country_code = (
        _first_nonempty(tags.get("addr:country")).upper() or "US"
    )[:2]

    takeaway = _parse_osm_bool(tags.get("takeaway"))
    delivery = _parse_osm_bool(tags.get("delivery"))
    drive_through = _parse_osm_bool(tags.get("drive_through"))
    indoor_seating = _parse_osm_bool(tags.get("indoor_seating"))
    dine_in = indoor_seating
    if dine_in is None and takeaway is True and str(tags.get("takeaway")).strip().lower() == "only":
        dine_in = False

    return {
        "brand_id": brand["id"],
        "brand_name": brand["name"],
        "brand_slug": brand["slug"],
        "external_location_id": f"{osm_type}:{osm_id}",
        "store_name": store_name,
        "address_line_1": line1,
        "address_line_2": None,
        "city": city,
        "state_code": state_code,
        "postal_code": postal_code,
        "country_code": country_code,
        "phone": _first_nonempty(tags.get("phone"), tags.get("contact:phone")) or None,
        "timezone_name": None,
        "latitude": latitude,
        "longitude": longitude,
        "supports_drive_thru": drive_through,
        "supports_pickup": takeaway,
        "supports_delivery": delivery,
        "supports_dine_in": dine_in,
        "location_status": "active",
    }


def _resolve_target_areas(args: argparse.Namespace) -> list[TargetArea]:
    areas: list[TargetArea] = []
    for preset_name in args.preset or []:
        preset = PRESETS[preset_name]
        areas.append(
            TargetArea(
                name=preset.name,
                latitude=preset.latitude,
                longitude=preset.longitude,
                radius_m=args.radius_m if args.radius_m is not None else preset.radius_m,
            )
        )

    if args.latitude is not None or args.longitude is not None:
        if args.latitude is None or args.longitude is None:
            raise SystemExit("Both --latitude and --longitude are required together.")
        areas.append(
            TargetArea(
                name="custom",
                latitude=args.latitude,
                longitude=args.longitude,
                radius_m=args.radius_m if args.radius_m is not None else 20000,
            )
        )

    if not areas:
        raise SystemExit("Provide either --preset or --latitude/--longitude.")

    return areas


def _upsert_locations(rows: list[dict]) -> tuple[int, int]:
    inserted = 0
    updated = 0

    sql = """
        INSERT INTO brand_locations (
            brand_id,
            external_location_id,
            store_name,
            address_line_1,
            address_line_2,
            city,
            state_code,
            postal_code,
            country_code,
            phone,
            timezone_name,
            latitude,
            longitude,
            supports_drive_thru,
            supports_pickup,
            supports_delivery,
            supports_dine_in,
            location_status,
            last_verified_at
        ) VALUES (
            %(brand_id)s,
            %(external_location_id)s,
            %(store_name)s,
            %(address_line_1)s,
            %(address_line_2)s,
            %(city)s,
            %(state_code)s,
            %(postal_code)s,
            %(country_code)s,
            %(phone)s,
            %(timezone_name)s,
            %(latitude)s,
            %(longitude)s,
            %(supports_drive_thru)s,
            %(supports_pickup)s,
            %(supports_delivery)s,
            %(supports_dine_in)s,
            %(location_status)s,
            NOW()
        )
        ON CONFLICT (brand_id, external_location_id) DO UPDATE SET
            store_name = EXCLUDED.store_name,
            address_line_1 = EXCLUDED.address_line_1,
            address_line_2 = EXCLUDED.address_line_2,
            city = EXCLUDED.city,
            state_code = EXCLUDED.state_code,
            postal_code = EXCLUDED.postal_code,
            country_code = EXCLUDED.country_code,
            phone = EXCLUDED.phone,
            timezone_name = EXCLUDED.timezone_name,
            latitude = EXCLUDED.latitude,
            longitude = EXCLUDED.longitude,
            supports_drive_thru = EXCLUDED.supports_drive_thru,
            supports_pickup = EXCLUDED.supports_pickup,
            supports_delivery = EXCLUDED.supports_delivery,
            supports_dine_in = EXCLUDED.supports_dine_in,
            location_status = EXCLUDED.location_status,
            last_verified_at = NOW()
        RETURNING (xmax = 0) AS inserted
    """

    with psycopg2.connect(config.DATABASE_URL) as connection:
        with connection.cursor() as cursor:
            for row in rows:
                cursor.execute(sql, row)
                was_inserted = bool(cursor.fetchone()[0])
                if was_inserted:
                    inserted += 1
                else:
                    updated += 1
        connection.commit()

    return inserted, updated


def main() -> int:
    args = _parse_args()
    areas = _resolve_target_areas(args)
    brands = _load_brand_rows(
        selected_brands=args.brands or [],
        include_no_deal_brands=args.include_no_deal_brands,
    )
    if not brands:
        print("No brands matched the requested filters.", file=sys.stderr)
        return 1

    print(
        f"Loaded {len(brands)} tracked brands"
        f" ({'including' if args.include_no_deal_brands else 'only'} active-deal brands)."
    )

    deduped: dict[tuple[int, str], dict] = {}
    counts_by_brand: Counter[str] = Counter()

    for area in areas:
        min_lon, min_lat, max_lon, max_lat = _bbox_from_radius(
            area.latitude,
            area.longitude,
            area.radius_m,
        )
        payload = _post_postpass(_postpass_query(min_lon, min_lat, max_lon, max_lat))
        features = payload.get("features", [])
        matched_in_area = 0

        for feature in features:
            row = _feature_to_location_row(feature, brands)
            if row is None:
                continue
            dedupe_key = (row["brand_id"], row["external_location_id"])
            if dedupe_key in deduped:
                continue
            deduped[dedupe_key] = row
            counts_by_brand[row["brand_name"]] += 1
            matched_in_area += 1

        print(
            f"[{area.name}] features={len(features)} matched_tracked_locations={matched_in_area}"
        )

    if not deduped:
        print("No tracked franchise locations were matched from Postpass.", file=sys.stderr)
        return 1

    rows = list(deduped.values())
    inserted, updated = _upsert_locations(rows)
    print(
        f"Upserted {len(rows)} locations into brand_locations "
        f"(inserted={inserted}, updated={updated})."
    )
    for brand_name, count in sorted(counts_by_brand.items()):
        print(f"  {brand_name}: {count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
