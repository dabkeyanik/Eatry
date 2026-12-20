"""
test_deals.py — tests for GET /deals

DB calls are mocked via api.query_deals so no real database is needed.
Auth is bypassed via the authed_client fixture.
"""

from unittest import mock
from .conftest import FAKE_ROW


# ── auth guard ────────────────────────────────────────────────────────────────

def test_deals_requires_auth(client):
    """Unauthenticated request must be rejected."""
    resp = client.get("/deals", params={"food": "chicken"})
    assert resp.status_code == 401


# ── input validation ──────────────────────────────────────────────────────────

def test_deals_no_food_param_returns_all(authed_client):
    """Omitting food should return deals across all items, not a 422."""
    with mock.patch("api.query_deals", return_value=[FAKE_ROW]) as mock_qd:
        resp = authed_client.get("/deals")
    assert resp.status_code == 200
    assert mock_qd.call_args[0][0] is None  # food passed as None


def test_deals_no_food_empty_food_query_in_response(authed_client):
    """food_query in response should be empty string when food is omitted."""
    with mock.patch("api.query_deals", return_value=[FAKE_ROW]):
        resp = authed_client.get("/deals")
    assert resp.json()["food_query"] == ""


def test_deals_no_food_404_when_no_results(authed_client):
    with mock.patch("api.query_deals", return_value=[]):
        resp = authed_client.get("/deals")
    assert resp.status_code == 404
    assert resp.json()["detail"] == "No deals found"


def test_deals_invalid_metric(authed_client):
    resp = authed_client.get("/deals", params={"food": "chicken", "metric": "nonsense"})
    assert resp.status_code == 400


def test_deals_top_n_too_low(authed_client):
    resp = authed_client.get("/deals", params={"food": "chicken", "top_n": 0})
    assert resp.status_code == 422


def test_deals_top_n_too_high(authed_client):
    resp = authed_client.get("/deals", params={"food": "chicken", "top_n": 21})
    assert resp.status_code == 422


def test_deals_negative_offset(authed_client):
    resp = authed_client.get("/deals", params={"food": "chicken", "offset": -1})
    assert resp.status_code == 422


# ── successful responses ──────────────────────────────────────────────────────

def test_deals_returns_200_with_results(authed_client):
    with mock.patch("api.query_deals", return_value=[FAKE_ROW]):
        resp = authed_client.get("/deals", params={"food": "chicken"})
    assert resp.status_code == 200


def test_deals_response_shape(authed_client):
    with mock.patch("api.query_deals", return_value=[FAKE_ROW]):
        resp = authed_client.get("/deals", params={"food": "chicken"})

    body = resp.json()
    assert body["food_query"] == "chicken"
    assert body["metric"] == "protein_per_dollar"
    assert body["offset"] == 0
    assert len(body["results"]) == 1

    deal = body["results"][0]
    assert deal["rank"] == 1
    assert deal["item"] == FAKE_ROW["item"]
    assert deal["brand"] == FAKE_ROW["brand"]
    assert deal["price"] == FAKE_ROW["price"]
    assert deal["metric"] == "protein_per_dollar"
    assert "cost_per_protein_g" in deal


def test_deals_rank_starts_at_offset_plus_one(authed_client):
    """With offset=5, the first result's rank should be 6."""
    with mock.patch("api.query_deals", return_value=[FAKE_ROW]):
        resp = authed_client.get("/deals", params={"food": "chicken", "offset": 5})
    assert resp.json()["results"][0]["rank"] == 6


def test_deals_metric_calories(authed_client):
    with mock.patch("api.query_deals", return_value=[FAKE_ROW]):
        resp = authed_client.get("/deals", params={"food": "chicken", "metric": "calories"})
    assert resp.json()["metric"] == "calories_per_dollar"


def test_deals_metric_lean_protein(authed_client):
    with mock.patch("api.query_deals", return_value=[FAKE_ROW]):
        resp = authed_client.get("/deals", params={"food": "chicken", "metric": "lean_protein"})
    assert resp.json()["metric"] == "lean_protein_score"


def test_deals_returns_404_when_no_results(authed_client):
    with mock.patch("api.query_deals", return_value=[]):
        resp = authed_client.get("/deals", params={"food": "xyzunknownfood"})
    assert resp.status_code == 404


def test_deals_sql_injection_is_sanitized(authed_client):
    """Injection payload must be stripped, not cause a 500."""
    with mock.patch("api.query_deals", return_value=[]) as mock_qd:
        resp = authed_client.get(
            "/deals",
            params={"food": "chicken'; DROP TABLE menu_items; --"},
        )
    # Should be 404 (sanitized query found nothing) not a 500
    assert resp.status_code in (404, 200)
    # The arg actually passed to query_deals must not contain SQL chars
    if mock_qd.called:
        called_food = mock_qd.call_args[0][0]
        assert "'" not in called_food
        assert ";" not in called_food


def test_deals_multiple_results_ranked_correctly(authed_client):
    rows = [
        {**FAKE_ROW, "item": "Item A", "value_score": 9.0},
        {**FAKE_ROW, "item": "Item B", "value_score": 7.0},
        {**FAKE_ROW, "item": "Item C", "value_score": 5.0},
    ]
    with mock.patch("api.query_deals", return_value=rows):
        resp = authed_client.get("/deals", params={"food": "chicken", "top_n": 3})

    results = resp.json()["results"]
    assert len(results) == 3
    assert results[0]["rank"] == 1
    assert results[1]["rank"] == 2
    assert results[2]["rank"] == 3


def test_deals_brand_filter_forwarded(authed_client):
    with mock.patch("api.query_deals", return_value=[FAKE_ROW]) as query_mock:
        resp = authed_client.get(
            "/deals",
            params={"food": "burger", "brand": "Wendy's"},
        )

    assert resp.status_code == 200
    assert query_mock.call_args.kwargs["brand"] == "Wendy's"


def test_deals_brand_filter_without_food(authed_client):
    """Brand filter should work even when food is omitted."""
    with mock.patch("api.query_deals", return_value=[FAKE_ROW]) as query_mock:
        resp = authed_client.get("/deals", params={"brand": "McDonald's"})

    assert resp.status_code == 200
    call_args = query_mock.call_args
    assert call_args[0][0] is None           # food is None
    assert call_args.kwargs["brand"] == "McDonald's"


def test_deals_brand_filter_narrows_results(authed_client):
    """Results should only contain items from the requested brand."""
    mcdonalds_row = {**FAKE_ROW, "brand": "McDonald's"}
    with mock.patch("api.query_deals", return_value=[mcdonalds_row]):
        resp = authed_client.get("/deals", params={"food": "burger", "brand": "McDonald's"})

    assert resp.status_code == 200
    for result in resp.json()["results"]:
        assert result["brand"] == "McDonald's"


def test_deals_brand_filter_no_match_returns_404(authed_client):
    """A brand that matches nothing should return 404, not an empty list."""
    with mock.patch("api.query_deals", return_value=[]):
        resp = authed_client.get("/deals", params={"food": "burger", "brand": "UnknownBrand"})

    assert resp.status_code == 404
