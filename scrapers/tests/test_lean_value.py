"""The "Lean/$" ranking (website/generate.py): calories per gram of protein
times dollars per gram of protein, lower is better.

Numbers are Zaxby's as listed on 2026-12-23.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("site_generate", ROOT / "website" / "generate.py")
gen = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gen)


def item(title, calories, protein, price, brand="zaxby_s"):
    return {
        "item_id": title, "title": title, "brand_slug": brand, "brand_name": brand,
        "ranks": {"overall": 0, "brand": 0}, "price": price, "regular_price": price,
        "price_is_deal": False, "price_observed_at": None,
        "metrics": {
            "protein_per_dollar": protein / price,
            "calories_per_dollar": calories / price,
            "protein_per_calorie": protein / calories,
        },
    }


ITEMS = [
    item("Chocolate Chip Cookies", 160, 2, 1.31),
    item("5 Chicken Fingerz", 610, 46, 10.81),
    item("Basket of Texas Toast", 440, 10, 2.63),
    item("10 Chicken Fingerz", 1230, 92, 20.45),
]


def test_value_is_cal_per_gram_times_dollars_per_gram() -> None:
    formatted = gen.format_item(ITEMS[3], "protein")
    assert formatted["leanvalue"] == round((1230 / 92) * (20.45 / 92), 2)  # 2.97


def test_price_counts_against_an_item() -> None:
    """Equally lean, twice the price: the dearer one must not score better."""
    cheap = gen.lean_value(0.1, 4.0)   # 10 cal/g, $0.25/g
    dear = gen.lean_value(0.1, 2.0)    # 10 cal/g, $0.50/g
    assert cheap < dear


def test_ranking_order_and_ranks() -> None:
    rows = gen.rank_lean_value([gen.format_item(i, "protein") for i in ITEMS])
    assert [r["title"] for r in rows] == [
        "10 Chicken Fingerz", "5 Chicken Fingerz", "Basket of Texas Toast", "Chocolate Chip Cookies",
    ]
    assert [r["rank"] for r in rows] == [1, 2, 3, 4]
    assert [r["brand_rank"] for r in rows] == [1, 2, 3, 4]
    assert all(r["highlight_metric"] == "leanvalue" for r in rows)


def test_brand_ranks_count_within_each_brand() -> None:
    rows = gen.rank_lean_value([
        gen.format_item(item("A", 300, 30, 3.0, brand="x"), "protein"),
        gen.format_item(item("B", 300, 30, 4.0, brand="y"), "protein"),
        gen.format_item(item("C", 300, 30, 5.0, brand="x"), "protein"),
    ])
    assert [(r["title"], r["rank"], r["brand_rank"]) for r in rows] == [
        ("A", 1, 1), ("B", 2, 1), ("C", 3, 2),
    ]


def test_tab_and_panel_render() -> None:
    by_metric = {key: [gen.format_item(i, key) for i in ITEMS] for _, key, _, _ in gen.METRICS}
    by_metric["leanvalue"] = gen.rank_lean_value(by_metric["protein"])
    html = gen.render_item_metric_panels(by_metric, show_brand=False) + gen.render_toggle()
    assert 'data-metric="leanvalue"' in html
    assert ">Lean/$</button>" in html
    assert "2.97" in html
