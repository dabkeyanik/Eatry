"""The Blogger feed fallback for the Taco Bell deal page."""

from __future__ import annotations


class TestDealFeedFallback:
    def test_page_is_taken_from_the_feed_entry(self) -> None:
        import json

        from foodeals.scrapers.franchises.taco_bell import page_from_feed

        feed = json.dumps({"feed": {"entry": [
            {"content": {"$t": "<p>About</p>"}},
            {"content": {"$t": '<h2 id="tacobell">Taco Bell</h2><div>deals</div>'}},
        ]}})
        html = page_from_feed(feed)
        assert html is not None and 'id="tacobell"' in html

    def test_feed_without_the_section_gives_none(self) -> None:
        from foodeals.scrapers.franchises.taco_bell import page_from_feed

        assert page_from_feed('{"feed": {"entry": []}}') is None
        assert page_from_feed("not json") is None
