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
            "address": "123 Main St, West Lafayette, IN 47906",
            "latitude": 40.741,
            "longitude": -73.989,
        },
        {
            "name": "Burger King",
            "brand": "Burger King",
            "has_deals": False,
            "address": "456 State St, West Lafayette, IN 47906",
            "latitude": 40.739,
            "longitude": -73.992,
        },
    ]

    with mock.patch("api._fetch_nearby_restaurants_from_postpass", return_value=sample):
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
    assert body["restaurants"][0]["address"] == "123 Main St, West Lafayette, IN 47906"


def test_nearby_rejects_invalid_lat_lng(authed_client):
    resp = authed_client.get(
        "/nearby-restaurants",
        params={"latitude": 140.0, "longitude": -73.98},
    )
    assert resp.status_code == 422


def test_nearby_forwards_brand_filter(authed_client):
    with mock.patch(
        "api._fetch_nearby_restaurants_from_postpass",
        return_value=[],
    ) as nearby_mock:
        resp = authed_client.get(
            "/nearby-restaurants",
            params={
                "latitude": 40.74,
                "longitude": -73.98,
                "brands_csv": "Wendy's,McDonald's",
            },
        )

    assert resp.status_code == 200
    assert nearby_mock.call_args.kwargs["target_brands"] == ["Wendy's", "McDonald's"]


def test_nearby_forwards_keyword_filter(authed_client):
    with mock.patch(
        "api._fetch_nearby_restaurants_from_postpass",
        return_value=[],
    ) as nearby_mock:
        resp = authed_client.get(
            "/nearby-restaurants",
            params={
                "latitude": 40.74,
                "longitude": -73.98,
                "keyword": "burger",
            },
        )

    assert resp.status_code == 200
    assert nearby_mock.call_args.kwargs["keyword"] == "burger"


def test_build_address_from_osm_tags():
    from api import _build_address

    assert _build_address({
        "addr:housenumber": "123",
        "addr:street": "Main St",
        "addr:city": "West Lafayette",
        "addr:state": "IN",
        "addr:postcode": "47906",
    }) == "123 Main St, West Lafayette, IN, 47906"
    assert _build_address({"addr:full": "1 Loop Rd, West Lafayette, IN 47906"}) == "1 Loop Rd, West Lafayette, IN 47906"


def test_keyword_score_prioritizes_brand_and_name_matches():
    from api import _keyword_score

    assert _keyword_score("wendys", "Wendy's", "Wendy's") >= _keyword_score("wendys", "Dave's Hot Chicken", "Dave's Hot Chicken")
    assert _keyword_score("burger", "Burger King", "Burger King") > _keyword_score("burger", "Wendy's", "Wendy's")


def test_match_brand_ignores_tiny_substring_false_positives():
    from api import _match_brand

    brands = [{"slug": "sonic_drive_in", "name": "Sonic Drive-In"}]

    assert _match_brand("on", brands) is None
    assert _match_brand("Sonic", brands) == brands[0]
