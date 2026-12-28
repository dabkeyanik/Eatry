"""Drive Thru Index price source: page parsing, store choice, matching."""

from datetime import date

from foodeals.prices import dti

RESTAURANT = """
<p>Its basket of 6 items costs $30.04, 5% below the typical Burger King in the US.</p>
<h2>Full menu with prices (5 items)</h2>
<p class="ins__method">Pickup prices from the Burger King app, checked 2026-12-27. Items linked</p>
<table><tbody><tr class="ins__group"><th colspan="3">Other</th></tr>
<tr><td><a href="/items/burger-king/whopper">Whopper</a></td><td class="num">$6.19</td><td class="num">$7.79</td></tr>
<tr><td>Bacon King</td><td class="num">$8.79</td><td class="num">—</td></tr>
<tr><td>4 Pc. Chicken Fries</td><td class="num">$1.99</td><td class="num">$2.49</td></tr>
<tr><td>4 Pc. Chicken Fries</td><td class="num">$2.09</td><td class="num">$2.59</td></tr>
<tr><td>Whopper Jr. &amp; Fries</td><td class="num">$4.00</td><td class="num">$5.00</td></tr>
</tbody></table>
"""


def test_parse_restaurant_reads_menu_date_and_gap():
    m = dti.parse_restaurant(RESTAURANT, "u")
    assert m.checked_on == date(2026, 12, 27)
    assert m.gap_pct == -5.0
    assert m.prices["Whopper"] == 6.19          # linked name
    assert m.prices["Bacon King"] == 8.79
    assert m.prices["Whopper Jr. & Fries"] == 4.00  # entity decoded
    # one name at two prices is a size the page doesn't name: left out
    assert "4 Pc. Chicken Fries" not in m.prices


def test_parse_restaurant_above_and_same():
    assert dti.parse_restaurant(RESTAURANT.replace("5% below", "2% above")).gap_pct == 2.0
    same = RESTAURANT.replace("5% below the typical", "the same as the typical")
    assert dti.parse_restaurant(same).gap_pct == 0.0
    assert dti.parse_restaurant("<p>nothing</p>").gap_pct is None


def test_parse_state_page_first_restaurant_per_city():
    page = (
        '<tr><td><a href="/prices/indiana/anderson#burger-king">Anderson</a></td><td class="num">2</td>'
        '<td><a href="/restaurants/us/in/anderson/burger-king-1">1 Main</a> · <a href="/x">all</a></td></tr>'
        '<tr><td><a href="/prices/indiana/fort-wayne#burger-king">Fort Wayne</a></td><td class="num">1</td>'
        '<td><a href="/restaurants/us/in/fort-wayne/burger-king-2">2 Elm</a></td></tr>'
    )
    assert dti.parse_state_page(page) == {
        "anderson": "/restaurants/us/in/anderson/burger-king-1",
        "fort wayne": "/restaurants/us/in/fort-wayne/burger-king-2",
    }


def test_pick_cities_one_per_state_closest_first():
    csv_text = (
        "city,state,burgerking_index\n"
        "A,IN,101\nB,IN,100\nC,OH,98\nD,TX,105\nE,ZZ,100\nF,FL,\n"
    )
    assert dti.pick_cities(csv_text, "burgerking") == [("IN", "B"), ("OH", "C"), ("IN", "A")]
    assert dti.pick_cities(csv_text, "burgerking", per_state=1) == [("IN", "B"), ("OH", "C")]


def test_typical_prices_median_low_and_min_stores():
    menus = [
        dti.StoreMenu("a", None, 0, {"Whopper": 6.19, "Rare": 1.0}),
        dti.StoreMenu("b", None, 0, {"Whopper": 6.29}),
        dti.StoreMenu("c", None, 0, {"WHOPPER®": 5.99}),
        dti.StoreMenu("d", None, 0, {"Whopper": 6.49, "Rare": 1.0}),
    ]
    out = dti.typical_prices(menus)
    assert out["WHOPPER®"] == (6.19, 4)  # median_low of 5.99, 6.19, 6.29, 6.49
    assert all(n != "Rare" for n in out)  # in only 2 restaurants


def test_propose_exact_review_unmatched_and_keeps_decisions():
    dti_names = ["Whopper", "Whopper Meal", "Spicy Crispy Chicken Jr. Sandwich", "Onion Rings"]
    items = [
        ("whopper", "Whopper®"),
        ("spicy_crispy_chicken_jr", "Spicy Crispy Chicken Jr."),
        ("chicken_jr_meal", "Big Fish"),
        ("kept", "Royal Crispy"),
    ]
    previous = {"kept": {"canonical_key": "kept", "name": "Royal Crispy",
                         "dti_name": "Onion Rings", "status": "excluded", "how": "person"}}
    rows = {r["canonical_key"]: r for r in dti.propose_matches(items, dti_names, previous)}
    assert rows["whopper"]["status"] == "accepted" and rows["whopper"]["dti_name"] == "Whopper"
    assert rows["spicy_crispy_chicken_jr"]["status"] == "review"
    assert rows["spicy_crispy_chicken_jr"]["dti_name"] == "Spicy Crispy Chicken Jr. Sandwich"
    assert rows["chicken_jr_meal"]["status"] == "unmatched"
    assert rows["kept"]["status"] == "excluded"


def test_propose_never_suggests_a_meal_for_an_item():
    rows = dti.propose_matches([("bk", "Bacon King")], ["Bacon King Meal"])
    assert rows[0]["status"] == "unmatched"


def test_accepted_prices_only_accepted_and_reports_missing():
    rows = [
        {"canonical_key": "w", "name": "Whopper", "dti_name": "Whopper", "status": "accepted",
         "allow_jump": True},
        {"canonical_key": "g", "name": "Gone", "dti_name": "Gone", "status": "accepted"},
        {"canonical_key": "r", "name": "R", "dti_name": "Whopper", "status": "review"},
    ]
    prices, missing = dti.accepted_prices(rows, {"Whopper": (6.19, 5)})
    assert prices == [("w", 6.19, True)]
    assert missing == ["Gone"]


def test_match_files_only_name_known_chains_and_statuses():
    import json

    for path in dti.DATA_DIR.glob("*.json"):
        data = json.loads(path.read_text())
        assert data["brand_slug"] in dti.CHAINS, path.name
        for row in data["rows"]:
            assert row["status"] in {"accepted", "review", "excluded", "unmatched"}
            if row["status"] == "accepted":
                assert row["dti_name"], row
