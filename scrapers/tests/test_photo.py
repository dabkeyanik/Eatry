"""website/photo.js (EatryPhoto), run under Node like test_here_basket.py.

The model's output is the input here: these tests pin what happens to a
menu or receipt once read — matching, the arithmetic check, what gets
ranked and what gets submitted.
"""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from foodeals.nutrition.linker import SUB_BRAND_TOKENS, token_set

ROOT = Path(__file__).resolve().parents[2]
PHOTO_JS = ROOT / "website" / "photo.js"
NOW_MS = 1797768000000  # 2026-12-20T12:00:00Z

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")

MENU = [
    {"item_id": "1", "title": "McChicken", "price": 3.29, "regular_price": 3.29,
     "protein_g": 14, "calories": 400, "price_observed_at": "2026-08-01T00:00:00Z"},
    {"item_id": "2", "title": "10 Piece Chicken McNuggets", "price": 5.49, "regular_price": 5.49,
     "protein_g": 23, "calories": 410, "price_observed_at": "2026-08-01T00:00:00Z"},
    {"item_id": "3", "title": "Quarter Pounder with Cheese", "price": 6.79, "regular_price": 6.79,
     "protein_g": 30, "calories": 520, "price_observed_at": "2026-08-01T00:00:00Z"},
    {"item_id": "4", "title": "Double Quarter Pounder with Cheese", "price": 8.49, "regular_price": 8.49,
     "protein_g": 48, "calories": 740, "price_observed_at": "2026-08-01T00:00:00Z"},
    {"item_id": "5", "title": "McCafé Latte", "price": 3.89, "regular_price": 3.89,
     "protein_g": 9, "calories": 190, "price_observed_at": "2026-08-01T00:00:00Z"},
]
EXPECTED = "(it) => it.regular_price"  # national, no local level


def run_js(expr: str):
    script = (
        f"require({json.dumps(str(PHOTO_JS))});"
        "const P = globalThis.EatryPhoto;"
        f"const menu = {json.dumps(MENU)};"
        f"process.stdout.write(JSON.stringify({expr}));"
    )
    out = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


def matches(lines, brand="mcdonald_s"):
    return run_js(
        f"P.matchLines({json.dumps(lines)}, menu, {json.dumps(brand)})"
        ".map(m => [m.line.name, m.item && m.item.title, m.method, m.price])"
    )


class TestTokenParity:
    """The JS matcher must cut names the way linker.token_set does."""

    NAMES = [
        "McChicken®",
        "Sausage, Egg & Cheese Bagel",
        "Sausage McMuffin with Egg",
        "Café Mocha (Large)",
        "Latte (Small)",
        "Chick-fil-A® Nuggets",
        "Jalapeño Popper Bites (Snack)",
        "The Big One  —  of the Day",
    ]

    @pytest.mark.parametrize("brand", ["", "mcdonald_s", "chick_fil_a"])
    def test_same_tokens_as_python(self, brand):
        sub = sorted(SUB_BRAND_TOKENS.get(brand, ()))
        js = run_js(f"{json.dumps(self.NAMES)}.map(n => P.tokenSet(n, {json.dumps(sub)}))")
        py = [sorted(token_set(n, sub_brand=sub)) for n in self.NAMES]
        assert js == py


class TestMatchLines:
    def test_model_menu_name_wins_when_it_is_ours(self):
        got = matches([{"name": "DBL QTR PDR CHS", "menu_name": "Double Quarter Pounder with Cheese", "price": 8.99}])
        assert got == [["DBL QTR PDR CHS", "Double Quarter Pounder with Cheese", "model", 8.99]]

    def test_model_menu_name_not_on_our_menu_is_ignored(self):
        got = matches([{"name": "Zzz", "menu_name": "Big Mac", "price": 6.0}])
        assert got[0][1] is None

    def test_exact_tokens_with_plural_and_piece_noise(self):
        got = matches([{"name": "Chicken McNugget 10 pc", "menu_name": None, "price": 5.99}])
        assert got[0][1:3] == ["10 Piece Chicken McNuggets", "exact"]

    def test_sub_brand_label_is_ignored(self):
        got = matches([{"name": "Latte", "menu_name": None, "price": 4.19}])
        assert got[0][1:3] == ["McCafé Latte", "exact"]

    def test_close_but_not_same_is_fuzzy(self):
        got = matches([{"name": "Quarter Pounder Cheese Deluxe", "menu_name": None, "price": 7.29}])
        assert got[0][1:3] == ["Quarter Pounder with Cheese", "fuzzy"]

    def test_no_clear_winner_is_unmatched(self):
        # 0.6 against the single, 0.5 against the double: too close to call.
        got = matches([{"name": "Quarter Pounder Cheese Bacon Deluxe", "menu_name": None, "price": 7.0}])
        assert got[0][1] is None

    def test_receipt_line_price_is_per_unit(self):
        got = matches([{"name": "McChicken", "menu_name": None, "qty": 2, "unit_price": None, "line_total": 7.58}])
        assert got[0][3] == 3.79


class TestReceiptCheck:
    def test_lines_that_add_up(self):
        r = run_js("P.receiptCheck({subtotal: 11.37, items: ["
                   "{name: 'A', qty: 2, unit_price: 3.79, line_total: 7.58},"
                   "{name: 'B', qty: 1, unit_price: 3.79, line_total: null}]})")
        assert r == {"ok": True, "sum": 11.37, "subtotal": 11.37, "diff": 0}

    def test_misread_price_breaks_the_sum(self):
        r = run_js("P.receiptCheck({subtotal: 11.37, items: ["
                   "{name: 'A', qty: 2, unit_price: 3.79, line_total: 7.58},"
                   "{name: 'B', qty: 1, unit_price: 8.79, line_total: 8.79}]})")
        assert r["ok"] is False and r["diff"] == 5.0

    def test_discount_lines_count(self):
        r = run_js("P.receiptCheck({subtotal: 6.58, items: ["
                   "{name: 'A', qty: 2, unit_price: 3.79, line_total: 7.58},"
                   "{name: 'APP DEAL', qty: 1, unit_price: null, line_total: -1.00}]})")
        assert r["ok"] is True

    def test_no_subtotal_no_check(self):
        assert run_js("P.receiptCheck({subtotal: null, items: [{name: 'A', line_total: 3}]})") is None


class TestPhotoItems:
    LINES = [
        {"name": "McChicken", "menu_name": None, "price": 3.79},
        {"name": "Latte", "menu_name": None, "price": 39.0},          # misread
        {"name": "Quarter Pounder Cheese Deluxe", "menu_name": None, "price": 7.29},  # fuzzy
        {"name": "McChicken", "menu_name": None, "price": 3.89},      # second size/dupe
        {"name": "Hot Fudge Sundae", "menu_name": None, "price": 3.0},
    ]

    def items(self, confirm=()):
        conf = "".join(f"ms[{i}].confirmed = true;" for i in confirm)
        return run_js(
            f"(() => {{ const ms = P.matchLines({json.dumps(self.LINES)}, menu, 'mcdonald_s'); {conf}"
            f" return P.photoItems(ms, {EXPECTED}, {NOW_MS}).map(i => [i.title, i.price, i.price_observed_at, i.from_photo]); }})()"
        )

    def test_believable_matched_prices_become_current_items(self):
        assert self.items() == [["McChicken", 3.79, "2026-12-20T12:00:00.000Z", True]]

    def test_fuzzy_needs_a_yes(self):
        assert [t for t, *_ in self.items(confirm=[2])] == ["McChicken", "Quarter Pounder with Cheese"]

    def test_submission_carries_only_good_lines(self):
        sub = run_js(
            f"(() => {{ const ms = P.matchLines({json.dumps(self.LINES)}, menu, 'mcdonald_s');"
            " return P.submission({kind: 'menu', brandSlug: 'mcdonald_s', matches: ms,"
            f" expected: {EXPECTED}, place: {{key: 'node:42', address: '1 Main St'}}, area: {{state: 'IN'}},"
            " clientId: 'abc'}); })()"
        )
        assert sub["place_key"] == "node:42" and sub["state_code"] == "IN" and sub["client_id"] == "abc"
        # The duplicate McChicken is sent too: the database keeps the newest.
        assert sub["lines"] == [
            {"menu_item_id": 1, "raw_name": "McChicken", "price": 3.79, "predicted_price": 3.29},
            {"menu_item_id": 1, "raw_name": "McChicken", "price": 3.89, "predicted_price": 3.29},
        ]

    def test_nothing_to_send_is_null(self):
        assert run_js("P.submission({kind: 'menu', brandSlug: 'x', matches: []})") is None


class TestStorePrices:
    def test_seen_prices_replace_ours_and_count_as_current(self):
        got = run_js(
            "P.applyStorePrices(menu, [{menu_item_id: '2', price: 6.19, observed_on: '2026-12-18', kind: 'receipt'}])"
            ".map(i => [i.title, i.price, i.price_observed_at, !!i.store_price])"
        )
        assert got[1] == ["10 Piece Chicken McNuggets", 6.19, "2026-12-18T12:00:00Z", True]
        assert got[0] == ["McChicken", 3.29, "2026-08-01T00:00:00Z", False]

    def test_rows_without_ids_change_nothing(self):
        got = run_js(
            "P.applyStorePrices([{title: 'X', price: 1}], [{menu_item_id: null, price: 9, observed_on: '2026-12-18'}])"
            ".map(i => i.price)"
        )
        assert got == [1]
