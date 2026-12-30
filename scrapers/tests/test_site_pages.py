"""website/generate.py page housekeeping.

Stale pages: an ended deal's page used to stay on the site forever (Taco
Bell's and Jack in the Box's August deal pages were still served in
December); the generator now removes what it didn't write.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("site_generate_pages", ROOT / "website" / "generate.py")
gen = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gen)


def _page(root: Path, path: str) -> Path:
    page = root / path.strip("/") / "index.html"
    page.parent.mkdir(parents=True, exist_ok=True)
    page.write_text("<html></html>")
    return page


def test_pages_not_written_this_run_are_removed(tmp_path):
    keep = ["/deals/", "/deals/wendys/", "/deals/wendys/free-chili/", "/items/", "/items/wendys/"]
    for path in keep + ["/deals/taco-bell/", "/deals/taco-bell/party-pack/", "/items/old-chain/"]:
        _page(tmp_path, path)
    _page(tmp_path, "/about/")  # outside deals/ and items/: never touched
    (tmp_path / "items" / "wendys" / "data.json").write_text("{}")  # not a page

    removed = gen.remove_stale_pages(tmp_path, keep + ["/about/"])

    assert sorted(removed) == ["/deals/taco-bell/", "/deals/taco-bell/party-pack/", "/items/old-chain/"]
    assert not (tmp_path / "deals" / "taco-bell").exists()  # empty folders go too
    assert not (tmp_path / "items" / "old-chain").exists()
    for path in keep + ["/about/"]:
        assert (tmp_path / path.strip("/") / "index.html").exists()
    assert (tmp_path / "items" / "wendys" / "data.json").exists()


def test_committed_site_has_no_unlisted_pages():
    """Every page under /deals/, /items/, /best/ and /compare/ is in the sitemap."""
    site = ROOT / "website"
    listed = {loc.split("onrender.com", 1)[1] for loc in
              __import__("re").findall(r"<loc>([^<]+)</loc>", (site / "sitemap.xml").read_text())}
    pages = {"/" + p.parent.relative_to(site).as_posix() + "/"
             for section in ("deals", "items", "best", "compare") for p in (site / section).rglob("index.html")}
    assert pages - listed == set()


def test_titles_fit_65_characters():
    long = "Happier Hour Drinks - Medium Fountain Drink or Freeze for $1 from 2 - 5 PM"
    title = gen.page_title(long, " | Taco Bell | Eatry")
    assert len(title) <= 65 and title.endswith("… | Taco Bell | Eatry")
    assert gen.page_title("Mix & Match Deal", " | Domino's | Eatry") == "Mix & Match Deal | Domino's | Eatry"


def test_descriptions_land_between_70_and_158_characters():
    short = gen.meta_description("Large 1-Topping Pizza Carryout Deal", filler="Domino's deal, ranked by protein and calories per dollar with real nutrition.")
    assert 70 <= len(short) <= 158 and short.startswith("Large 1-Topping Pizza Carryout Deal. Domino's deal")
    long = gen.meta_description("word " * 80)
    assert len(long) <= 158 and long.endswith("…") and not long.endswith(" …")
    ok = "x" * 100
    assert gen.meta_description(ok) == ok


def _item(item_id, title, brand="mcdonald_s", **kw):
    row = {"item_id": str(item_id), "title": title, "brand_slug": brand, "brand_name": "McDonald's",
           "brand_url_slug": gen.BRAND_SLUGS.get(brand), "category": None, "item_kind": "entree"}
    row.update(kw)
    return row


def test_item_urls_are_stable_and_unique():
    items = [_item(30, "McDouble"), _item(12, "McDouble®"), _item(5, "Big Mac"), _item(7, "Mystery", brand="nope")]
    urls = gen.assign_item_urls(items)
    assert urls["12"] == "/items/mcdonalds/mcdouble/"  # lower id keeps the plain slug
    assert urls["30"] == "/items/mcdonalds/mcdouble-30/"
    assert urls["5"] == "/items/mcdonalds/big-mac/"
    assert "7" not in urls  # no brand page, no item page


def test_item_groups_read_chain_categories_loosely():
    g = gen.item_group
    assert g(_item(1, "x", category="Burgers")) == "burgers"
    assert g(_item(1, "x", category="Burgers & Chicken")) == "chicken"
    assert g(_item(1, "x", category="Sandwiches", item_kind="breakfast")) == "breakfast"
    assert g(_item(1, "x", category="Entrees", brand="chick_fil_a")) == "chicken"
    assert g(_item(1, "x", category="Entrees")) is None
    assert g(_item(1, "x", category="Burritos")) == "mexican"
    assert g(_item(1, "x", category="Fries & Sides")) is None
    assert g(_item(1, "x", category="Desserts & Shakes")) is None


def test_sitemap_lastmod_moves_only_when_a_page_changes(tmp_path):
    def write(path, text):
        page = tmp_path / path.strip("/") / "index.html" if path != "/" else tmp_path / "index.html"
        page.parent.mkdir(parents=True, exist_ok=True)
        page.write_text(text)

    write("/", "home, refreshed 2026-12-01")
    write("/items/", "items v1, refreshed 2026-12-01")
    assert gen.sitemap_lastmods(tmp_path, ["/", "/items/"], "2026-12-01") == {
        "/": "2026-12-01", "/items/": "2026-12-01"}

    write("/", "home, refreshed 2026-12-02")  # only the build date changed
    write("/items/", "items v2, refreshed 2026-12-02")
    write("/best/", "new page, refreshed 2026-12-02")
    assert gen.sitemap_lastmods(tmp_path, ["/", "/items/", "/best/"], "2026-12-02") == {
        "/": "2026-12-01", "/items/": "2026-12-02", "/best/": "2026-12-02"}


def test_vs_page_names_the_winner_from_medians():
    gen.ITEM_URLS.clear()
    a = [_item(1, "Cheap Burger", protein_per_dollar=8.0, calories_per_dollar=150, lean=12.0, price=2.5,
               protein_g=20, calories=240)]
    b = [_item(2, "Dear Burger", brand="wendy_s", brand_name="Wendy's", protein_per_dollar=5.0,
               calories_per_dollar=200, lean=10.0, price=4.0, protein_g=20, calories=200)]
    page = gen.render_vs_page({"name": "McDonald's", "url_slug": "mcdonalds"}, {"name": "Wendy's", "url_slug": "wendys"},
                              a, b, generated_at="2026-12-29")
    assert "<h1>McDonald&#x27;s vs Wendy&#x27;s: which is better value?</h1>" in page
    assert ("McDonald&#x27;s gets you more protein per dollar (median 8.0 vs 5.0 g/$), "
            "while Wendy&#x27;s gets you more calories per dollar (median 200 vs 150 cal/$)") in page
