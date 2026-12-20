"""
test_sanitize.py — unit tests for the sanitize_food() helper

These are pure function tests: no HTTP client, no DB, no auth needed.
"""

import pytest
from fastapi import HTTPException

from api import sanitize_food


def test_normal_input_passes_through():
    assert sanitize_food("chicken") == "chicken"


def test_whitespace_is_stripped():
    assert sanitize_food("  burger  ") == "burger"


def test_mixed_case_preserved():
    assert sanitize_food("Grilled Chicken") == "Grilled Chicken"


def test_special_characters_are_removed():
    # SQL injection attempt — special chars should be stripped
    result = sanitize_food("chicken'; DROP TABLE menu_items; --")
    assert "'" not in result
    assert ";" not in result
    assert "-" not in result


def test_script_tag_stripped():
    result = sanitize_food("<script>alert(1)</script>")
    assert "<" not in result
    assert ">" not in result


def test_long_input_is_truncated():
    long_input = "a" * 200
    result = sanitize_food(long_input)
    assert len(result) == 100


def test_empty_string_raises_400():
    with pytest.raises(HTTPException) as exc_info:
        sanitize_food("")
    assert exc_info.value.status_code == 400


def test_only_special_chars_raises_400():
    # After stripping, nothing is left — should raise 400
    with pytest.raises(HTTPException) as exc_info:
        sanitize_food("!!!###$$$")
    assert exc_info.value.status_code == 400


def test_numbers_are_allowed():
    assert sanitize_food("burger 2") == "burger 2"


def test_unicode_letters_are_allowed():
    # \w matches unicode word chars — accented letters should survive
    result = sanitize_food("café")
    assert "caf" in result
