"""promos/brandeating.py: page sections, the fixed-rule checks on a model's
deals, keeping review decisions, and approved entries -> DealRecords.

The page below is made up; it only copies the real page's structure (an
element per chain id followed by a <div> of that chain's promotions)."""

from __future__ import annotations

import json

import pytest

from foodeals.promos import brandeating as be

PAGE = """<html><body>
<p>Last Updated 12/16/2026.</p>
<h3 id="carlsjr">Carl's Jr. / Hardee's</h3>
<div><ul><li><b>Deals</b></li><ul>
<li>Hardee's - $3.99 Chicken Biscuits</li>
<li>Hardee's - 2 for $5 Tender Wraps</li>
</ul></ul></div>
<h3 id="kfc">KFC</h3><div>$7.99 Mini Bundle</div>
<h3 id="kfc">KFC</h3><div>$10 Bucket of the Day on weekdays</div>
<h3 id="popeyes">Popeyes</h3>
<div>$5 Faves - 2 pieces of fried chicken and a biscuit, 3 tenders, or two regular sides.
99-cent Corn Dogs on December 22.</div>
<h3 id="unrelated">Other</h3><div>$1 everything</div>
</body></html>"""

MENU = {
    "Chicken Biscuit": be.MenuEntry("Chicken Biscuit", 4.79),
    "Hand-Breaded Chicken Tender Wrap": be.MenuEntry("Hand-Breaded Chicken Tender Wrap", 3.49),
    "2 Pc. Chicken": be.MenuEntry("2 Pc. Chicken", 5.49),
    "Biscuit": be.MenuEntry("Biscuit", 1.29),
    "3 Pc. Tenders": be.MenuEntry("3 Pc. Tenders", 6.29),
}
TODAY = "2026-12-30"


def deal(**kw):
    base = {"quote": "$3.99 Chicken Biscuits", "title": "$3.99 Chicken Biscuits", "kind": "price_for_items",
            "price": 3.99, "options": [{"label": "", "items": [{"menu_name": "Chicken Biscuit", "quantity": 1}]}],
            "requires_app": False, "requires_loyalty": False, "days_or_hours": None,
            "start_date": None, "end_date": None}
    base.update(kw)
    return base


def check(raw, section=None):
    section = section or be.brand_section(be.extract_sections(PAGE), "hardee_s")
    return be.check_deal(raw, brand_slug="hardee_s", brand_name="Hardee's", section=section, menu=MENU, today=TODAY)


def test_sections_and_date():
    sections = be.extract_sections(PAGE)
    assert be.page_updated(PAGE) == "2026-12-16"
    assert "unrelated" not in sections
    assert sections["kfc"] == "$7.99 Mini Bundle $10 Bucket of the Day on weekdays"  # both KFC sections
    assert be.brand_section(sections, "carl_s_jr") == be.brand_section(sections, "hardee_s")
    assert "2 for $5 Tender Wraps" in be.brand_section(sections, "hardee_s")
    assert be.brand_section(sections, "subway") == ""


@pytest.mark.parametrize("price,text,found", [
    (3.99, "$3.99 Chicken Biscuits", True),
    (5, "2 for $5 Tender Wraps", True),
    (5, "$5.99 Original Bag", False),
    (5, "$50 gift card", False),
    (0.99, "99-cent Corn Dogs", True),
    (7.99, "$17.99 box", False),
])
def test_price_must_be_in_the_quote(price, text, found):
    assert be.price_in_text(price, text) is found


def test_a_good_single_item_deal_is_proposed():
    [entry] = check(deal())
    assert entry["status"] == "proposed"
    assert entry["regular_total"] == 4.79 and entry["price_vs_menu"] == 0.83
    assert entry["problems"] == []


def test_quantity_deals_compare_against_that_many_items():
    [entry] = check(deal(quote="2 for $5 Tender Wraps", title="2 for $5 Tender Wraps", price=5,
                         options=[{"label": "", "items": [{"menu_name": "Hand-Breaded Chicken Tender Wrap", "quantity": 2}]}]))
    assert entry["status"] == "proposed" and entry["regular_total"] == 6.98


@pytest.mark.parametrize("change,status,problem", [
    ({"quote": "$2.99 Chicken Biscuits"}, "invalid", "not on the page"),
    ({"price": 2.99}, "invalid", "not in the quote"),
    ({"kind": "other", "price": None}, "unsupported", "not a set price"),
    ({"options": [{"label": "", "items": [{"menu_name": "Chicken Biscuit Supreme", "quantity": 1}]}]},
     "unsupported", "not on our Hardee's menu"),
    ({"options": []}, "unsupported", "no items named"),
    ({"end_date": "2026-12-22"}, "expired", "ended 2026-12-22"),
    ({"days_or_hours": "December 16"}, "expired", "was on 2026-12-16"),
    ({"days_or_hours": "12/22 only"}, "expired", "was on 2026-12-22"),
])
def test_rules_catch_what_the_model_gets_wrong(change, status, problem):
    [entry] = check(deal(**change))
    assert entry["status"] == status
    assert any(problem in p for p in entry["problems"]), entry["problems"]


def test_flags_for_the_reviewer():
    [dear] = check(deal(price=3.99, options=[{"label": "", "items": [{"menu_name": "Biscuit", "quantity": 1}]}]))
    assert "not cheaper than our menu price ($1.29)" in dear["problems"]
    [timed] = check(deal(days_or_hours="Tuesdays 3-11 PM", requires_loyalty=True))
    assert any("only Tuesdays 3-11 PM" in p for p in timed["problems"])
    assert "rewards members only" in timed["problems"]


def test_each_option_is_its_own_entry():
    section = be.brand_section(be.extract_sections(PAGE), "popeyes")
    raw = deal(quote="$5 Faves - 2 pieces of fried chicken and a biscuit, 3 tenders, or two regular sides",
               title="$5 Faves", price=5, options=[
                   {"label": "2 pieces and a biscuit", "items": [{"menu_name": "2 Pc. Chicken", "quantity": 1},
                                                                 {"menu_name": "Biscuit", "quantity": 1}]},
                   {"label": "3 tenders", "items": [{"menu_name": "3 Pc. Tenders", "quantity": 1}]},
                   {"label": "two regular sides", "items": [{"menu_name": "", "quantity": 2}]},
               ])
    entries = check(raw, section)
    assert [e["status"] for e in entries] == ["proposed", "proposed", "unsupported"]
    assert len({e["key"] for e in entries}) == 3
    assert entries[0]["regular_total"] == 6.78


def test_decisions_survive_a_rerun_only_while_the_deal_is_unchanged():
    approved = check(deal())[0] | {"status": "approved", "review_note": "checked the app"}
    rejected = check(deal(quote="2 for $5 Tender Wraps", title="2 for $5", price=5, options=[
        {"label": "", "items": [{"menu_name": "Hand-Breaded Chicken Tender Wrap", "quantity": 2}]}]))[0] | {"status": "rejected"}
    old = {"deals": [approved, rejected]}

    again = be.merge_decisions(check(deal()) + check(deal(quote="2 for $5 Tender Wraps", title="2 for $5", price=5,
        options=[{"label": "", "items": [{"menu_name": "Hand-Breaded Chicken Tender Wrap", "quantity": 2}]}])), old)
    assert sorted(e["status"] for e in again) == ["approved", "rejected"]
    assert next(e for e in again if e["status"] == "approved")["review_note"] == "checked the app"

    changed = be.merge_decisions(check(deal(options=[{"label": "", "items": [
        {"menu_name": "Chicken Biscuit", "quantity": 2}]}], quote="$3.99 Chicken Biscuits")), old)
    assert changed[0]["status"] == "proposed"  # different items: a new decision


def test_only_approved_unexpired_entries_become_deals():
    single = check(deal())[0] | {"status": "approved"}
    ended = check(deal(title="old", quote="2 for $5 Tender Wraps", price=5, options=[
        {"label": "", "items": [{"menu_name": "Hand-Breaded Chicken Tender Wrap", "quantity": 2}]}]))[0] | {
        "status": "approved", "end_date": "2026-12-01"}
    pending = check(deal(price=3.99))[0]
    data = {"deals": [single, ended, pending]}
    assert be.approved_entries(data, TODAY) == [single]

    record = be.to_deal_record(single, page_date="2026-12-16")
    assert record.deal_type == "fixed_price" and record.confidence == "high"
    assert record.chain_name == "Hardee's" and record.source_url == be.PAGE_URL
    assert record.deal_items == [{"item_name_text": "Chicken Biscuit", "item_role": "discounted_item", "quantity": 1,
                                  "match_confidence": "high",
                                  "notes": "Named from the chain's menu by a model, checked by rule and by a person."}]

    section = be.brand_section(be.extract_sections(PAGE), "popeyes")
    combo = be.check_deal(deal(quote="$5 Faves - 2 pieces of fried chicken and a biscuit", title="$5 Faves", price=5,
                               options=[{"label": "2 pieces and a biscuit", "items": [
                                   {"menu_name": "2 Pc. Chicken", "quantity": 1}, {"menu_name": "Biscuit", "quantity": 1}]}]),
                          brand_slug="popeyes", brand_name="Popeyes", section=section, menu=MENU, today=TODAY)[0]
    record = be.to_deal_record(combo, page_date=None)
    assert record.deal_type == "bundle_price" and record.title == "$5 Faves: 2 pieces and a biscuit"
    assert {i["item_role"] for i in record.deal_items} == {"included_item"}


class FakeResponse:
    def __init__(self, status, content=None):
        self.status_code = status
        self._content = content

    def json(self):
        return {"choices": [{"message": {"content": self._content}}]}


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.models = []

    def post(self, url, headers, json, timeout):
        self.models.append(json["model"])
        return self.responses.pop(0)


def test_model_calls_use_free_models_and_retry(monkeypatch):
    monkeypatch.setattr(be.time, "sleep", lambda s: None)
    reply = "```json\n" + json.dumps({"deals": [deal()]}) + "\n```"
    session = FakeSession([FakeResponse(429), FakeResponse(200, reply)])
    deals, model = be.call_model("Hardee's", "text", list(MENU.values()), api_key="k", session=session,
                                 models=["paid/model", "a/one:free", "b/two:free"])
    assert session.models == ["a/one:free", "b/two:free"]  # the paid id never sent
    assert model == "b/two:free" and deals[0]["price"] == 3.99


def test_a_refused_key_stops_at_once(monkeypatch):
    monkeypatch.setattr(be.time, "sleep", lambda s: None)
    session = FakeSession([FakeResponse(401)])
    with pytest.raises(RuntimeError, match="refused the key"):
        be.call_model("Hardee's", "text", [], api_key="k", session=session, models=["a/one:free", "b/two:free"])


class SqlLog:
    """A stand-in connection: answers the brand lookup, records every query."""

    def __init__(self):
        self.queries = []

    def cursor(self):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, params=None):
        self.queries.append((" ".join(sql.split()), params))
        self._last = sql

    def fetchone(self):
        return {"id": 7} if "FROM brands" in self._last else None

    def fetchall(self):
        return []

    def commit(self):
        pass


def test_an_empty_approved_list_expires_only_this_sources_deals():
    from foodeals.db_writer import DBWriter

    writer = DBWriter.__new__(DBWriter)
    writer.con = SqlLog()
    writer.write_deals("Hardee's", [], expire_source_like=be.SOURCE_URL_LIKE)
    expiries = [(q, p) for q, p in writer.con.queries if q.startswith("UPDATE deals SET status = 'expired'")]
    assert len(expiries) == 1
    sql, params = expiries[0]
    assert "source_url LIKE %s" in sql and params == (7, "%brandeating.com%", [])


@pytest.mark.parametrize("text,expected", [
    ("December 16", "2026-12-16"),
    ("Dec. 22 and Dec. 23", "2026-12-23"),
    ("1/2", "2027-01-02"),  # just after the new year: next year's
    ("Tuesdays 3-11 PM", None),
    ("2 - 5 PM", None),
])
def test_named_dates(text, expected):
    assert be.last_named_date(text, TODAY) == expected


class Got:
    def __init__(self, status, text="", url="", data=None):
        self.status_code, self.text, self.url, self._data = status, text, url, data

    def json(self):
        return self._data


class GetSession:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.urls = []

    def get(self, url, timeout, headers):
        self.urls.append(url)
        return self.responses.pop(0)


def test_the_feed_stands_in_when_google_blocks_the_page(monkeypatch):
    monkeypatch.setattr(be.time, "sleep", lambda s: None)
    blocked = Got(429, url="https://www.google.com/sorry/index")
    feed = Got(200, data={"feed": {"entry": [{"content": {"$t": "other page"}},
                                             {"content": {"$t": '<h3 id="tacobell"></h3><div>$1 drinks</div>'}}]}})
    session = GetSession(blocked, feed)
    html = be.fetch_page(session)
    assert session.urls == [be.PAGE_URL, be.FEED_URL]
    assert be.extract_sections(html) == {"tacobell": "$1 drinks"}

    ok = GetSession(Got(200, text='<h3 id="tacobell"></h3><div>x</div>', url=be.PAGE_URL))
    assert "tacobell" in be.fetch_page(ok) and ok.urls == [be.PAGE_URL]

    with pytest.raises(RuntimeError, match="page: 429; feed: 503"):
        be.fetch_page(GetSession(blocked, Got(503)))
