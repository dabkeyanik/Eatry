"""The walk-in page's basket and place-detection rules (website/here.js).

Runs the page's own JavaScript under Node, so what's tested is what ships.
The fixture is McDonald's as get_top_items returned it on 2026-12-20, when
three breakfast sandwiches shared one "$2 Breakfast Sandwich" deal — the
case the old greedy builder got wrong (it priced all three at $2).
"""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
HERE_JS = ROOT / "website" / "here.js"
FIXTURE = Path(__file__).parent / "fixtures" / "here_mcdonalds_items.json"
NOW_MS = 1797768000000  # 2026-12-20T12:00:00Z

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")


def run_js(expr: str):
    script = (
        f"require({json.dumps(str(HERE_JS))});"
        f"const items = require({json.dumps(str(FIXTURE))});"
        "const B = globalThis.EatryBasket;"
        f"process.stdout.write(JSON.stringify({expr}));"
    )
    out = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


def basket(**opts):
    opts = {"goal": "protein", "budget": 10, "brandSlug": "mcdonald_s", "now": NOW_MS, **opts}
    return run_js(
        f"(() => {{ const b = B.buildBasket(items, {json.dumps(opts)});"
        " return {total: b.total, protein: b.protein, split: b.split,"
        " picks: b.picks.map(p => [p.item.title, p.price, p.isDeal,"
        " p.isDeal ? String(p.item.price_deal.deal_id) : null])}; })()"
    )


def test_lunch_basket_matches_the_spec():
    b = basket(daypart="main")
    assert b["picks"] == [
        ["McDouble", 3.0, True, "68"],
        ["Cheeseburger", 2.49, False, None],
        ["Double Cheeseburger", 4.29, False, None],
    ]
    assert b["total"] == 9.78 and b["protein"] == 62


def test_each_deal_prices_one_item():
    b = basket(daypart="breakfast")
    deal_ids = [p[3] for p in b["picks"] if p[2]]
    assert deal_ids and len(deal_ids) == len(set(deal_ids))
    # The $2 Breakfast Sandwich deal (161) covers several sandwiches; only
    # one of them gets the $2 price, any other is at its menu price.
    two_dollar = [p for p in b["picks"] if p[3] == "161"]
    assert len(two_dollar) == 1 and two_dollar[0][1] == 2.0
    assert b["total"] <= 10


def test_breakfast_and_main_menu_never_mix():
    items = json.loads(FIXTURE.read_text())
    breakfast = {i["title"] for i in items if i["category"] == "Breakfast"}
    assert basket(daypart="main")["split"] is True
    assert not breakfast & {p[0] for p in basket(daypart="main")["picks"]}
    assert {p[0] for p in basket(daypart="breakfast")["picks"]} <= breakfast


def test_stale_prices_never_enter_the_basket():
    items = json.loads(FIXTURE.read_text())
    stale = {i["title"] for i in items if (i["price_observed_at"] or "") < "2026-10-21"}
    assert stale, "fixture should include some old prices"
    for daypart in ("main", "breakfast"):
        for budget in (5, 10, 20):
            assert not stale & {p[0] for p in basket(daypart=daypart, budget=budget)["picks"]}


def test_budget_and_size_limits_hold():
    for budget in (5, 10, 15, 20):
        b = basket(daypart="main", budget=budget)
        assert b["total"] <= budget and len(b["picks"]) <= 4


def test_place_detection_rules():
    def detect(places, acc=20):
        return run_js(f"B.detectPlace({json.dumps(places)}, {json.dumps(acc)})")

    mcd = {"slug": "mcdonald_s", "distance": 40}
    assert detect([mcd, {"slug": "wendy_s", "distance": 200}])["kind"] == "here"
    assert detect([mcd, {"slug": "wendy_s", "distance": 70}])["kind"] == "ask"  # too close to call
    assert detect([mcd], acc=400)["kind"] == "ask"  # GPS too vague to claim it
    assert detect([{"slug": "kfc", "distance": 900}])["kind"] == "far"
    assert detect([])["kind"] == "none"


def test_every_site_chain_has_an_osm_brand_id():
    import importlib.util

    spec = importlib.util.spec_from_file_location("generate", ROOT / "website" / "generate.py")
    generate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(generate)
    assert set(generate.BRAND_WIKIDATA) == set(generate.BRAND_SLUGS)
    assert all(qids for qids in generate.BRAND_WIKIDATA.values())


def test_nearby_rows_become_one_nearest_place_per_chain():
    brands = [
        {"slug": "taco_bell", "name": "Taco Bell", "qids": ["Q752941"]},
        {"slug": "kfc", "name": "KFC", "qids": ["Q524757"]},
        {"slug": "mcdonald_s", "name": "McDonald's", "qids": ["Q38076"]},
    ]
    rows = [
        {"qids": "Q38076", "street": "124 East State Street", "city": "West Lafayette", "distance_m": 300},
        {"qids": "Q38076", "street": "1 Far Rd", "city": "X", "distance_m": 900},
        {"qids": "Q752941;Q524757", "street": "", "city": None, "name": "Taco Bell / KFC", "distance_m": 40},
        {"qids": "Q999", "distance_m": 1},
    ]
    places = run_js(f"B.placesFromRows({json.dumps(rows)}, {json.dumps(brands)})")
    assert [(p["slug"], p["distance"]) for p in places] == [("taco_bell", 40), ("kfc", 40), ("mcdonald_s", 300)]
    assert places[2]["address"] == "124 East State Street, West Lafayette"
    assert places[0]["address"] == "Taco Bell / KFC"


def test_nearby_sql_only_takes_numbers_and_brand_ids():
    sql = run_js('B.nearbySql(40.42, -86.9, 2000, ["Q38076", "Q1\'; DROP TABLE x; --"])')
    assert "(Q38076)" in sql and "DROP" not in sql
    assert "ST_DWithin" in sql and "ST_MakeEnvelope(" in sql
    with pytest.raises(subprocess.CalledProcessError):
        run_js('B.nearbySql("40; DROP", -86.9, 2000, ["Q38076"])')
