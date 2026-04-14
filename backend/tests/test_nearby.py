"""
test_nearby.py — tests for GET /nearby-restaurants
"""

from unittest import mock


def test_nearby_requires_auth(client):
    resp = client.get(
        "/nearby-restaurants",
        params={"latitude": 40.74, "longitude": -73.98},
    )
    assert resp.status_code == 401


def test_nearby_returns_restaurants(authed_client):
    sample = [
        {
            "name": "McDonald's",
            "brand": "McDonald's",
            "has_deals": True,
            "latitude": 40.741,
            "longitude": -73.989,
        },
        {
            "name": "Burger King",
            "brand": "Burger King",
            "has_deals": False,
            "latitude": 40.739,
            "longitude": -73.992,
        },
    ]

    with mock.patch("api._fetch_nearby_restaurants_from_overpass", return_value=sample):
        resp = authed_client.get(
            "/nearby-restaurants",
            params={"latitude": 40.74, "longitude": -73.98, "radius_m": 3000, "limit": 10},
        )

    assert resp.status_code == 200
    body = resp.json()
    assert body["radius_m"] == 3000
    assert body["count"] == 2
    assert body["restaurants"][0]["brand"] == "McDonald's"
    assert body["restaurants"][0]["has_deals"] is True


def test_nearby_rejects_invalid_lat_lng(authed_client):
    resp = authed_client.get(
        "/nearby-restaurants",
        params={"latitude": 140.0, "longitude": -73.98},
    )
    assert resp.status_code == 422
