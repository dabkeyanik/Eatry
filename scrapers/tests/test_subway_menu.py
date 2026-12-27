"""Subway's current price page has no size column; the section says the size."""

from foodeals.nutrition import ffn
from foodeals.scrapers.franchises.menu_scrapers.ffmp import FfmpRow
from foodeals.scrapers.franchises.menu_scrapers.subway_menu import SubwayMenuScraper, priced_items


def _row(section: str, name: str, price: float) -> FfmpRow:
    return FfmpRow(section=section, name=name, price=price)


ROWS = [
    _row("Meal of the Day", "Spicy Italian Sunday", 6.99),
    _row('6" Deli Faves', "Cold Cut Combo", 4.85),
    _row("Protein Pockets", "Turkey & Ham", 5.65),
    _row("Sandwiches", "Turkey & Ham", 7.55),
    _row("Sandwiches", "Cold Cut Combo", 11.61),   # the footlong of a Deli Fave
    _row("Sandwiches", "Black Forest Ham", 6.59),
    _row("Sandwiches", "Mystery Footlong", 12.99),  # footlong by price alone
    _row("Salads", "Black Forest Ham", 10.19),
    _row("Protein Bowls", "Black Forest Ham", 11.61),
    _row("Dessert", "6 Pack Cookie Box", 5.39),
    _row("Drinks", "Pepsi", 3.11),
]


def test_sizes_and_names_from_sections() -> None:
    got = {name: price for name, _cat, price in priced_items(ROWS)}
    assert got["Cold Cut Combo"] == 4.85              # six-inch, not $11.61
    assert got["Turkey & Ham"] == 7.55                # the sandwich, not the pocket
    assert got["Turkey & Ham Protein Pocket"] == 5.65
    assert got["Black Forest Ham"] == 6.59
    assert got["Black Forest Ham Salad"] == 10.19
    assert got["Black Forest Ham Protein Bowl"] == 11.61
    assert "Mystery Footlong" not in got
    assert "Spicy Italian Sunday" not in got and "Pepsi" not in got


def test_scraper_keeps_cold_cut_combo_but_not_cookie_box(monkeypatch) -> None:
    import foodeals.scrapers.franchises.menu_scrapers.subway_menu as mod

    monkeypatch.setattr(mod, "fetch_rows", lambda url: ROWS)
    scraper = SubwayMenuScraper()
    names = [n for n, _c in scraper.fetch_menu_items()]
    assert "Cold Cut Combo" in names
    assert "6 Pack Cookie Box" not in names
    assert scraper.retire_unlisted
    assert scraper.lookup_price("Cold Cut Combo", scraper.fetch_prices()) == 4.85


def test_ffn_index_plain_links() -> None:
    page = (
        '<a href="/subway/calculator">Calculator</a>'
        '<a href="/subway/tuna">Tuna</a>'
        '<a href="/subway/chicken-bacon-ranch-melt">Chicken &amp;amp; Bacon Ranch</a>'
    )
    assert ffn.parse_index(page, "subway") == [
        ("Tuna", "/subway/tuna"),
        ("Chicken & Bacon Ranch", "/subway/chicken-bacon-ranch-melt"),
    ]


def test_ffn_serving_weight_passed_on() -> None:
    assert ffn.serving_grams("304g") == 304.0
    assert ffn.serving_grams("341 grams") == 341.0
    assert ffn.serving_grams("1 wrap") is None and ffn.serving_grams(None) is None
    from foodeals.nutrition.subway import SubwayNutritionSource

    facts = list(SubwayNutritionSource().iter_facts())
    weighed = [f for f in facts if f.serving_size_g]
    assert len(facts) - len(weighed) < 20  # too few unweighed rows for the per-100 g guess
