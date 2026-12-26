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


def menu_price(p):
    """Python twin of here.js menuPrice: nearest dime, less a cent."""
    return max(0.09, round(round(p * 10) / 10 - 0.01, 2))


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


def test_store_correction_scales_prices_and_drops_deals():
    # Airport-style correction: a $6.29 menu item costs $8.49 here, and the
    # national deals aren't honored.
    out = run_js(
        "(() => { const adj = {factor: B.factorFrom(items.find(i => i.title === 'Egg McMuffin'), 8.49),"
        " noDeals: true, at: " + str(NOW_MS) + "};"
        " const a = B.adjustItems(items, adj);"
        " const mc = a.find(i => i.title === 'McDouble');"
        " const b = B.buildBasket(a, {goal: 'protein', budget: 10, daypart: 'main', brandSlug: 'mcdonald_s', now: " + str(NOW_MS) + "});"
        " return {factor: adj.factor, mcdouble: [mc.price, mc.price_is_deal], anyDeal: a.some(i => i.price_is_deal),"
        " total: b.total, picks: b.picks.map(p => p.item.title)}; })()"
    )
    assert out["factor"] == pytest.approx(8.49 / 6.29, abs=0.001)
    # McDouble loses its $3.00 deal price and is its $3.99 menu price, scaled.
    assert out["mcdouble"] == [menu_price(3.99 * out["factor"]), False]
    assert out["anyDeal"] is False
    assert 0 < out["total"] <= 10


def test_correction_keeps_deals_when_the_store_honors_them():
    out = run_js(
        "(() => { const a = B.adjustItems(items, {factor: 1.2, noDeals: false, at: 1});"
        " const mc = a.find(i => i.title === 'McDouble'); const cb = a.find(i => i.title === 'Cheeseburger');"
        " return [mc.price, mc.price_is_deal, cb.price]; })()"
    )
    assert out == [3.0, True, menu_price(2.49 * 1.2)]


def test_implausible_corrections_are_refused():
    assert run_js("B.factorFrom({price: 5, regular_price: 5}, 50)") is None
    assert run_js("B.factorFrom({price: 5, regular_price: 5}, 'abc')") is None
    assert run_js("B.factorFrom({price: 5, regular_price: 5}, 6.5)") == 1.3


def test_airport_and_store_id_come_through():
    places = run_js(
        'B.placesFromRows([{osm_type: "N", osm_id: 42, qids: "Q38076", street: "", city: null,'
        ' name: "McDonald\'s", distance_m: 30, airport: "San Diego International Airport"}],'
        ' [{slug: "mcdonald_s", name: "McDonald\'s", qids: ["Q38076"]}])'
    )
    assert places[0]["key"] == "N:42"
    assert places[0]["airport"] == "San Diego International Airport"


SMOKE = Path(__file__).parent / "fixtures" / "here_smoke.js"
PRICE_INDEX_FIXTURE = Path(__file__).parent / "fixtures" / "here_price_index.json"


def render_store_screen(scenario: str) -> str:
    out = subprocess.run(
        ["node", str(SMOKE), str(HERE_JS), str(FIXTURE), str(PRICE_INDEX_FIXTURE), scenario],
        capture_output=True, text=True, check=True,
    )
    return out.stdout


def test_store_screen_renders_with_city_prices():
    text = render_store_screen("city")
    assert "You’re at McDonald's" in text
    assert "Prices adjusted for San Diego: +24%" in text
    assert "Drive Thru Index" in text
    assert "Best order under $10" in text
    assert "\u2248$" in text  # scaled prices are marked as estimates
    assert "scaled to San Diego prices" in text  # and the footnote says so
    assert "up to 4 items" in text


def test_airport_store_screen_turns_deals_off_and_keeps_city_prices():
    text = render_store_screen("airport")
    assert "Airport location (San Diego International Airport)" in text
    assert "Prices adjusted for San Diego: +24%" in text
    assert "one of each, no deals" in text
    assert "McDouble $3.00" not in text  # its national deal price isn't offered here


def test_local_level_prefers_city_then_state():
    index = json.loads(PRICE_INDEX_FIXTURE.read_text())
    def level(brand, area):
        return run_js(f"B.localLevel({json.dumps(index)}, {json.dumps(brand)}, {json.dumps(area)})")
    assert level("mcdonald_s", {"city": "San Diego", "state": "CA"}) == {"factor": 1.24, "where": "San Diego"}
    assert level("mcdonald_s", {"city": "City of New York", "state": "NY"})["factor"] == 1.23
    assert level("mcdonald_s", {"city": "Nowhere", "state": "CA", "stateName": "California"}) == {"factor": 1.15, "where": "California"}
    assert level("subway", {"city": "San Diego", "state": "CA"}) is None
    assert level("mcdonald_s", None) is None


def test_area_from_boundaries():
    assert run_js("B.areaFromRows([{lvl: '8', name: 'San Diego', iso: null}, {lvl: '4', name: 'California', iso: 'US-CA'}])") == {
        "city": "San Diego", "state": "CA", "stateName": "California"}
    assert run_js("B.areaFromRows([{lvl: '4', name: 'New York', iso: 'US-NY'}, {lvl: '5', name: 'City of New York', iso: null}])")["city"] == "City of New York"
    assert run_js("B.areaFromRows([{lvl: '4', name: 'Nevada', iso: 'US-NV'}])") == {"city": None, "state": "NV", "stateName": "Nevada"}
    assert run_js("B.areaFromRows([])") is None


def test_lean_per_dollar_goal_prefers_lean_and_cheap():
    """The pick has the best protein^2 / (calories x price) among what fits."""
    got = run_js(
        "(() => { const g = B.GOALS.leanvalue;"
        " const pool = items.filter(i => i.protein_g > 0 && i.calories > 0 && i.price > 0 && i.price <= 10);"
        " const best = pool.reduce((a, b) => g.score(b, b.price) > g.score(a, a.price) ? b : a);"
        " const b = B.buildBasket(items, {goal: 'leanvalue', budget: 10, brandSlug: 'mcdonald_s', now: %d});"
        " return {best: best.title, show: g.show(best, best.price),"
        " expected: (best.calories / best.protein_g) * (best.price / best.protein_g),"
        " picks: b.picks.length}; })()" % NOW_MS
    )
    assert got["picks"] >= 1
    assert abs(float(got["show"]) - got["expected"]) < 0.01


# ---- ranking every chain near a ZIP code (rankArea) ----

AREA_ITEMS = [
    # brand_slug, title, price, protein, calories, category
    {"brand_slug": "wendy_s", "title": "Grilled Chicken Wrap", "price": 4.00, "regular_price": 4.00,
     "protein_g": 20, "calories": 300, "category": "Wraps", "price_observed_at": "2026-12-01T00:00:00Z"},
    {"brand_slug": "wendy_s", "title": "Breakfast Baconator", "price": 6.00, "regular_price": 6.00,
     "protein_g": 30, "calories": 730, "category": "Breakfast", "price_observed_at": "2026-12-01T00:00:00Z"},
    {"brand_slug": "subway", "title": "Turkey Sub", "price": 4.00, "regular_price": 4.00,
     "protein_g": 20, "calories": 300, "category": "Subs", "price_observed_at": "2026-12-01T00:00:00Z"},
    {"brand_slug": "kfc", "title": "Far Away Bucket", "price": 1.00, "regular_price": 1.00,
     "protein_g": 50, "calories": 500, "category": "Chicken", "price_observed_at": "2026-12-01T00:00:00Z"},
]
AREA_PLACES = [
    {"slug": "wendy_s", "name": "Wendy's", "distance": 900},
    {"slug": "wendy_s", "name": "Wendy's", "distance": 300},
    {"slug": "subway", "name": "Subway", "distance": 500},
]
AREA_INDEX = {"states": {"IN": {"wendy_s": 125}}, "cities": {}}
AREA = {"city": "West Lafayette", "state": "IN", "stateName": "Indiana"}


def rank_area(**opts):
    opts = {"goal": "protein", "places": AREA_PLACES, "index": AREA_INDEX, "area": AREA,
            "daypart": "main", **opts}
    return run_js(
        f"(() => {{ const r = B.rankArea({json.dumps(AREA_ITEMS)}, {json.dumps(opts)});"
        " return {rows: r.rows.map(x => [x.item.title, x.item.price, x.place.distance]),"
        " total: r.total, split: r.split, levels: r.levels}; })()"
    )


def test_area_scales_each_chain_by_its_own_level():
    """Same food, same national price: Wendy's is +25% in Indiana, Subway has
    no local level, so Subway's sub now ranks first."""
    got = rank_area()
    assert got["rows"] == [["Turkey Sub", 4.0, 500], ["Grilled Chicken Wrap", 4.99, 300]]  # $4 x 1.25, as a menu prints it
    assert got["levels"]["wendy_s"]["factor"] == 1.25
    assert got["levels"]["subway"] is None


def test_area_leaves_out_chains_not_nearby():
    assert "Far Away Bucket" not in [r[0] for r in rank_area()["rows"]]


def test_area_rows_point_at_the_nearest_store():
    wrap = [r for r in rank_area()["rows"] if r[0] == "Grilled Chicken Wrap"][0]
    assert wrap[2] == 300


def test_area_respects_breakfast_hours():
    got = rank_area(daypart="breakfast")
    titles = [r[0] for r in got["rows"]]
    assert got["split"] is True
    assert "Breakfast Baconator" in titles and "Grilled Chicken Wrap" not in titles
    assert "Turkey Sub" in titles  # Subway has no breakfast menu to split on


def test_store_screen_offers_photos_and_reports_accuracy():
    text = render_store_screen("city")
    assert "Read the menu board" in text and "Scan my receipt" in text
    assert "Checked against 12 prices people paid: typically within 4%." in text


def test_prices_seen_at_the_store_replace_ours():
    text = render_store_screen("seen")
    assert "2 prices here came from menu and receipt photos" in text
    assert "seen here Dec 18" in text
    assert "$1.99" in text


def test_staleness_is_relative_to_the_chains_newest_price():
    """Every price of a chain shares its source's "Updated on" date, so a
    four-month-old source must not empty the best order; an item left
    behind by the latest update, or a price over a year old, still is stale."""
    now = NOW_MS  # 2026-12-20
    aug, jun, last_year = "2026-08-28T12:00:00Z", "2026-06-01T12:00:00Z", "2025-11-01T12:00:00Z"
    checks = run_js(
        f"(() => {{ const now = {now};"
        f" const chain = [{{price_observed_at: '{aug}'}}, {{price_observed_at: '{jun}'}},"
        f"  {{price_observed_at: '2026-12-19T00:00:00Z', store_price: true}}];"
        " const newest = B.newestPrice(chain);"
        " return {newest: new Date(newest).toISOString().slice(0, 10),"
        "  aug: B.isStale(chain[0], now, newest), jun: B.isStale(chain[1], now, newest),"
        f"  old: B.isStale({{price_observed_at: '{last_year}'}}, now, Date.parse('{last_year}')),"
        "  none: B.isStale({}, now, newest)}; })()"
    )
    # A photo price from yesterday doesn't move the chain's reference date.
    assert checks == {"newest": "2026-08-28", "aug": False, "jun": True, "old": True, "none": True}


def test_a_chain_priced_months_ago_still_gets_an_order():
    items = json.loads(FIXTURE.read_text())
    for it in items:
        it["price_observed_at"] = "2026-08-28T12:00:00Z"
    out = run_js(
        f"(() => {{ const xs = {json.dumps(items)};"
        f" return B.buildBasket(xs, {{goal: 'protein', budget: 10, brandSlug: 'mcdonald_s',"
        f" daypart: 'main', now: {NOW_MS}}}).picks.length; }})()"
    )
    assert out > 0


def test_scaled_prices_read_like_menu_prices():
    out = run_js("[3.32, 3.16, 1.65, 8.04, 0.04].map(B.menuPrice)")
    assert out == [3.29, 3.19, 1.69, 7.99, 0.09]
    # Scaled items are marked as estimates; a kept deal price is not.
    marks = run_js(
        "(() => { const a = B.adjustItems(items, {factor: 1.07, noDeals: false, at: 1});"
        " const mc = a.find(i => i.title === 'McDouble'); const cb = a.find(i => i.title === 'Cheeseburger');"
        " return [mc.price_estimated, cb.price_estimated, String(cb.price).slice(-1)]; })()"
    )
    assert marks == [False, True, "9"]
