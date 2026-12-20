"""USDAClient stops calling a dead API instead of failing every item.

In 2026-12 USDA's search endpoint returned 400 for every request, including
its own DEMO_KEY. USDA numbers are only a fallback (nothing ranks on them),
so a menu run should log it once and carry on writing items and prices.
"""

from __future__ import annotations

from unittest.mock import patch

import requests

from foodeals.usda_client import USDAClient


def test_missing_key_is_a_warning_not_a_crash(monkeypatch) -> None:
    monkeypatch.delenv("USDA_API_KEY", raising=False)
    client = USDAClient()
    assert client.disabled
    assert client.get_nutrition("Big Mac", delay=0) is None


def test_stops_calling_after_repeated_failures(monkeypatch) -> None:
    monkeypatch.setenv("USDA_API_KEY", "test-key")
    client = USDAClient()
    with patch("requests.get", side_effect=requests.HTTPError("400 Bad Request")) as get:
        for _ in range(20):
            assert client.get_nutrition("Big Mac", delay=0) is None
    assert client.disabled
    assert get.call_count == 5  # one failing call per item until the breaker trips
