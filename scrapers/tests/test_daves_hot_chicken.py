"""Dave's Hot Chicken: the nutrition PDF parser and the reviewed price list.

`fixtures/daves_nutrition_pages_1_3.txt` is pdfplumber's text for pages 1-3
of the chain's PDF (revised 3/16/26), so the parser is pinned without a
network call.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from foodeals.db_writer import _canonical_key, _slugify
from foodeals.nutrition import NUTRITION_SOURCES, link_facts
from foodeals.nutrition.daves_hot_chicken import facts_from_rows, parse_lines
from foodeals.scrapers.franchises.menu_scrapers.daves_hot_chicken_menu import (
    PRICES_FILE,
    PRICES_URL,
    DavesHotChickenMenuScraper,
    items_from_price_list,
    source_label,
)

FIXTURE = Path(__file__).parent / "fixtures" / "daves_nutrition_pages_1_3.txt"


@pytest.fixture(scope="module")
def facts():
    lines = FIXTURE.read_text(encoding="utf-8").splitlines()
    return {f.item_name: f for f in facts_from_rows(parse_lines(lines))}


def test_combos_use_mild_reaper_and_board_names(facts) -> None:
    one = facts["#1 Two Tenders & Fries"]
    assert (one.calories, one.protein_g, one.serving_size_g) == (1350, 56, 570)
    assert facts["#2 Two Sliders & Fries"].calories == 1620
    assert facts["#5 One Tender & Fries"].protein_g == 31
    assert not any("Dave's #" in name for name in facts)


def test_combo_names_match_their_protein(facts) -> None:
    tender, slider, fries = 25, 31, 6
    assert facts["Single Tender"].protein_g == tender
    assert facts["Single Slider"].protein_g == slider
    assert facts["French Fries"].protein_g == fries
    assert facts["#1 Two Tenders & Fries"].protein_g == 2 * tender + fries
    assert facts["#2 Two Sliders & Fries"].protein_g == 2 * slider + fries
    assert facts["#3 Slider, Tender & Fries"].protein_g == slider + tender + fries
    assert facts["#4 One Slider & Fries"].protein_g == slider + fries
    assert facts["#5 One Tender & Fries"].protein_g == tender + fries


def test_wrapped_row_and_spice_choice(facts) -> None:
    # The Not Hot row of this item wraps over three lines; it must be read
    # as a row (and then dropped as the low-spice variant), not lost or
    # glued to a neighbour.
    lines = FIXTURE.read_text(encoding="utf-8").splitlines()
    raw = {name for name, _, _ in parse_lines(lines)}
    assert "Single Not Chicken Slider (no sides), Not Hot & Lite Mild Spice" in raw
    assert facts["Single Not Chicken Slider"].calories == 520
    assert facts["Top-Loaded Fries"].calories == 1000  # the Med/Hot row


def test_condiments_and_sharing_sizes_left_out(facts) -> None:
    names = " | ".join(facts).lower()
    for word in ("ketchup", "ranch", "dipper", "packet", "hot box", "cheese slice", "cheese sauce"):
        assert word not in names
    # "Saucy Bites" are a real item, not a sauce.
    assert facts["10 Saucy Bites w/Buffalo"].protein_g == 37
    assert "Top-Loaded Buffalo Mac (Large)" not in facts  # sharing size
    assert len(facts) == 29


def test_price_list_items_pass_the_plausibility_checks(facts) -> None:
    # The checks `cli nutrition --apply` runs; the first live run rejected a
    # "...Buffalo Sauce" item as a condiment and a 2,960 kcal sharing size.
    from foodeals.classification import classify_menu_item
    from foodeals.verification import ERROR, check_nutrition_row

    doc = json.loads(PRICES_FILE.read_text(encoding="utf-8"))
    for row in doc["items"]:
        fact = facts[row["name"]]
        cls = classify_menu_item(item_name=row["name"], category=row["category"])
        report = check_nutrition_row({
            **cls, "name": row["name"], "calories": fact.calories,
            "protein_g": fact.protein_g, "carbs_g": fact.carbs_g, "fat_g": fact.fat_g,
        })
        errors = [f for f in report.findings if f.severity == ERROR]
        assert not errors, (row["name"], errors)


def test_registered_under_its_brand() -> None:
    source = NUTRITION_SOURCES["daves_hot_chicken"]
    assert _slugify(source.chain_name) == "dave_s_hot_chicken"
    assert _slugify(DavesHotChickenMenuScraper.chain_name) == "dave_s_hot_chicken"


def test_every_source_takes_the_cli_limit_argument() -> None:
    # `cli nutrition` builds every source as source_class(limit=...); the
    # first Dave's run failed on exactly this.
    for key, cls in NUTRITION_SOURCES.items():
        cls(limit=None)


def test_every_price_list_name_links_to_a_fact(facts) -> None:
    doc = json.loads(PRICES_FILE.read_text(encoding="utf-8"))
    rows = [
        {"id": i, "name": row["name"], "canonical_key": _canonical_key(row["name"])}
        for i, row in enumerate(doc["items"], 1)
    ]
    result = link_facts(list(facts.values()), rows, brand_slug="dave_s_hot_chicken")
    linked = {link.menu_item_id for link in result.links}
    assert linked == {row["id"] for row in rows}


def _doc(**source):
    return {
        "source": {"observed_on": "2026-12-24", "store": "Dave's, Fresno CA", **source},
        "items": [
            {"name": "#1 Two Tenders & Fries", "category": "Combos", "board_name": "#1 2 Tenders", "price": 12.49},
            {"name": "Kale Slaw", "category": "Sides", "board_name": None, "price": None},
        ],
    }


def test_price_list_stores_only_priced_items() -> None:
    items = items_from_price_list(_doc(), "daves_hot_chicken", "Dave's Hot Chicken")
    assert [(i.name, i.price, i.description) for i in items] == [
        ("#1 Two Tenders & Fries", 12.49, "#1 2 Tenders")
    ]


def test_price_list_needs_a_date() -> None:
    assert items_from_price_list(_doc(observed_on=None), "d", "Dave's") == []
    assert source_label({"observed_on": None}) is None
    assert source_label({"observed_on": "2026-12-24", "store": "Fresno CA"}) == (
        "menu board photo, Fresno CA"
    )
    assert source_label({"observed_on": "2026-07-01", "name": "daves-menu.us price sheet"}) == (
        "daves-menu.us price sheet"
    )


def test_committed_price_list() -> None:
    scraper = DavesHotChickenMenuScraper()
    items = {i.name: i.price for i in scraper.scrape()}
    # The Trenton, NJ menu board, photographed 2026-12-26.
    assert items["#1 Two Tenders & Fries"] == 12.99
    assert items["French Fries"] == 3.49 and items["Single Tender"] == 4.99
    assert len(items) == 14
    # Not on that board: not stored this time (older prices keep their date).
    for absent in ("#5 One Tender & Fries", "Top-Loaded Fries (Small)", "10 Saucy Bites w/Buffalo"):
        assert absent not in items
    assert scraper.observed_at == "2026-12-26"
    assert scraper.price_source_url == PRICES_URL  # a photo has no URL of its own
    assert scraper.price_source_name == "Menu board photo, Trenton, NJ"


def test_price_list_rejects_implausible_prices() -> None:
    doc = _doc()
    doc["items"][0]["price"] = 1249
    with pytest.raises(ValueError):
        items_from_price_list(doc, "daves_hot_chicken", "Dave's Hot Chicken")
