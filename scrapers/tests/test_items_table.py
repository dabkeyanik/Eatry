"""The items tables (website/generate.py): one table for all four metrics.

Each metric used to get its own full copy of the table, which made /items/
800 KB for 1,791 items. Now every row carries its rank under each metric
and deals.js re-sorts in place.
"""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("site_generate_items", ROOT / "website" / "generate.py")
gen = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gen)


def raw(item_id, title, calories, protein, price):
    return {
        "item_id": item_id, "title": title, "brand_slug": "wendy_s", "brand_name": "Wendy's",
        "ranks": {"overall": 0, "brand": 0}, "price": price, "regular_price": price,
        "price_is_deal": False, "price_observed_at": "2026-08-28T12:00:00+00:00",
        "metrics": {"protein_per_dollar": protein / price, "calories_per_dollar": calories / price,
                    "protein_per_calorie": protein / calories},
    }


def by_metric():
    items = [raw(1, "Nuggets", 410, 23, 5.49), raw(2, "Chili", 250, 17, 2.99), raw(3, "Fries", 400, 5, 2.49)]
    out = {}
    for key, field, desc in [("protein", "protein_per_dollar", True), ("calories", "calories_per_dollar", True),
                             ("lean", "protein_per_calorie", True)]:
        ordered = sorted(items, key=lambda i: i["metrics"][field], reverse=desc)
        rows = []
        for n, it in enumerate(ordered, 1):
            it = dict(it, ranks={"overall": n, "brand": n})
            rows.append(gen.format_item(it, key))
        out[key] = rows
    out["leanvalue"] = gen.rank_lean_value(out["protein"])
    return out


def test_one_table_carries_every_metrics_rank_and_value():
    html = gen.render_item_metric_panels(by_metric(), show_brand=True)
    assert html.count("<table") == 1 and "data-sortable" in html
    rows = re.findall(r"<tr ([^>]*)>(.*?)</tr>", html, re.S)
    assert [re.search(r'class="row-title">([^<]+)', body).group(1) for _, body in rows] == ["Chili", "Nuggets", "Fries"]
    chili_attrs, chili = rows[0]
    for key in ("protein", "calories", "lean", "leanvalue"):
        assert f"data-rank-{key}=" in chili_attrs
        assert f'class="mv" data-m="{key}"' in chili
    # Calories per dollar puts Fries first.
    fries_attrs = rows[2][0]
    assert 'data-rank-calories="1"' in fries_attrs
    # Rank cell shows the protein rank with JS off.
    assert '<td class="col-rank mono">1</td>' in rows[0][1]


def test_empty_lists_still_say_so():
    html = gen.render_item_metric_panels({k: [] for k in ("protein", "calories", "lean", "leanvalue")}, show_brand=True)
    assert "No rankable items" in html


def test_deals_js_resorts_sortable_panels():
    assert "function sortPanel" in gen.DEALS_JS
    assert "data-sortable" in gen.DEALS_JS
