#!/usr/bin/env python3
"""Probe nearby restaurants and matching deals for a coordinate pair.

Example:
  venv/bin/python scripts/probe_nearby_deals.py \
    --latitude 40.41690650629929 \
    --longitude -86.89215061026259 \
    --radius-m 16093 \
    --keyword burger
"""

from __future__ import annotations

import argparse
import sys
from math import atan2, cos, radians, sin, sqrt
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import auth
from api import app


FAKE_USER = {"sub": "probe-user", "email": "probe@example.com", "role": "authenticated"}
DEFAULT_FOOD_PROBES = ["burger", "chicken", "sandwich", "fries", "taco"]


def _distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    radius_m = 6371000.0
    phi1 = radians(lat1)
    phi2 = radians(lat2)
    dphi = radians(lat2 - lat1)
    dlambda = radians(lon2 - lon1)
    a = sin(dphi / 2) ** 2 + cos(phi1) * cos(phi2) * sin(dlambda / 2) ** 2
    return 2 * radius_m * atan2(sqrt(a), sqrt(1 - a))


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--latitude", type=float, required=True)
    parser.add_argument("--longitude", type=float, required=True)
    parser.add_argument("--radius-m", type=int, default=16093)
    parser.add_argument("--limit", type=int, default=25)
    parser.add_argument("--keyword", type=str, default="burger")
    parser.add_argument("--metric", type=str, default="protein")
    parser.add_argument("--top-n", type=int, default=3)
    parser.add_argument(
        "--food",
        action="append",
        dest="foods",
        help="Food term to try when fetching deals. Can be passed multiple times.",
    )
    return parser.parse_args()


def main() -> int:
    args = _parse_args()
    foods = args.foods or DEFAULT_FOOD_PROBES

    app.dependency_overrides[auth.get_current_user] = lambda: FAKE_USER
    try:
        with TestClient(app) as client:
            nearby = client.get(
                "/nearby-restaurants",
                params={
                    "latitude": args.latitude,
                    "longitude": args.longitude,
                    "radius_m": args.radius_m,
                    "limit": args.limit,
                    "keyword": args.keyword,
                },
            )
            nearby.raise_for_status()
            body = nearby.json()
            restaurants = body["restaurants"]

            for restaurant in restaurants:
                restaurant["distance_m"] = _distance_m(
                    args.latitude,
                    args.longitude,
                    restaurant["latitude"],
                    restaurant["longitude"],
                )
            restaurants.sort(key=lambda restaurant: restaurant["distance_m"])

            print(
                f"NEARBY count={body['count']} radius_m={body['radius_m']} keyword={args.keyword!r} center=({args.latitude},{args.longitude})"
            )
            for index, restaurant in enumerate(restaurants, start=1):
                address = restaurant.get("address") or "[no address]"
                distance_m = restaurant["distance_m"]
                print(
                    f"{index:02d}. {restaurant['brand']} | {restaurant['name']} | {distance_m / 1609.344:.2f} mi | {address} | has_deals={restaurant['has_deals']}"
                )

            print("\nDEALS")
            seen_brands: list[str] = []
            for restaurant in restaurants:
                brand = restaurant["brand"]
                if not restaurant["has_deals"] or brand in seen_brands:
                    continue
                seen_brands.append(brand)

                matched = None
                for food in foods:
                    response = client.get(
                        "/deals",
                        params={
                            "food": food,
                            "brand": brand,
                            "metric": args.metric,
                            "top_n": args.top_n,
                            "offset": 0,
                        },
                    )
                    if response.status_code == 200:
                        matched = (food, response.json().get("results", []))
                        break

                if matched is None:
                    print(f"- {brand}: no deal results for probes {foods}")
                    continue

                food, results = matched
                print(f"- {brand} (probe={food!r}): {len(results)} result(s)")
                for result in results:
                    print(
                        f"  • #{result['rank']} {result['item']} | {result.get('app')} | ${result['price']:.2f} | calories={result['calories']} | protein={result['protein_g']} | value={result['value_score']}"
                    )
    finally:
        app.dependency_overrides.clear()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())