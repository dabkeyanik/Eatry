"""
conftest.py — shared pytest fixtures

Strategy:
- Patch db.init_pool / db.close_pool so startup/shutdown don't touch a real DB
- Provide `client` (unauthenticated) and `authed_client` (auth bypassed) fixtures
- Individual tests mock db.get_connection or api.query_deals as needed
"""

import pytest
from unittest import mock
from fastapi.testclient import TestClient

import auth
from api import app

# A fake decoded JWT payload — same shape Supabase returns
FAKE_USER = {"sub": "test-user-id", "email": "test@example.com", "role": "authenticated"}

# A realistic deal row as returned by query_deals()
FAKE_ROW = {
    "item": "Grilled Chicken Sandwich",
    "restaurant": "Wendy's",
    "app": "DoorDash",
    "price": 6.49,
    "calories": 380.0,
    "protein_g": 34.0,
    "carbs_g": 37.0,
    "fat_g": 8.0,
    "value_score": 5.24,
    "cost_per_protein_g": 0.191,
}


@pytest.fixture(scope="session")
def client():
    """TestClient with pool init/shutdown mocked out — no real DB needed."""
    with mock.patch("db.init_pool"), mock.patch("db.close_pool"):
        with TestClient(app) as c:
            yield c


@pytest.fixture
def authed_client(client):
    """Same client, but auth.get_current_user is overridden to skip JWT validation."""
    app.dependency_overrides[auth.get_current_user] = lambda: FAKE_USER
    yield client
    app.dependency_overrides.clear()
