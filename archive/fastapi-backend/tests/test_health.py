"""
test_health.py — tests for GET /health

No auth or DB required — this endpoint is intentionally public and simple.
"""


def test_health_returns_200(client):
    resp = client.get("/health")
    assert resp.status_code == 200


def test_health_returns_ok(client):
    resp = client.get("/health")
    assert resp.json() == {"status": "ok"}
