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
    """Every page under /deals/ and /items/ is in the sitemap."""
    site = ROOT / "website"
    listed = {loc.split("onrender.com", 1)[1] for loc in
              __import__("re").findall(r"<loc>([^<]+)</loc>", (site / "sitemap.xml").read_text())}
    pages = {"/" + p.parent.relative_to(site).as_posix() + "/"
             for section in ("deals", "items") for p in (site / section).rglob("index.html")}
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
