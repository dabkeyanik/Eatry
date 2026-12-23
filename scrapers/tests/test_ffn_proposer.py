"""The fastfoodnutrition.org proposer: parsing, matching and the review file.

The matching cases are taken from the first real run, on Del Taco
(2026-12-23), checked against the 25 rows transcribed by hand.
"""

from __future__ import annotations

from foodeals.nutrition import ffn
from foodeals.nutrition.ffn import (
    ACCEPTED,
    AMBIGUOUS,
    EXCLUDED,
    FAILED_CHECK,
    REVIEW,
    UNMATCHED,
    Page,
    accepted_facts,
    match,
    match_one,
    merge_reviewed,
    parse_index,
    parse_item,
)


def page(name: str, path: str, cal=500.0, p=20.0, f=20.0, c=60.0, serving="1 burrito") -> Page:
    return Page(name=name, path=path, calories=cal, protein_g=p, fat_g=f, carbs_g=c, serving=serving)


INDEX_HTML = """
<ul class="rest_links"><li><a href="/del-taco/calculator">Calculator</a></li></ul>
<li class="filter_target" data-calories="270" title="3 Layer Queso Nachos"><div class="461">
<a title="x" class="c_t listlink" href="/del-taco/3-layer-queso-nachos">3 Layer Queso Nachos</a></div></li>
<li class="filter_target" data-calories="320" title="Bean &amp; Cheese Cup"><div>
<a class="c_t" href="/del-taco/bean-cheese-cup">Bean &amp; Cheese Cup</a></div></li>
<li class="filter_target" data-calories="320" title="Bean &amp; Cheese Cup"><div>
<a class="c_t" href="/del-taco/bean-cheese-cup">Bean &amp; Cheese Cup</a></div></li>
"""

ITEM_HTML = """
<h1>Del Taco Bean &amp; Cheese Cup Nutrition Facts</h1>
<div>Updated: 8/14/2020</div>
<table><tr><td>Serving Size</td><td>1 cup</td></tr>
<tr><td>Calories</td><td>320</td><td><a>See analysis</a></td></tr>
<tr><td><b>Total Fat</b> 4g</td></tr>
<tr><td><b>Total Carbohydrates</b> 52g</td></tr>
<tr><td><b>Protein</b> 20g</td></tr></table>
"""

VARIANT_HTML = """
<a href="/del-taco/12-lb-bean-cheese-burrito/with-green-sauce">with Green Sauce</a>
<a href="/del-taco/12-lb-bean-cheese-burrito/with-red-sauce">with Red Sauce</a>
<a href="/del-taco/12-lb-bean-cheese-burrito/with-red-sauce">Bean &amp; Cheese Burrito with Red Sauce
  MOST CALORIES Nutrition Facts 470 calories and a great deal more text after it</a>
"""


class TestParsing:
    def test_index_lists_items_once_and_skips_tabs(self) -> None:
        assert parse_index(INDEX_HTML, "del-taco") == [
            ("3 Layer Queso Nachos", "/del-taco/3-layer-queso-nachos"),
            ("Bean & Cheese Cup", "/del-taco/bean-cheese-cup"),
        ]

    def test_item_panel(self) -> None:
        values, variants = parse_item(ITEM_HTML, "/del-taco/bean-cheese-cup")
        assert variants == []
        assert values == {
            "updated": "8/14/2020", "serving": "1 cup", "calories": 320.0,
            "fat_g": 4.0, "carbs_g": 52.0, "protein_g": 20.0,
        }

    def test_variants_take_their_short_tab_label(self) -> None:
        _, variants = parse_item(VARIANT_HTML, "/del-taco/12-lb-bean-cheese-burrito")
        assert variants == [
            ("with Green Sauce", "/del-taco/12-lb-bean-cheese-burrito/with-green-sauce"),
            ("with Red Sauce", "/del-taco/12-lb-bean-cheese-burrito/with-red-sauce"),
        ]


PAGES = [
    page("Bean & Cheese Cup", "/d/bean-cheese-cup", 320, 20, 4, 52, "1 cup"),
    page("Double Del Cheeseburger", "/d/double", 690, 30, 47, 35, "1 burger"),
    page("Bacon Double Del Cheeseburger", "/d/bacon-double", 740, 33, 51, 35, "1 burger"),
    page("Grilled Chicken Taco", "/d/gct", 210, 15, 9, 17, "1 taco"),
    page("The Del Taco Crunchy", "/d/tdt/crunchy", 160, 8, 9, 12, "1 taco"),
    page("The Del Taco Soft", "/d/tdt/soft", 170, 8, 8, 15, "1 taco"),
    page("Epic Cali Bacon Burrito Chicken", "/d/ecb/chicken", 860, 39, 45, 76),
    page("Donut Bites", "/d/donut-bites", 240, 3, 13, 28, "51g"),
    page("Hot Coffee", "/d/hot-coffee", 10, 0, 0, 2, "1 cup"),
]


class TestMatching:
    def test_exact_one_unit_serving_is_accepted(self) -> None:
        p = match_one("Bean & Cheese Cup", PAGES)
        assert (p.status, p.method) == (ACCEPTED, "exact")
        assert p.page and p.page["path"] == "/d/bean-cheese-cup"

    def test_exact_but_grams_only_goes_to_review(self) -> None:
        """Donut Bites: the page is 51 g, and the price says nothing of size."""
        p = match_one("Donut Bites", PAGES)
        assert p.status == REVIEW
        assert "51g" in p.note

    def test_reordered_words_are_still_exact(self) -> None:
        p = match_one("Epic Chicken Cali Bacon Burrito", PAGES)
        assert p.status == ACCEPTED

    def test_close_name_is_proposed_not_accepted(self) -> None:
        p = match_one("Epic Grilled Chicken Cali Bacon Burrito", PAGES)
        assert (p.status, p.method) == (REVIEW, "fuzzy")

    def test_variants_the_name_does_not_choose_are_ambiguous(self) -> None:
        p = match_one("The Del Taco", PAGES)
        assert p.status == AMBIGUOUS
        assert p.page is None

    def test_nothing_close_is_unmatched_with_candidates(self) -> None:
        p = match_one("Crispy Jumbo Shrimp Burrito", PAGES)
        assert p.status == UNMATCHED
        assert p.page is None

    def test_numbers_that_dont_add_up_are_refused(self) -> None:
        """Hot Coffee: 4P+4C+9F is 8 kcal against 10 stated."""
        p = match_one("Hot Coffee", PAGES)
        assert p.status == FAILED_CHECK

    def test_exact_match_keeps_a_page_a_fuzzy_one_also_wanted(self) -> None:
        """'Del Cheeseburger' is not the Double; the run nearly said it was."""
        props = {p.menu_name: p for p in match(
            ["Double Del Cheeseburger", "Grilled Chicken Taco", "Grilled Chicken Big Fat Taco"],
            PAGES,
        )}
        assert props["Grilled Chicken Taco"].status == ACCEPTED
        loser = props["Grilled Chicken Big Fat Taco"]
        assert loser.status == AMBIGUOUS and loser.page is None
        assert "Grilled Chicken Taco" in loser.note


class TestReviewFile:
    def test_a_reviewed_decision_survives_a_rerun(self) -> None:
        fresh = match(["The Del Taco", "Bean & Cheese Cup"], PAGES)
        previous = {"items": [{
            "menu_name": "The Del Taco", "status": ACCEPTED, "reviewed": True,
            "page": {"path": "/d/tdt/crunchy", "calories": 160, "protein_g": 8,
                     "fat_g": 9, "carbs_g": 12},
        }]}
        items = {i["menu_name"]: i for i in merge_reviewed(fresh, previous)}
        assert items["The Del Taco"]["status"] == ACCEPTED
        assert items["Bean & Cheese Cup"]["status"] == ACCEPTED

    def test_only_accepted_rows_become_facts(self) -> None:
        doc = {"items": [
            {"menu_name": "A", "status": ACCEPTED,
             "page": {"path": "/d/a", "calories": 300, "protein_g": 20, "fat_g": 10, "carbs_g": 30}},
            {"menu_name": "B", "status": REVIEW,
             "page": {"path": "/d/b", "calories": 300, "protein_g": 20, "fat_g": 10, "carbs_g": 30}},
            {"menu_name": "C", "status": EXCLUDED, "page": None},
        ]}
        facts = list(accepted_facts(doc))
        assert [f.item_name for f in facts] == ["A"]
        assert facts[0].source_url == ffn.SITE + "/d/a"
        assert facts[0].chain_item_id == "/d/a"


class TestRaisingCanesFromFile:
    """The first chain moved from a hand-typed list to a reviewed file."""

    def test_the_reviewed_file_gives_the_nine_rows(self) -> None:
        from foodeals.nutrition import RaisingCanesNutritionSource
        from foodeals.nutrition.linker import canonical_key

        facts = {f.item_name: f for f in RaisingCanesNutritionSource().iter_facts()}
        assert set(facts) == {
            "3 Finger Combo", "Box Combo", "Caniac Combo", "Kids Combo",
            "Chicken Finger", "Sandwich", "Crinkle-Cut Fries", "Coleslaw",
            "Texas Toast",
        }
        finger = facts["Chicken Finger"]
        assert (finger.calories, finger.protein_g) == (130, 13)
        for fact in facts.values():
            assert canonical_key(fact.item_name)
            energy = 4 * fact.protein_g + 4 * fact.carbs_g + 9 * fact.fat_g
            assert abs(energy / fact.calories - 1) <= ffn.ATWATER_TOLERANCE, fact.item_name

    def test_plural_and_singular_match(self) -> None:
        pages = [page("Chicken Fingers", "/rc/chicken-fingers", 130, 13, 6, 5, "1 finger")]
        assert match_one("Chicken Finger", pages).status == ACCEPTED


class TestZaxbysRules:
    def test_one_serving_is_not_one_item(self) -> None:
        """Every Zaxby's panel says '1 serving'; Fried Pickles is 860 kcal."""
        pages = [page("Fried Pickles", "/z/fried-pickles", 860, 7, 69, 54, "1 serving")]
        assert match_one("Fried Pickles", pages).status == REVIEW

    def test_piece_is_filler(self) -> None:
        pages = [page("Chicken Fingerz 5 Piece", "/z/cf/5", 610, 46, 39, 19, "1 order")]
        assert match_one("5 Chicken Fingerz", pages).status == ACCEPTED
