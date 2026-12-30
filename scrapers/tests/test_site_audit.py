"""Checks on the committed static site (website/), from the 2026-12-26 audit.

The site is regenerated daily by the deals workflow and committed, so these
run on what is actually served: a generator change that breaks a link,
drops a canonical tag or pushes a title past 65 characters fails CI.
"""

from __future__ import annotations

import re
from html.parser import HTMLParser
from pathlib import Path

import pytest

SITE = Path(__file__).resolve().parents[2] / "website"
PAGES = sorted(SITE.rglob("index.html")) + [SITE / "404.html"]


class Page(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.lang = None
        self.title = ""
        self._in_title = False
        self.meta: dict[str, str] = {}
        self.canonical = None
        self.headings: list[int] = []
        self.links: list[str] = []
        self.ids: list[str] = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if "id" in a:
            self.ids.append(a["id"])
        if tag == "html":
            self.lang = a.get("lang")
        elif tag == "title":
            self._in_title = True
        elif tag == "meta" and (a.get("name") or a.get("property")):
            self.meta[a.get("name") or a.get("property")] = a.get("content") or ""
        elif tag == "link" and a.get("rel") == "canonical":
            self.canonical = a.get("href")
        elif re.fullmatch(r"h[1-6]", tag):
            self.headings.append(int(tag[1]))
        if tag in ("a", "link") and a.get("href"):
            self.links.append(a["href"])
        if tag == "script" and a.get("src"):
            self.links.append(a["src"])

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False

    def handle_data(self, data):
        if self._in_title:
            self.title += data


def parse(path: Path) -> Page:
    page = Page()
    page.feed(path.read_text(encoding="utf-8"))
    return page


def name(path: Path) -> str:
    return path.relative_to(SITE).as_posix()


@pytest.mark.parametrize("path", PAGES, ids=name)
def test_page_basics(path):
    page = parse(path)
    assert page.lang == "en"
    assert page.headings.count(1) == 1, "exactly one h1"
    for a, b in zip(page.headings, page.headings[1:]):
        assert b <= a + 1, f"heading jumps h{a} -> h{b}"
    title = page.title.strip()
    assert title and len(title) <= 65, title
    assert 70 <= len(page.meta.get("description", "")) <= 160, page.meta.get("description")
    assert page.meta.get("og:title") and page.meta.get("og:image") and page.meta.get("viewport")
    if path.name == "index.html":
        assert page.canonical, "canonical link"
    assert len(page.ids) == len(set(page.ids)), "duplicate id"


@pytest.mark.parametrize("path", PAGES, ids=name)
def test_internal_links_resolve(path):
    for href in parse(path).links:
        if href.startswith(("http", "mailto:", "#", "data:", "tel:")) or href.startswith("/app/"):
            continue
        target = href.split("#")[0].split("?")[0]
        if not target:
            continue
        resolved = SITE / target.lstrip("/") if target.startswith("/") else path.parent / target
        assert resolved.exists() or (resolved / "index.html").exists(), f"{href} is missing"


def test_flutter_app_is_linked_but_not_crawled():
    """/app/ is canvas-rendered and uncrawlable: since the app gained the
    walk-in screen the footer (and /built/) link it for people, while
    robots.txt keeps crawlers out."""
    assert "Disallow: /app/" in (SITE / "robots.txt").read_text(encoding="utf-8")
    home = (SITE / "index.html").read_text(encoding="utf-8")
    assert 'href="/app/"' in home.split('<footer class="site-footer">')[1]
