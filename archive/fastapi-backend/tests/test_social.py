from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

import social


class FakeCursor:
    def __init__(self, handler):
        self._handler = handler
        self._fetchone = None
        self._fetchall = []

    def execute(self, query, params=None):
        result = self._handler(query, params)
        self._fetchone = result.get("fetchone")
        self._fetchall = result.get("fetchall", [])

    def fetchone(self):
        return self._fetchone

    def fetchall(self):
        return self._fetchall

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class FakeConnection:
    def __init__(self, handler):
        self._cursor = FakeCursor(handler)
        self.commits = 0
        self.rollbacks = 0

    def cursor(self):
        return self._cursor

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1


def _fake_db(handler):
    con = FakeConnection(handler)

    @contextmanager
    def _manager():
        yield con

    return _manager, con


def test_claim_deal_archives_one_time_offer_and_uses_profile_privacy(authed_client):
    now = datetime.now(timezone.utc)

    def handler(query, params):
        if "SELECT d.id, d.title, d.one_time_use" in query:
            return {
                "fetchone": {
                    "id": 5,
                    "title": "Free Any Size Fry",
                    "one_time_use": True,
                    "brand_name": "Wendy's",
                    "brand_slug": "wendys",
                }
            }
        if "INSERT INTO claimed_deals" in query:
            return {
                "fetchone": {
                    "id": "claim-1",
                    "claimed_at": now,
                    "archived_at": now,
                    "rating": 4,
                    "shared_with_friends": False,
                }
            }
        return {}

    fake_db, con = _fake_db(handler)
    with mock.patch.object(social, "_db", fake_db), mock.patch.object(
        social,
        "_require_profile",
        return_value={"share_claimed_meals": False},
    ):
        resp = authed_client.post(
            "/v2/social/me/claimed-deals/5",
            json={"rating": 4},
        )

    assert resp.status_code == 201
    body = resp.json()
    assert body["deal_id"] == 5
    assert body["brand_slug"] == "wendys"
    assert body["rating"] == 4
    assert body["shared_with_friends"] is False
    assert body["archived_at"] is not None
    assert con.commits == 1


def test_archive_deal_returns_archived_record(authed_client):
    now = datetime.now(timezone.utc)

    def handler(query, params):
        if "SELECT d.title AS deal_title" in query:
            return {
                "fetchone": {
                    "deal_title": "Meal Deal",
                    "brand_name": "McDonald's",
                    "brand_slug": "mcdonalds",
                }
            }
        if "INSERT INTO archived_deals" in query:
            return {
                "fetchone": {
                    "id": "archive-1",
                    "created_at": now,
                    "reason": "manual",
                }
            }
        return {}

    fake_db, con = _fake_db(handler)
    with mock.patch.object(social, "_db", fake_db):
        resp = authed_client.post("/v2/social/me/archived-deals/9")

    assert resp.status_code == 201
    body = resp.json()
    assert body["deal_id"] == 9
    assert body["reason"] == "manual"
    assert body["brand_slug"] == "mcdonalds"
    assert con.commits == 1


def test_feed_includes_claim_rating(authed_client):
    now = datetime.now(timezone.utc)

    def handler(query, params):
        if "set_config('request.jwt.claims'" in query:
            return {}
        if "SELECT * FROM v_friends_feed" in query:
            return {
                "fetchall": [
                    {
                        "event_id": "event-1",
                        "actor_id": "friend-1",
                        "actor_username": "dave",
                        "actor_display_name": "Dave",
                        "actor_avatar_url": None,
                        "event_type": "claimed_deal",
                        "deal_id": 11,
                        "deal_title": "Free Fry",
                        "brand_name": "Wendy's",
                        "brand_slug": "wendys",
                        "deal_price": 1.0,
                        "protein_per_dollar": 12.5,
                        "deal_rating": 5,
                        "target_username": None,
                        "target_display_name": None,
                        "created_at": now,
                    }
                ]
            }
        return {}

    fake_db, _ = _fake_db(handler)
    with mock.patch.object(social, "_db", fake_db):
        resp = authed_client.get("/v2/social/feed")

    assert resp.status_code == 200
    body = resp.json()
    assert len(body) == 1
    assert body[0]["event_type"] == "claimed_deal"
    assert body[0]["deal_rating"] == 5


def test_schema_repairs_and_allows_legacy_claim_feed_event_types():
    schema = Path(social.__file__).with_name("schema.sql").read_text(
        encoding="utf-8",
    )

    assert "DROP CONSTRAINT IF EXISTS %I" in schema
    assert "'claimed_deal'" in schema
    assert "'ate_deal'" in schema
    assert "feed_events_event_type_check" in schema
