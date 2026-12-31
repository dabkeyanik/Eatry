"""Deals for chains whose own sites show none, from Brand Eating's page.

Most chains' deals live only in their apps: their deals pages are either
blocked to scripts or show prices only after sign-in (checked 2026-12-30 for
14 chains, plain fetch and headless browser alike). Brand Eating keeps one
hand-written page of every big chain's current promotions,
https://www.brandeating.com/p/current-menu-promotions.html, with a section
per chain.

The sections are prose ("$5 Faves - 2 pieces of fried chicken and a biscuit,
3 tenders, or two regular sides"), so a free model on OpenRouter turns each
into structured deals, naming items only from that chain's own menu. Fixed
rules then check every deal (the quote is on the page, the price is in the
quote, every item is on the menu, the price is plausible next to the menu
price, the deal hasn't ended), and the result goes to a review file,
`data/brandeating.json`, not to the database. A person marks entries
"approved" or "rejected"; `apply` writes only approved ones, and keeps those
decisions across reruns for as long as the page still lists the deal.

What the database can price is a fixed price for named items, so that is
all this proposes: one deal per option, a single item becoming a
fixed-price deal (which also lowers that item's ranking price) and several
items a bundle. BOGO, percent-off, free-with-purchase and anything naming
items we don't carry are listed as "unsupported" and never written.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from bs4 import BeautifulSoup

from ..models import DealRecord

PAGE_URL = "https://www.brandeating.com/p/current-menu-promotions.html"
SOURCE_NAME = "brandeating.com"
SOURCE_URL_LIKE = "%brandeating.com%"
REVIEW_FILE = Path(__file__).resolve().parent / "data" / "brandeating.json"
# Blogger serves the same page in its pages feed. Google answers some
# requests from GitHub's runners with a 429 redirect to google.com/sorry
# (seen 2026-12-22 and 2026-12-31): the feed is tried when the page fails.
FEED_URL = "https://www.brandeating.com/feeds/pages/default?alt=json"
USER_AGENT = "Mozilla/5.0 (compatible; Eatry/1.0; +https://eatry-web.onrender.com/about/)"

# Our brand slug -> the page's section ids. Carl's Jr. and Hardee's share one
# section (lines are prefixed with the brand); KFC has two. McDonald's,
# Wendy's and Domino's are left out on purpose: their own sites are scraped
# daily, and two sources for one chain would expire each other's deals.
SECTIONS: dict[str, tuple[str, ...]] = {
    "arby_s": ("arbys",),
    "burger_king": ("burgerking",),
    "carl_s_jr": ("carlsjr",),
    "hardee_s": ("carlsjr",),
    "del_taco": ("deltaco",),
    "jack_in_the_box": ("jackinthebox",),
    "kfc": ("kfc",),
    "panera_bread": ("panera",),
    "popeyes": ("popeyes",),
    "sonic_drive_in": ("sonic",),
    "subway": ("subway",),
    "taco_bell": ("tacobell",),
}

# Statuses a person sets; everything else is decided by the checks below.
DECIDED = {"approved", "rejected"}

# Free models only (see the read-photo edge function): any id not ending in
# ":free" is dropped, even when set through OPENROUTER_MODELS.
DEFAULT_MODELS = [
    "particle-ai/particle-1:free",
    "nvidia/nemotron-3.5-super-vl:free",
    "google/gemma-4-31b-it:free",
    "google/gemma-4-26b-a4b-it:free",
]
STRICT_MODELS = {"particle-ai/particle-1:free", "nvidia/nemotron-3.5-super-vl:free"}

SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["deals"],
    "properties": {
        "deals": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["quote", "title", "kind", "price", "options", "requires_app",
                             "requires_loyalty", "days_or_hours", "start_date", "end_date"],
                "properties": {
                    "quote": {"type": "string"},
                    "title": {"type": "string"},
                    "kind": {"type": "string", "enum": ["price_for_items", "other"]},
                    "price": {"type": ["number", "null"]},
                    "options": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "additionalProperties": False,
                            "required": ["label", "items"],
                            "properties": {
                                "label": {"type": "string"},
                                "items": {
                                    "type": "array",
                                    "items": {
                                        "type": "object",
                                        "additionalProperties": False,
                                        "required": ["menu_name", "quantity"],
                                        "properties": {
                                            "menu_name": {"type": "string"},
                                            "quantity": {"type": "integer"},
                                        },
                                    },
                                },
                            },
                        },
                    },
                    "requires_app": {"type": "boolean"},
                    "requires_loyalty": {"type": "boolean"},
                    "days_or_hours": {"type": ["string", "null"]},
                    "start_date": {"type": ["string", "null"]},
                    "end_date": {"type": ["string", "null"]},
                },
            },
        }
    },
}


@dataclass
class MenuEntry:
    name: str
    price: float | None


# ---------------------------------------------------------------------------
# The page
# ---------------------------------------------------------------------------

def fetch_page(session) -> str:
    """The promotions page's HTML: the page itself, else the Blogger feed."""
    errors = []
    try:
        res = session.get(PAGE_URL, timeout=30, headers={"User-Agent": USER_AGENT})
        if res.status_code == 200 and "google.com/sorry" not in res.url and 'id="tacobell"' in res.text:
            return res.text
        errors.append(f"page: {res.status_code}")
    except Exception as exc:
        errors.append(f"page: {type(exc).__name__}")
    time.sleep(1.5)
    try:
        res = session.get(FEED_URL, timeout=30, headers={"User-Agent": USER_AGENT})
        if res.status_code == 200:
            for entry in (res.json().get("feed") or {}).get("entry") or []:
                content = (entry.get("content") or {}).get("$t") or ""
                if 'id="tacobell"' in content:
                    return f"<html><body>{content}</body></html>"
            errors.append("feed: no promotions page in it")
        else:
            errors.append(f"feed: {res.status_code}")
    except Exception as exc:
        errors.append(f"feed: {type(exc).__name__}")
    raise RuntimeError("could not read the promotions page (" + "; ".join(errors) + ")")


def page_updated(html: str) -> str | None:
    """'Last Updated 12/16/2026' -> '2026-12-16'."""
    m = re.search(r"Last Updated\s+(\d{1,2})/(\d{1,2})/(\d{4})", html)
    if not m:
        return None
    month, day, year = (int(x) for x in m.groups())
    return f"{year:04d}-{month:02d}-{day:02d}"


def extract_sections(html: str) -> dict[str, str]:
    """Section id -> its text. Each chain is an element with that id followed
    by a <div> of its promotions; an id that appears twice (KFC) gets both."""
    soup = BeautifulSoup(html, "html.parser")
    wanted = {sid for ids in SECTIONS.values() for sid in ids}
    out: dict[str, list[str]] = {}
    for anchor in soup.find_all(id=lambda v: v in wanted):
        content = anchor.find_next_sibling("div")
        if content is None:
            continue
        text = " ".join(content.get_text(" ", strip=True).split())
        if text:
            out.setdefault(anchor["id"], []).append(text)
    return {sid: " ".join(parts) for sid, parts in out.items()}


def brand_section(sections: dict[str, str], brand_slug: str) -> str:
    return " ".join(sections[sid] for sid in SECTIONS[brand_slug] if sid in sections)


# ---------------------------------------------------------------------------
# The model
# ---------------------------------------------------------------------------

def prompt(brand_name: str, menu: list[MenuEntry]) -> str:
    names = "\n".join(f"- {m.name}" for m in menu)
    return f"""You turn a food blog's notes on {brand_name}'s current promotions into structured deals.

Rules:
- Only deals for {brand_name}. The text may mention other chains; skip those lines.
- One entry per deal in the text. "quote" is the deal's own words copied exactly from the text.
- kind "price_for_items": a set price for named items (e.g. "$3.99 Chicken Biscuits", "2 for $5 Tender Wraps",
  "$5 Faves - 2 pieces of chicken and a biscuit, or 3 tenders"). Anything else (BOGO, percent off,
  free with a purchase, points, gift cards, "prices vary") is kind "other" with price null and no options.
- "price" is what you pay for one option as written: "2 for $5" is price 5 with quantity 2. "99-cent" is 0.99.
- "options": each way to take the deal. "or" between choices means separate options; "and"/"plus" means the
  same option. Each option lists its items with quantities.
- "menu_name" must be copied exactly from the menu list below. If an item has no clear match on the list,
  use "" for menu_name. Never guess a different item.
- A deal on a group of items ("$1.99 Sliders") is one option per menu item in that group
  ("Chicken Slider", "Roast Beef Slider", ...), each with the same price.
- A count of pieces ("3 tenders", "2 pieces of chicken") is that quantity of the menu's single-piece item
  ("Mild Tender" x3) when the menu has no item for that count.
- requires_app / requires_loyalty: true only if the text says so (app, online, rewards, members).
- days_or_hours: e.g. "Tuesdays 3-11 PM" or "December 22", else null.
- start_date / end_date: YYYY-MM-DD when the text gives them, else null. A one-day deal has both set to that day.

{brand_name} menu:
{names}"""


def call_model(brand_name: str, section: str, menu: list[MenuEntry], *, api_key: str,
               session=None, models: list[str] | None = None) -> tuple[list[dict], str]:
    """(deals, model used). Tries each free model once, then the first two again."""
    import requests

    session = session or requests
    configured = [m.strip() for m in os.environ.get("OPENROUTER_MODELS", "").split(",") if m.strip().endswith(":free")]
    models = [m for m in (models or configured or DEFAULT_MODELS) if m.endswith(":free")]
    system = prompt(brand_name, menu)
    errors: list[str] = []
    for attempt, model in enumerate([*models, *models[:2]]):
        if attempt:
            time.sleep(min(8, 2 * attempt))
        strict = model in STRICT_MODELS
        body = {
            "model": model,
            "temperature": 0,
            "provider": {"require_parameters": True},
            "response_format": (
                {"type": "json_schema", "json_schema": {"name": "deals", "strict": True, "schema": SCHEMA}}
                if strict else {"type": "json_object"}
            ),
            "messages": [
                {"role": "system", "content": system + ("" if strict else
                    "\nReply with one JSON object and nothing else, matching this JSON schema:\n"
                    + json.dumps(SCHEMA))},
                {"role": "user", "content": f"{brand_name} promotions text:\n\n{section}"},
            ],
        }
        try:
            res = session.post(
                "https://openrouter.ai/api/v1/chat/completions",
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json",
                         "HTTP-Referer": "https://eatry-web.onrender.com", "X-Title": "Eatry"},
                json=body, timeout=120,
            )
        except Exception as exc:  # network: try the next model
            errors.append(f"{model}: {type(exc).__name__}")
            continue
        if res.status_code in (401, 403):
            raise RuntimeError(f"OpenRouter refused the key ({res.status_code})")
        if res.status_code != 200:
            errors.append(f"{model}: {res.status_code}")
            continue
        try:
            content = res.json()["choices"][0]["message"]["content"]
            data = json.loads(_strip_fences(content))
            deals = data["deals"]
            if not isinstance(deals, list):
                raise ValueError("deals is not a list")
        except Exception as exc:
            errors.append(f"{model}: unreadable reply ({type(exc).__name__})")
            continue
        return deals, model
    raise RuntimeError("every free model failed: " + "; ".join(errors))


def _strip_fences(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-z]*\s*|\s*```$", "", text)
    return text


# ---------------------------------------------------------------------------
# Fixed-rule checks
# ---------------------------------------------------------------------------

def _norm(text: str) -> str:
    text = text.replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')
    return " ".join(text.lower().split())


def price_in_text(price: float, text: str) -> bool:
    t = _norm(text)
    whole = f"{price:.2f}"
    forms = {f"${whole}", f"$ {whole}"}
    if whole.endswith(".00"):
        forms |= {f"${int(price)}", f"$ {int(price)}"}
    if price < 1:
        cents = int(round(price * 100))
        forms |= {f"{cents}-cent", f"{cents} cent", f"{cents}\u00a2", f"{cents}c "}
    for form in forms:
        for m in re.finditer(re.escape(form), t):
            nxt = t[m.end():m.end() + 1]
            if not nxt.isdigit() and not (nxt == "." and t[m.end() + 1:m.end() + 2].isdigit()):
                return True
    return False


def entry_key(brand_slug: str, quote: str, price, items: list[dict]) -> str:
    parts = [brand_slug, _norm(quote), f"{price}"] + sorted(f"{i['menu_name']}x{i['quantity']}" for i in items)
    return hashlib.sha1("|".join(parts).encode("utf-8")).hexdigest()[:12]


def check_deal(raw: dict, *, brand_slug: str, brand_name: str, section: str,
               menu: dict[str, MenuEntry], today: str) -> list[dict]:
    """One model deal -> one review entry per option, each with a status
    ("proposed", "unsupported", "invalid" or "expired") and its problems."""
    quote = str(raw.get("quote") or "").strip()
    title = " ".join(str(raw.get("title") or quote).split())[:120]
    price = raw.get("price")
    price = round(float(price), 2) if isinstance(price, (int, float)) and price > 0 else None
    base = {
        "brand_slug": brand_slug,
        "brand_name": brand_name,
        "title": title,
        "quote": quote,
        "price": price,
        "requires_app": bool(raw.get("requires_app")),
        "requires_loyalty": bool(raw.get("requires_loyalty")),
        "days_or_hours": raw.get("days_or_hours") or None,
        "start_date": _date_or_none(raw.get("start_date")),
        "end_date": _date_or_none(raw.get("end_date")),
    }

    deal_problems: list[str] = []
    status = "proposed"
    if not quote or _norm(quote) not in _norm(section):
        status, deal_problems = "invalid", ["the quote is not on the page"]
    elif raw.get("kind") != "price_for_items" or price is None:
        status, deal_problems = "unsupported", ["not a set price for named items"]
    elif not price_in_text(price, quote):
        status, deal_problems = "invalid", [f"${price:.2f} is not in the quote"]
    elif base["end_date"] and base["end_date"] < today:
        status, deal_problems = "expired", [f"ended {base['end_date']}"]
    elif (last := last_named_date(base["days_or_hours"] or "", today)) and last < today:
        # "December 16", "12/22": a one-day deal the model gave no end date.
        status, deal_problems = "expired", [f"was on {last}"]

    options = [o for o in (raw.get("options") or []) if isinstance(o, dict)]
    if not options:
        options = [{"label": "", "items": []}]
        if status == "proposed":
            status, deal_problems = "unsupported", ["no items named"]

    entries = []
    for option in options:
        items = []
        problems = list(deal_problems)
        opt_status = status
        for item in option.get("items") or []:
            name = str(item.get("menu_name") or "").strip()
            qty = item.get("quantity") if isinstance(item.get("quantity"), int) and item.get("quantity") > 0 else 1
            entry = menu.get(name)
            items.append({"menu_name": name, "quantity": qty,
                          "regular_price": entry.price if entry else None})
            if entry is None and opt_status == "proposed":
                opt_status = "unsupported"
                problems.append(f"\"{name or '(unnamed item)'}\" is not on our {brand_name} menu")
        if not items and opt_status == "proposed":
            opt_status, problems = "unsupported", problems + ["no items named"]

        regular = None
        if items and all(i["regular_price"] is not None for i in items):
            regular = round(sum(i["regular_price"] * i["quantity"] for i in items), 2)
        ratio = round(price / regular, 2) if price and regular else None
        if opt_status == "proposed":
            if ratio is None:
                problems.append("no menu price to compare with")
            elif ratio > 1.0:
                problems.append(f"not cheaper than our menu price (${regular:.2f})")
            elif ratio < 0.3:
                problems.append(f"under a third of our menu price (${regular:.2f}): check")
            if base["days_or_hours"]:
                problems.append(f"only {base['days_or_hours']}: it would set the item's price every day")
            if base["requires_loyalty"]:
                problems.append("rewards members only")

        entries.append({
            **base,
            "key": entry_key(brand_slug, quote, price, items),
            "status": opt_status,
            "option_label": " ".join(str(option.get("label") or "").split())[:120],
            "items": items,
            "regular_total": regular,
            "price_vs_menu": ratio,
            "problems": problems,
        })
    return entries


_MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}


def last_named_date(text: str, today: str) -> str | None:
    """The latest calendar date named in `text` ("December 16", "Dec. 22",
    "12/22"), as YYYY-MM-DD in the year that puts it nearest `today`;
    None when it names none. Weekdays and hours ("Tuesdays 3-11 PM") are
    not dates."""
    t = text.lower()
    found: list[tuple[int, int]] = []
    for m in re.finditer(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+(\d{1,2})\b", t):
        found.append((_MONTHS[m.group(1)], int(m.group(2))))
    for m in re.finditer(r"\b(\d{1,2})/(\d{1,2})\b", t):
        found.append((int(m.group(1)), int(m.group(2))))
    ref = date.fromisoformat(today)
    dates = []
    for month, day in found:
        if not (1 <= month <= 12 and 1 <= day <= 31):
            continue
        candidates = []
        for year in (ref.year - 1, ref.year, ref.year + 1):
            try:
                candidates.append(date(year, month, day))
            except ValueError:
                pass
        if candidates:
            dates.append(min(candidates, key=lambda d: abs((d - ref).days)))
    return max(dates).isoformat() if dates else None


def _date_or_none(value) -> str | None:
    if isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value.strip()):
        return value.strip()
    return None


# ---------------------------------------------------------------------------
# The review file
# ---------------------------------------------------------------------------

def merge_decisions(new_entries: list[dict], old_file: dict | None) -> list[dict]:
    """Keep a person's approved/rejected (and note) on entries that are
    still on the page unchanged; anything new or changed starts over."""
    old = {e["key"]: e for e in (old_file or {}).get("deals", [])}
    merged = []
    for entry in new_entries:
        prev = old.get(entry["key"])
        if prev and prev.get("status") in DECIDED and entry["status"] in ("proposed", "expired"):
            if entry["status"] == "proposed":
                entry["status"] = prev["status"]
            if prev.get("review_note"):
                entry["review_note"] = prev["review_note"]
        merged.append(entry)
    order = {"proposed": 0, "approved": 1, "rejected": 2, "unsupported": 3, "expired": 4, "invalid": 5}
    merged.sort(key=lambda e: (e["brand_slug"], order.get(e["status"], 9), e["title"], e["option_label"]))
    return merged


def load_review_file(path: Path = REVIEW_FILE) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def write_review_file(data: dict, path: Path = REVIEW_FILE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


# ---------------------------------------------------------------------------
# Approved entries -> DealRecords
# ---------------------------------------------------------------------------

def approved_entries(data: dict | None, today: str) -> list[dict]:
    return [
        e for e in (data or {}).get("deals", [])
        if e.get("status") == "approved" and not (e.get("end_date") and e["end_date"] < today)
    ]


def to_deal_record(entry: dict, *, page_date: str | None) -> DealRecord:
    items = entry["items"]
    single = len(items) == 1
    title = entry["title"]
    label = entry.get("option_label") or ""
    if label and _norm(label) not in _norm(title):
        title = f"{title}: {label}"
    deal_items = [
        {
            "item_name_text": i["menu_name"],
            "item_role": "discounted_item" if single else "included_item",
            "quantity": i["quantity"],
            "match_confidence": "high",
            "notes": "Named from the chain's menu by a model, checked by rule and by a person.",
        }
        for i in items
    ]
    return DealRecord(
        chain_slug=entry["brand_slug"],
        chain_name=entry["brand_name"],
        source_name=SOURCE_NAME,
        source_url=PAGE_URL,
        title=title[:200],
        summary=entry["quote"],
        price_text=f"${entry['price']:.2f}",
        offer_text=entry["quote"],
        deal_type="fixed_price" if single else "bundle_price",
        headline_price_amount=entry["price"],
        effective_price_amount=entry["price"],
        start_at=entry.get("start_date"),
        end_at=entry.get("end_date"),
        confidence="high",  # a person approved it: auto_approved, so it shows
        requires_app=entry.get("requires_app", False),
        requires_loyalty=entry.get("requires_loyalty", False),
        limited_time=True,
        meal_deal=not single,
        participating_locations_only=True,
        deal_items=deal_items,
        raw_attributes={"review_key": entry["key"], "source_page_updated": page_date,
                        "days_or_hours": entry.get("days_or_hours")},
    )


def today_iso() -> str:
    return date.today().isoformat()
