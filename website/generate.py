"""
website/generate.py — regenerates the live-data pages under website/deals/
and website/items/ from the production database.

Run manually (see website/README.md):

    cd website && python generate.py

Not wired into CI yet. Re-run and commit whenever you want the site's
numbers to catch up to the live database.

A brand only gets a /deals/<brand>/ page if it has at least one real
(non-basket, auto_approved) evaluated deal option, and only gets an
/items/<brand>/ page if it has at least one item passing get_top_items's own
rankable filters (confirmed/estimated nutrition, has a price, is food not a
beverage, etc.) — a brand with zero of either gets nothing to show and would
just be a thin/empty page, worse for SEO than not existing. The two gates are
independent: most brands here have items but no deal coverage yet.
"""
from __future__ import annotations

import hashlib
import html
import json
import re
from pathlib import Path

import psycopg2
import psycopg2.extras

_SLUG_STRIP_RE = re.compile(r"[®™]")
_SLUG_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")


def slugify(text: str, *, max_words: int = 8) -> str:
    cleaned = _SLUG_STRIP_RE.sub("", text).lower()
    cleaned = _SLUG_NON_ALNUM_RE.sub("-", cleaned).strip("-")
    words = cleaned.split("-")
    return "-".join(words[:max_words])

ROOT = Path(__file__).resolve().parent
BACKEND_ENV = ROOT.parent / "backend" / ".env"

# No custom domain configured yet (see food_deals/WEB.md) -- this is the
# real, live Render URL. Update here (one place) if that ever changes.
SITE_URL = "https://eatry-web.onrender.com"

METRICS = [
    ("protein_per_dollar", "protein", "Protein/$", "g/$"),
    ("calories_per_dollar", "calories", "Cals/$", "cal/$"),
    ("protein_per_calorie", "lean", "Lean", "cal/g"),
    # Not an RPC metric: derived here from the two above (see lean_value()),
    # so it needs no database change. db_metric None marks that.
    (None, "leanvalue", "Lean/$", ""),
]


def lean_value(protein_per_calorie, protein_per_dollar):
    """Calories per gram of protein x dollars per gram of protein; lower is
    better. Rewards items that are both lean and cheap per gram of protein:
    dividing the lean score by price instead would rank the pricier of two
    equally lean items first. Same ordering as protein^2 / (calories x $)."""
    if not protein_per_calorie or not protein_per_dollar:
        return None
    return round(1 / (protein_per_calorie * protein_per_dollar), 2)


def rank_lean_value(rows: list[dict]) -> list[dict]:
    """Re-rank an already-fetched list by lean value, lowest first.

    Takes any complete per-metric list (every one holds the same rows) and
    returns copies with `rank` and `brand_rank` renumbered for this order;
    rows without a value are left out, as the RPC leaves out unrankable ones.
    """
    ordered = sorted(
        (dict(r, highlight_metric="leanvalue") for r in rows if r.get("leanvalue") is not None),
        key=lambda r: (r["leanvalue"], r["title"]),
    )
    per_brand: dict[str, int] = {}
    for i, row in enumerate(ordered, start=1):
        row["rank"] = i
        per_brand[row["brand_slug"]] = per_brand.get(row["brand_slug"], 0) + 1
        row["brand_rank"] = per_brand[row["brand_slug"]]
    return ordered

# db brand_slug -> clean URL slug, for every brand in the brands table (not
# just ones with a page today — see module docstring for the per-page-type
# gating). One shared mapping so a brand's URL is the same whether it's
# reached from /deals or /items.
BRAND_SLUGS = {
    "arby_s": "arbys",
    "burger_king": "burger-king",
    "carl_s_jr": "carls-jr",
    "chick_fil_a": "chick-fil-a",
    "domino_s": "dominos",
    "hardee_s": "hardees",
    "jack_in_the_box": "jack-in-the-box",
    "kfc": "kfc",
    "mcdonald_s": "mcdonalds",
    "panda_express": "panda-express",
    "panera_bread": "panera-bread",
    "popeyes": "popeyes",
    "raising_cane_s": "raising-canes",
    "sonic_drive_in": "sonic",
    "subway": "subway",
    "taco_bell": "taco-bell",
    "wendy_s": "wendys",
    "whataburger": "whataburger",
    "wingstop": "wingstop",
    "zaxby_s": "zaxbys",
    "del_taco": "del-taco",
    "el_pollo_loco": "el-pollo-loco",
    "dave_s_hot_chicken": "daves-hot-chicken",
}

# db brand_slug -> the Wikidata IDs OpenStreetMap tags its stores with
# (`brand:wikidata`, maintained by OSM's Name Suggestion Index). The walk-in
# page (/here/) looks stores up live by these IDs rather than by name, so a
# "Subway" sandwich shop is never a subway station and a "Taco Bell; KFC"
# combo store counts for both. Every brand in BRAND_SLUGS needs one.
BRAND_WIKIDATA = {
    "arby_s": ["Q630866"],
    "burger_king": ["Q177054"],
    "carl_s_jr": ["Q1043486"],
    "chick_fil_a": ["Q491516"],
    "domino_s": ["Q839466"],
    "hardee_s": ["Q1585088"],
    "jack_in_the_box": ["Q1538507"],
    "kfc": ["Q524757"],
    "mcdonald_s": ["Q38076"],
    "panda_express": ["Q1358690"],
    "panera_bread": ["Q7130852"],
    "popeyes": ["Q1330910"],
    "raising_cane_s": ["Q7285144"],
    "sonic_drive_in": ["Q7561808"],
    "subway": ["Q244457"],
    "taco_bell": ["Q752941", "Q111972226"],
    "wendy_s": ["Q550258"],
    "whataburger": ["Q376627"],
    "wingstop": ["Q8025339"],
    "zaxby_s": ["Q8067525"],
    "del_taco": ["Q1183818"],
    "el_pollo_loco": ["Q2353849"],
    "dave_s_hot_chicken": ["Q108292298"],
}

# Purely decorative, one per brand so /brands/ and the homepage's compact
# cards always have an icon instead of falling back to a blank emoji slot.
BRAND_EMOJI = {
    "arby_s": "🥪",
    "burger_king": "👑",
    "carl_s_jr": "🍔",
    "chick_fil_a": "🐔",
    "domino_s": "🍕",
    "hardee_s": "🍔",
    "jack_in_the_box": "🌮",
    "kfc": "🍗",
    "mcdonald_s": "🍔",
    "panda_express": "🥡",
    "panera_bread": "🥐",
    "popeyes": "🍗",
    "raising_cane_s": "🍗",
    "sonic_drive_in": "🍟",
    "subway": "🥖",
    "taco_bell": "🌮",
    "wendy_s": "🍔",
    "whataburger": "🍔",
    "wingstop": "🍗",
    "zaxby_s": "🍗",
    "del_taco": "🌯",
    "el_pollo_loco": "🍗",
    "dave_s_hot_chicken": "🌶️",
}


def load_database_url() -> str:
    """DATABASE_URL from the environment (CI), else backend/.env (local)."""
    import os

    if os.environ.get("DATABASE_URL"):
        return os.environ["DATABASE_URL"]
    for line in BACKEND_ENV.read_text(encoding="utf-8").splitlines():
        if line.startswith("DATABASE_URL="):
            return line.split("=", 1)[1].strip()
    raise RuntimeError(f"DATABASE_URL not found in {BACKEND_ENV}")


# Both get_top_deals and get_top_items clamp their p_top_n parameter to 50
# server-side (GREATEST(1, LEAST(p_top_n, 50)) in backend/schema.sql), so a
# single call can never return "everything" once a metric/brand scope has
# more than 50 rows. fetch_deals/fetch_items below page through p_offset
# instead of trusting one call's result to be complete.
_RPC_PAGE_SIZE = 50


def fetch_deals(cur, *, metric: str, brand_slugs: list[str] | None, limit: int | None = None) -> list[dict]:
    """Pages through get_top_deals via p_offset until a short page signals the
    end, so callers see every matching deal, not just the first 50. `limit`
    caps the total returned (still paginated to get there); None means
    "everything"."""
    results: list[dict] = []
    offset = 0
    while True:
        cur.execute(
            "SELECT get_top_deals(%s, %s, %s, %s, NULL, NULL)",
            (metric, _RPC_PAGE_SIZE, offset, brand_slugs),
        )
        page = [row["get_top_deals"] for row in cur.fetchall()]
        results.extend(page)
        if len(page) < _RPC_PAGE_SIZE or (limit is not None and len(results) >= limit):
            break
        offset += _RPC_PAGE_SIZE
    return results[:limit] if limit is not None else results


def fetch_deal_detail(cur, deal_id: str) -> dict:
    cur.execute("SELECT get_deal_detail(%s, 'protein_per_dollar')", (deal_id,))
    return cur.fetchone()["get_deal_detail"]


def fetch_deal_source(cur, deal_id: str) -> str | None:
    """Where a deal came from: third-party sources are credited on its page."""
    cur.execute("SELECT source_url FROM deals WHERE id = %s", (int(deal_id),))
    row = cur.fetchone()
    return row["source_url"] if row else None


def deal_credit(source_url: str | None) -> str:
    if source_url and "brandeating.com" in source_url:
        return ('<p class="deal-requires">Deal details via <a href="https://www.brandeating.com/p/current-menu-promotions.html" '
                'rel="nofollow noopener">Brand Eating</a>, checked by hand. Prices and participation vary by location.</p>')
    return ""


def fetch_items(cur, *, metric: str, brand_slugs: list[str] | None, limit: int | None = None) -> list[dict]:
    """Pages through get_top_items via p_offset -- see fetch_deals above for
    why a single call isn't enough once a scope exceeds 50 rows."""
    results: list[dict] = []
    offset = 0
    while True:
        cur.execute(
            "SELECT get_top_items(%s, %s, %s, %s, NULL, NULL, NULL, NULL, NULL)",
            (metric, _RPC_PAGE_SIZE, offset, brand_slugs),
        )
        page = [row["get_top_items"] for row in cur.fetchall()]
        results.extend(page)
        if len(page) < _RPC_PAGE_SIZE or (limit is not None and len(results) >= limit):
            break
        offset += _RPC_PAGE_SIZE
    return results[:limit] if limit is not None else results


def format_deal(deal: dict, metric_key: str) -> dict:
    """Flattens one get_top_deals() row into exactly what a template needs,
    with the Lean metric already converted to the app's own convention:
    calories per gram of protein, lower is better (CLAUDE.md), which is the
    reciprocal of protein_per_calorie the RPC returns. protein_per_calorie
    DESC (what p_metric='protein_per_calorie' already sorts by) is the same
    ordering as calories-per-gram ASC, so no re-sort is needed here, only
    the displayed number is inverted.
    """
    m = deal["metrics"]
    lean = (round(1 / m["protein_per_calorie"], 1) if m.get("protein_per_calorie") else None)
    return {
        "deal_id": deal["deal_id"],
        "title": deal["title"],
        "deal_url_slug": slugify(deal["title"]),
        "brand_slug": deal["brand_slug"],
        "brand_name": deal["brand_name"],
        "brand_url_slug": BRAND_SLUGS.get(deal["brand_slug"]),
        "rank": deal["ranks"]["overall"],
        "brand_rank": deal["ranks"]["brand"],
        "out_of_pocket": deal["out_of_pocket"],
        "savings": deal["savings"],
        "protein_per_dollar": m.get("protein_per_dollar"),
        "calories_per_dollar": m.get("calories_per_dollar"),
        "lean": lean,
        "leanvalue": lean_value(m.get("protein_per_calorie"), m.get("protein_per_dollar")),
        "highlight_metric": metric_key,
    }


def format_item(item: dict, metric_key: str) -> dict:
    """Flattens one get_top_items() row into exactly what a template needs.
    Same Lean-metric inversion as format_deal() above."""
    m = item["metrics"]
    lean = (round(1 / m["protein_per_calorie"], 1) if m.get("protein_per_calorie") else None)
    price_deal = item.get("price_deal") or {}
    return {
        "item_id": item["item_id"],
        "title": item["title"],
        "brand_slug": item["brand_slug"],
        "brand_name": item["brand_name"],
        "brand_url_slug": BRAND_SLUGS.get(item["brand_slug"]),
        "rank": item["ranks"]["overall"],
        "brand_rank": item["ranks"]["brand"],
        "price": item["price"],
        "regular_price": item["regular_price"],
        "price_is_deal": item["price_is_deal"],
        "price_deal_title": price_deal.get("title"),
        "price_as_of": _month_label(item.get("price_observed_at")),
        "calories": item.get("calories"),
        "protein_g": item.get("protein_g"),
        "carbs_g": item.get("carbs_g"),
        "fat_g": item.get("fat_g"),
        "category": item.get("category"),
        "item_kind": item.get("item_kind"),
        "nutrition_confidence": (item.get("nutrition") or {}).get("confidence"),
        "nutrition_source_url": (item.get("nutrition") or {}).get("source_url") or "",
        "protein_per_dollar": m.get("protein_per_dollar"),
        "calories_per_dollar": m.get("calories_per_dollar"),
        "lean": lean,
        "leanvalue": lean_value(m.get("protein_per_calorie"), m.get("protein_per_dollar")),
        "highlight_metric": metric_key,
    }


def _month_label(timestamp: str | None) -> str | None:
    """'2026-04-30T12:00:00+00:00' -> 'Apr 2026'; None stays None."""
    if not timestamp:
        return None
    from datetime import date

    year, month = (int(part) for part in str(timestamp)[:7].split("-"))
    return date(year, month, 1).strftime("%b %Y")


def esc(value) -> str:
    if value is None:
        return "&mdash;"
    return html.escape(str(value))


def money(value) -> str:
    return "&mdash;" if value is None else f"${value:,.2f}"


def metric_value(deal: dict, metric_key: str) -> str:
    value = deal.get({"protein": "protein_per_dollar", "calories": "calories_per_dollar", "lean": "lean", "leanvalue": "leanvalue"}[metric_key])
    if value is None:
        return "&mdash;"
    unit = {"protein": "g/$", "calories": "cal/$", "lean": "cal/g", "leanvalue": ""}[metric_key]
    decimals = {"calories": 0, "leanvalue": 2}.get(metric_key, 1)
    return f'{value:,.{decimals}f}<span class="unit">{unit}</span>'


def deal_row(deal: dict, metric_key: str, *, show_brand: bool) -> str:
    brand_link = (
        f'<a href="/deals/{deal["brand_url_slug"]}/">{esc(deal["brand_name"])}</a>'
        if show_brand and deal["brand_url_slug"]
        else esc(deal["brand_name"])
    )
    title_html = esc(deal["title"])
    if deal["brand_url_slug"]:
        title_html = f'<a href="/deals/{deal["brand_url_slug"]}/{deal["deal_url_slug"]}/">{title_html}</a>'
    return f"""
      <tr>
        <td class="col-rank mono">{deal["brand_rank"] if not show_brand else deal["rank"]}</td>
        <td class="col-deal">
          <p class="row-title">{title_html}</p>
          {f'<p class="row-brand">{brand_link}</p>' if show_brand else ""}
        </td>
        <td class="col-price mono">{money(deal["out_of_pocket"])}</td>
        <td class="col-save mono">{f'&minus;{money(deal["savings"])}' if deal["savings"] else "&mdash;"}</td>
        <td class="col-metric mono">{metric_value(deal, metric_key)}</td>
      </tr>"""


def render_table(deals: list[dict], metric_key: str, *, show_brand: bool) -> str:
    if not deals:
        return '<p class="empty-state">No evaluated deals for this metric right now &mdash; check back tomorrow.</p>'
    rows = "\n".join(deal_row(d, metric_key, show_brand=show_brand) for d in deals)
    return f"""
    <div class="table-wrap">
      <table class="deal-table">
        <thead>
          <tr>
            <th class="col-rank">#</th>
            <th class="col-deal">Deal</th>
            <th class="col-price">Price</th>
            <th class="col-save">Savings</th>
            <th class="col-metric">Value</th>
          </tr>
        </thead>
        <tbody>{rows}
        </tbody>
      </table>
    </div>
    <p class="empty-state filter-empty-state" hidden>No matches for that search.</p>"""


def render_metric_panels(deals_by_metric: dict[str, list[dict]], *, show_brand: bool) -> str:
    panels = []
    for db_metric, metric_key, label, unit in METRICS:
        active = "active" if metric_key == "protein" else ""
        table_html = render_table(deals_by_metric[metric_key], metric_key, show_brand=show_brand)
        panels.append(f'<div class="metric-panel {active}" data-metric="{metric_key}">{table_html}</div>')
    return "\n".join(panels)


def item_row(item: dict, metric_key: str, *, show_brand: bool) -> str:
    brand_link = (
        f'<a href="/items/{item["brand_url_slug"]}/">{esc(item["brand_name"])}</a>'
        if show_brand and item["brand_url_slug"]
        else esc(item["brand_name"])
    )
    save_cell = (
        f'&minus;{money(round(item["regular_price"] - item["price"], 2))} <span class="unit">deal</span>'
        if item["price_is_deal"] and item.get("regular_price") is not None
        else "&mdash;"
    )
    # A deal price is today's deal; a menu price is as old as its last check.
    price_as_of = (
        f'<span class="price-asof">as of <span class="nowrap">{esc(item["price_as_of"])}</span></span>'
        if item.get("price_as_of") and not item["price_is_deal"]
        else ""
    )
    return f"""
      <tr>
        <td class="col-rank mono">{item["brand_rank"] if not show_brand else item["rank"]}</td>
        <td class="col-deal">
          <p class="row-title">{item_link(item)}</p>
          {f'<p class="row-brand">{brand_link}</p>' if show_brand else ""}
        </td>
        <td class="col-price mono">{money(item["price"])}{price_as_of}</td>
        <td class="col-save mono">{save_cell}</td>
        <td class="col-metric mono">{metric_value(item, metric_key)}</td>
      </tr>"""


def render_item_table(items: list[dict], metric_key: str, *, show_brand: bool, rows_html: str = "") -> str:
    if not items and not rows_html:
        return '<p class="empty-state">No rankable items for this metric right now &mdash; check back tomorrow.</p>'
    rows = rows_html or "\n".join(item_row(i, metric_key, show_brand=show_brand) for i in items)
    return f"""
    <div class="table-wrap">
      <table class="deal-table">
        <thead>
          <tr>
            <th class="col-rank">#</th>
            <th class="col-deal">Item</th>
            <th class="col-price">Price</th>
            <th class="col-save">Deal</th>
            <th class="col-metric">Value</th>
          </tr>
        </thead>
        <tbody>{rows}
        </tbody>
      </table>
    </div>
    <p class="empty-state filter-empty-state" hidden>No matches for that search.</p>"""


def render_item_metric_panels(items_by_metric: dict[str, list[dict]], *, show_brand: bool) -> str:
    """One table for every metric, not one per metric: each row carries its
    rank under every metric (data-rank-<metric>) and all four values, and
    deals.js re-sorts in place when the toggle changes. Four copies of the
    all-items table made /items/ 800 KB (site audit, 2026-12-26). With JS
    off the protein ranking shows, as before."""
    keys = [key for _, key, _, _ in METRICS]
    rows: dict = {}
    ranks: dict[str, dict] = {key: {} for key in keys}
    for key in keys:
        for item in items_by_metric[key]:
            ranks[key][item["item_id"]] = item["rank"] if show_brand else item["brand_rank"]
            rows.setdefault(item["item_id"], item)
    if not rows:
        return ('<div class="metric-panel active" data-metric="protein">'
                + render_item_table([], "protein", show_brand=show_brand) + "</div>")
    unranked = float("inf")
    ordered = sorted(rows, key=lambda iid: ranks["protein"].get(iid, unranked))
    body = "\n".join(
        sortable_item_row(rows[iid], {key: ranks[key].get(iid) for key in keys}, show_brand=show_brand)
        for iid in ordered
    )
    table = render_item_table([], "protein", show_brand=show_brand, rows_html=body)
    return f'<div class="metric-panel active" data-metric="protein" data-sortable>{table}</div>'


def sortable_item_row(item: dict, ranks: dict[str, int | None], *, show_brand: bool) -> str:
    """item_row() with every metric's rank and value; see render_item_metric_panels."""
    attrs = " ".join(f'data-rank-{key}="{rank}"' for key, rank in ranks.items() if rank is not None)
    values = "".join(
        f'<span class="mv" data-m="{key}">{metric_value(item, key)}</span>' for key in ranks
    )
    row = item_row(item, "protein", show_brand=show_brand)
    hidden = "" if ranks.get("protein") else ' class="unranked"'
    row = row.replace("<tr>", f"<tr {attrs}{hidden}>", 1)
    row = row.replace(
        f'<td class="col-rank mono">{item["rank"] if show_brand else item["brand_rank"]}</td>',
        f'<td class="col-rank mono">{ranks.get("protein") or ""}</td>', 1)
    head, _, _ = row.rpartition('<td class="col-metric mono">')
    return f'{head}<td class="col-metric mono">{values}</td>\n      </tr>'


def render_toggle() -> str:
    buttons = "\n".join(
        f'<button type="button" data-metric="{key}" class="{"active" if key == "protein" else ""}">{label}</button>'
        for _, key, label, _ in METRICS
    )
    return f'<div class="metric-toggle" role="group" aria-label="Rank by metric">{buttons}</div>'


def render_filter_input(placeholder: str) -> str:
    """A live, client-side row filter (deals.js) for the table(s) inside the
    same page's .deals-section -- all rows are already server-rendered, so
    this only ever hides/shows what's there, no fetch, works with JS off
    (just shows every row, same as today)."""
    return (
        f'<div class="table-filter-wrap">'
        f'<input type="search" class="table-filter" data-filter-scope=".deals-section" '
        f'placeholder="{esc(placeholder)}" aria-label="{esc(placeholder)}">'
        f'</div>'
    )


def render_controls(placeholder: str) -> str:
    return f'{render_toggle()}\n{render_filter_input(placeholder)}'


def truncate(text: str, max_len: int) -> str:
    # Every caller wraps this in esc() -- a real "…" character survives
    # html.escape() untouched, whereas the "&hellip;" entity used to get
    # double-escaped into the literal text "&hellip;" on the page.
    return text if len(text) <= max_len else text[: max_len - 1].rstrip() + "…"


def stat_card(*, value: str, unit: str, label: str, caption: str, href: str) -> str:
    return f"""
        <a class="stat-card" href="{href}">
          <div class="stat-value mono">{value}<span class="unit">{unit}</span></div>
          <p class="stat-label">{esc(label)}</p>
          <p class="stat-caption">{esc(caption)}</p>
        </a>"""


METRIC_LABELS = {
    "protein": "Protein per dollar",
    "calories": "Calories per dollar",
    "lean": "Lean score",
    "leanvalue": "Lean per dollar",
}


def secondary_metrics_html(deal: dict, primary_key: str) -> str:
    """The two metrics *not* currently primary, always in protein/calories/lean
    order, so a card reads consistently regardless of which panel it's in."""
    css_class = {"protein": "amber", "calories": "amber", "lean": "neutral", "leanvalue": "neutral"}
    parts = []
    for _, key, _, _ in METRICS:
        if key == primary_key:
            continue
        parts.append(f'<span class="{css_class[key]}">{metric_value(deal, key)}</span>')
    return "".join(parts)


def homepage_featured_card(deal: dict, metric_key: str) -> str:
    emoji = BRAND_EMOJI.get(deal["brand_slug"], "")
    href = f'/deals/{deal["brand_url_slug"]}/{deal["deal_url_slug"]}/'
    return f"""
        <article class="deal-card featured">
          <a href="{href}" class="card-link-cover" aria-label="{esc(deal['title'])}"></a>
          <span class="rank-watermark mono" aria-hidden="true">1</span>
          <div>
            <p class="featured-eyebrow">#1 ranked &middot; {emoji} {esc(deal["brand_name"])}</p>
            <h3 class="featured-title">{esc(truncate(deal["title"], 48))}</h3>
          </div>
          <div class="featured-metric">
            <div class="value mono">{metric_value(deal, metric_key)}</div>
            <p class="label">{METRIC_LABELS[metric_key]}</p>
          </div>
        </article>"""


def homepage_compact_card(deal: dict, rank: int, metric_key: str) -> str:
    emoji = BRAND_EMOJI.get(deal["brand_slug"], "")
    href = f'/deals/{deal["brand_url_slug"]}/{deal["deal_url_slug"]}/'
    return f"""
        <article class="deal-card compact">
          <a href="{href}" class="card-link-cover" aria-label="{esc(deal['title'])}"></a>
          <div class="compact-top">
            <div>
              <p class="compact-rank">#{rank} &middot; {emoji} {esc(deal["brand_name"])}</p>
              <h3 class="compact-title">{esc(truncate(deal["title"], 34))}</h3>
            </div>
            <div class="compact-price">
              <div class="now mono">{money(deal["out_of_pocket"])}</div>
              {f'<div class="save mono">&minus;{money(deal["savings"])}</div>' if deal.get("savings") else ""}
            </div>
          </div>
          <div class="compact-divider"></div>
          <div class="compact-metric">
            <div class="value mono">{metric_value(deal, metric_key)}</div>
            <p class="label">{METRIC_LABELS[metric_key]}</p>
            <div class="compact-sub mono">
              {secondary_metrics_html(deal, metric_key)}
            </div>
          </div>
        </article>"""


def render_homepage(
    top_deals: dict[str, list[dict]],
    *,
    total_deals: int,
    brand_count: int,
    item_count: int,
    item_brand_count: int,
    generated_at: str,
) -> str:
    title = "Eatry — Fast Food Ranked by Value"
    description = (f"Every item at {item_brand_count} fast food chains ranked by protein per dollar, "
                   "calories per dollar and lean score, plus today's deals, so you know what to order.")

    protein_top = top_deals["protein"][0] if top_deals["protein"] else None
    calories_top = top_deals["calories"][0] if top_deals["calories"] else None
    lean_top = top_deals["lean"][0] if top_deals["lean"] else None

    stats_html = "".join(
        part
        for part in [
            stat_card(
                value=f'{protein_top["protein_per_dollar"]:.1f}', unit="g/$",
                label="Best protein per dollar", caption=protein_top["title"],
                href=f'/deals/{protein_top["brand_url_slug"]}/{protein_top["deal_url_slug"]}/',
            ) if protein_top else "",
            stat_card(
                value=f'{calories_top["calories_per_dollar"]:.0f}', unit="cal/$",
                label="Best calories per dollar", caption=calories_top["title"],
                href=f'/deals/{calories_top["brand_url_slug"]}/{calories_top["deal_url_slug"]}/',
            ) if calories_top else "",
            stat_card(
                value=f'{lean_top["lean"]:.1f}', unit="cal/g",
                label="Best lean score", caption=lean_top["title"],
                href=f'/deals/{lean_top["brand_url_slug"]}/{lean_top["deal_url_slug"]}/',
            ) if lean_top else "",
            f"""
        <a class="stat-card" href="/items/">
          <div class="stat-value mono">{item_count:,}</div>
          <p class="stat-label">Items ranked</p>
          <p class="stat-caption">Across {item_brand_count} chains</p>
        </a>""",
        ]
    )

    def metric_panel(metric_key: str) -> str:
        top4 = top_deals[metric_key][:4]
        if not top4:
            cards = '<p class="empty-state">No evaluated deals for this metric right now &mdash; check back tomorrow.</p>'
        else:
            cards = "".join(
                [homepage_featured_card(top4[0], metric_key)]
                + [homepage_compact_card(d, i, metric_key) for i, d in enumerate(top4[1:], start=2)]
            )
        active = "active" if metric_key == "protein" else ""
        return f'<div class="metric-panel {active}" data-metric="{metric_key}"><div class="deal-grid">{cards}</div></div>'

    deal_panels_html = "".join(metric_panel(key) for _, key, _, _ in METRICS)

    body = f"""
{OAUTH_FORWARD_SCRIPT}
<main id="top">
  <section class="hero">
    <div class="hero-inner">
      <div>
        <p class="hero-eyebrow">{item_count:,} items &middot; {item_brand_count} chains &middot; {total_deals} deals today</p>
        <h1>Find the best&#8209;value fast food, ranked.</h1>
        <p class="hero-sub">Protein-per-dollar. Calories-per-dollar. Lean score. We run the numbers on every item and deal so you don't have to.</p>
        <div class="hero-actions">
          <a class="btn btn-on-coral" href="/here/">I'm at a restaurant</a>
          <a class="btn btn-ghost-coral" href="/deals/">Browse deals</a>
        </div>
      </div>
      <div class="stat-grid">{stats_html}
      </div>
    </div>
  </section>

  <section class="deals-section" id="deals">
    <div class="deals-inner">
      <div class="deals-head">
        <div>
          <h2>Today's top deals</h2>
          <p>Ranked by the metric you care about</p>
        </div>
        {render_toggle()}
      </div>

      {deal_panels_html}

      <div class="view-all-row">
        <a class="link-more" href="/deals/">View all {total_deals} ranked deals &rarr;</a>
      </div>
    </div>
  </section>

  <section class="how-section" id="how">
    <div class="how-inner">
      <h2>Every number comes from the chain's own menu, not a guess.</h2>
      <div class="how-steps">
        <div class="how-step">
          <p class="how-step-index mono">01</p>
          <h3>We read the label</h3>
          <p>Calories and protein come from each chain's own published nutrition &mdash; not a generic food database.</p>
        </div>
        <div class="how-step">
          <p class="how-step-index mono">02</p>
          <h3>We track the price</h3>
          <p>Deals are checked daily. Menu prices are typical US prices, dated on every item &mdash; at a restaurant we scale them to your city.</p>
        </div>
        <div class="how-step">
          <p class="how-step-index mono">03</p>
          <h3>We rank the value</h3>
          <p>Every item gets a protein-per-dollar, calories-per-dollar, and lean score &mdash; sort by whichever one you're optimizing for.</p>
        </div>
      </div>
    </div>
  </section>

  <section class="cta-band">
    <h2>Stop guessing which combo is worth it.</h2>
    <p>Eatry ranks the whole menu, so you don't have to do the math at the counter.</p>
    <div class="cta-actions">
      <a class="btn btn-cta-primary" href="/here/">I'm at a restaurant</a>
      <a class="btn btn-cta-secondary" href="/deals/">Browse deals first</a>
    </div>
  </section>
</main>
"""
    return (
        page_head(title=title, description=description, canonical=f"{SITE_URL}/", json_ld=website_json_ld())
        + body
        + PAGE_FOOT.format(generated_at=generated_at)
    )


# ---------- structured data (JSON-LD) ----------
#
# Kept intentionally narrow: only pages with a real, specific canonical URL
# and real per-page facts get a schema block. No JSON-LD on /items/ listing
# pages -- an item has no page of its own (see README: "nothing a dedicated
# page would add"), and Product/Offer without a matching url is exactly the
# kind of low-quality structured data Google's own guidelines warn against.


def json_ld_script(data: dict) -> str:
    return f'<script type="application/ld+json">{json.dumps(data, separators=(",", ":"))}</script>'


def breadcrumb_json_ld(crumbs: list[tuple[str, str]]) -> str:
    """crumbs: [(name, absolute_or_relative_url), ...] from Home to the
    current page. A relative url is resolved against SITE_URL."""
    items = [
        {
            "@type": "ListItem",
            "position": i,
            "name": name,
            "item": url if url.startswith("http") else f"{SITE_URL}{url}",
        }
        for i, (name, url) in enumerate(crumbs, start=1)
    ]
    return json_ld_script({
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": items,
    })


def website_json_ld() -> str:
    return json_ld_script({
        "@context": "https://schema.org",
        "@type": ["WebSite", "Organization"],
        "name": "Eatry",
        "url": SITE_URL,
        "description": "Fast food deals and menu items ranked by protein-per-dollar, calories-per-dollar, and lean score.",
        "logo": f"{SITE_URL}/favicon.png",
    })


def faq_json_ld(qas: list[tuple[str, str]]) -> str:
    return json_ld_script({
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "mainEntity": [
            {
                "@type": "Question",
                "name": q,
                "acceptedAnswer": {"@type": "Answer", "text": a},
            }
            for q, a in qas
        ],
    })


def deal_json_ld(detail: dict, *, canonical: str) -> str:
    """One Product per deal, one Offer per evaluated option -- each option is
    a genuinely distinct way to take the deal (see render_deal_option), so an
    AggregateOffer across them (as opposed to listing each) would blur real
    price differences between options."""
    offers = []
    for option in detail["options"]:
        price = option.get("out_of_pocket")
        if price is None:
            continue
        offers.append({
            "@type": "Offer",
            "name": option.get("option_label") or detail["raw_title"],
            "price": f"{price:.2f}",
            "priceCurrency": "USD",
            "availability": "https://schema.org/InStock",
            "url": canonical,
            "seller": {"@type": "Organization", "name": detail["brand_name"]},
        })
    if not offers:
        return ""
    data = {
        "@context": "https://schema.org",
        "@type": "Product",
        "name": detail["raw_title"],
        "brand": {"@type": "Brand", "name": detail["brand_name"]},
        "url": canonical,
        "offers": offers[0] if len(offers) == 1 else offers,
    }
    if detail.get("summary"):
        data["description"] = detail["summary"]
    return json_ld_script(data)


PAGE_HEAD = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<meta name="description" content="{description}">
<meta name="theme-color" content="#F67754">
<link rel="canonical" href="{canonical}">

<meta property="og:type" content="website">
<meta property="og:site_name" content="Eatry">
<meta property="og:title" content="{title}">
<meta property="og:description" content="{description}">
<meta property="og:image" content="/og-image.png">
<meta property="og:url" content="{canonical}">
<meta name="twitter:card" content="summary_large_image">

<link rel="icon" type="image/png" href="/favicon.png">
<link rel="preload" href="/fonts/DMSans-Variable.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="/fonts/JetBrainsMono-Variable.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="/styles.css">
{json_ld}</head>
<body>
<header class="site-header">
  <div class="header-inner">
    <a class="wordmark" href="/">eat<span>ry</span></a>
    <ul class="main-nav">
      <li><a href="/deals/">Deals</a></li>
      <li><a href="/items/">Items</a></li>
      <li><a href="/brands/">Brands</a></li>
      <li><a href="/compare/">Compare</a></li>
      <li><a href="/about/">About</a></li>
    </ul>
    <a class="btn btn-ink" href="/here/">At a restaurant</a>
  </div>
</header>
"""


def page_head(*, title: str, description: str, canonical: str, json_ld: str = "", noindex: bool = False) -> str:
    """Wraps PAGE_HEAD.format() so every page is required to pass a real
    canonical URL -- a missing one would previously have raised a confusing
    KeyError; now it's a normal, obvious missing-argument error at the call
    site that introduced it."""
    extra = '<meta name="robots" content="noindex">\n' if noindex else ""
    return PAGE_HEAD.format(
        title=title,
        description=description,
        canonical=canonical,
        json_ld=(extra + json_ld + "\n" if json_ld else extra),
    )


PAGE_FOOT = """
<footer class="site-footer">
  <div class="footer-inner">
    <a class="wordmark" href="/">eat<span>ry</span></a>
    <ul class="footer-links">
      <li><a href="/deals/">Deals</a></li>
      <li><a href="/items/">Items</a></li>
      <li><a href="/brands/">Brands</a></li>
      <li><a href="/compare/">Compare</a></li>
      <li><a href="/best/">Best lists</a></li>
      <li><a href="/app/">The app</a></li>
      <li><a href="/about/">How it works</a></li>
      <li><a href="/built/">How it&rsquo;s built</a></li>
      <li><a href="/privacy/">Privacy</a></li>
      <li><a href="/terms/">Terms</a></li>
    </ul>
    <p class="footer-note">Nutrition from each chain's own disclosures, or a hand-checked third-party source where a chain publishes none (labelled &ldquo;estimated&rdquo;). Menu prices are typical US prices, mostly from Drive Thru Index; your store may differ. Data last refreshed {generated_at}.</p>
    <p class="stale-note" data-generated="{generated_at}" hidden></p>
  </div>
</footer>
<script src="/deals.js"></script>
</body>
</html>"""


def render_deals_index(deals_by_metric: dict[str, list[dict]], generated_at: str) -> str:
    title = "Fast Food Deals Ranked by Value | Eatry"
    description = "Every active fast food deal we can evaluate, ranked by protein per dollar, calories per dollar and lean score, with real nutrition. Checked daily."
    panels = render_metric_panels(deals_by_metric, show_brand=True)
    body = f"""
<main>
  <section class="page-hero">
    <div class="page-hero-inner">
      <p class="hero-eyebrow">Deals checked daily</p>
      <h1>Every deal we can rank, in one list.</h1>
      <p class="hero-sub">Sorted by what you actually get for your money &mdash; not what's advertised as a "deal." <a href="/items/">Browse the full menu instead? &rarr;</a></p>
      {render_controls('Search deals or brands…')}
    </div>
  </section>
  <section class="deals-section">
    <div class="deals-inner">
      {panels}
    </div>
  </section>
</main>
"""
    breadcrumb = breadcrumb_json_ld([("Home", "/"), ("Deals", "/deals/")])
    return (
        page_head(title=title, description=description, canonical=f"{SITE_URL}/deals/", json_ld=breadcrumb)
        + body
        + PAGE_FOOT.format(generated_at=generated_at)
    )


def render_brand_page(brand_name: str, url_slug: str, deals_by_metric: dict[str, list[dict]], generated_at: str) -> str:
    safe_name = html.escape(brand_name)
    title = f"{safe_name} Deals Ranked by Value | Eatry"
    description = f"Every active {safe_name} deal we can evaluate, ranked by protein-per-dollar, calories-per-dollar, and lean score."
    panels = render_metric_panels(deals_by_metric, show_brand=False)
    body = f"""
<main>
  <section class="page-hero">
    <div class="page-hero-inner">
      <p class="hero-eyebrow"><a class="breadcrumb-link" href="/deals/">Deals</a> &rsaquo; {esc(brand_name)}</p>
      <h1>{esc(brand_name)} deals, ranked.</h1>
      <p class="hero-sub">Every {esc(brand_name)} deal we can evaluate, sorted by what you actually get for your money.</p>
      {render_controls(f'Search {brand_name} deals…')}
    </div>
  </section>
  <section class="deals-section">
    <div class="deals-inner">
      {panels}
    </div>
  </section>
</main>
"""
    canonical = f"{SITE_URL}/deals/{url_slug}/"
    breadcrumb = breadcrumb_json_ld([("Home", "/"), ("Deals", "/deals/"), (brand_name, f"/deals/{url_slug}/")])
    return (
        page_head(title=title, description=description, canonical=canonical, json_ld=breadcrumb)
        + body
        + PAGE_FOOT.format(generated_at=generated_at)
    )


def render_items_index(items_by_metric: dict[str, list[dict]], generated_at: str) -> str:
    title = "Fast Food Menu Items Ranked by Protein per Dollar | Eatry"
    description = "Every menu item we can rank across every chain we cover, by protein-per-dollar, calories-per-dollar, and lean score — not just items with an active deal."
    panels = render_item_metric_panels(items_by_metric, show_brand=True)
    body = f"""
<main>
  <section class="page-hero">
    <div class="page-hero-inner">
      <p class="hero-eyebrow">{len(items_by_metric["protein"]):,} items ranked</p>
      <h1>Every item we can rank, deal or no deal.</h1>
      <p class="hero-sub">The full menu, not just what's on promotion right now. <a href="/best/">Short lists by category &rarr;</a> <a href="/deals/">Today's deals &rarr;</a></p>
      {render_controls('Search items or brands…')}
    </div>
  </section>
  <section class="deals-section">
    <div class="deals-inner">
      {panels}
    </div>
  </section>
</main>
"""
    breadcrumb = breadcrumb_json_ld([("Home", "/"), ("Items", "/items/")])
    return (
        page_head(title=title, description=description, canonical=f"{SITE_URL}/items/", json_ld=breadcrumb)
        + body
        + PAGE_FOOT.format(generated_at=generated_at)
    )


def render_item_brand_page(brand_name: str, url_slug: str, items_by_metric: dict[str, list[dict]], generated_at: str) -> str:
    safe_name = html.escape(brand_name)
    title = html.escape(page_title(f"{brand_name} Menu Ranked by Protein per Dollar", " | Eatry"))
    if "…" in title:
        title = html.escape(page_title(f"{brand_name} Menu, Ranked by Value", " | Eatry"))
    items = items_by_metric["protein"]
    if items:
        top = items[0]
        description = html.escape(meta_description(
            f"The best value at {brand_name} is the {top['title']}: {top['protein_g']:.0f}g of protein for "
            f"${top['price']:.2f}. All {len(items)} items ranked by protein per dollar, calories per dollar and lean score."))
    else:
        description = f"Every {safe_name} menu item we can rank, by protein-per-dollar, calories-per-dollar, and lean score."
    picks_html = render_brand_picks(brand_name, url_slug, items)
    panels = render_item_metric_panels(items_by_metric, show_brand=False)
    body = f"""
<main>
  <section class="page-hero">
    <div class="page-hero-inner">
      <p class="hero-eyebrow"><a class="breadcrumb-link" href="/items/">Items</a> &rsaquo; {esc(brand_name)}</p>
      <h1>{esc(brand_name)} menu, ranked.</h1>
      <p class="hero-sub">Every {esc(brand_name)} item we can rank, sorted by what you actually get for your money.</p>
      {render_controls(f'Search {brand_name} items…')}
    </div>
  </section>
  <section class="deals-section">
    <div class="deals-inner">
      {panels}
    </div>
  </section>
{picks_html}
</main>
"""
    canonical = f"{SITE_URL}/items/{url_slug}/"
    breadcrumb = breadcrumb_json_ld([("Home", "/"), ("Items", "/items/"), (brand_name, f"/items/{url_slug}/")])
    return (
        page_head(title=title, description=description, canonical=canonical, json_ld=breadcrumb)
        + body
        + PAGE_FOOT.format(generated_at=generated_at)
    )


def render_deal_option(option: dict, *, index: int, total: int) -> str:
    m = option["metrics"]
    lean = round(1 / m["protein_per_calorie"], 1) if m.get("protein_per_calorie") else None
    metrics_row = " &middot; ".join(
        part
        for part in [
            f'{m["protein_per_dollar"]:.1f} g/$ protein' if m.get("protein_per_dollar") else None,
            f'{m["calories_per_dollar"]:.0f} cal/$' if m.get("calories_per_dollar") else None,
            f"{lean:.1f} cal/g lean" if lean else None,
        ]
        if part
    )
    def item_line(item: dict) -> str:
        facts = [
            f"{item['calories']:.0f} cal" if item.get("calories") is not None else None,
            f"{item['protein_g']:.0f}g protein" if item.get("protein_g") is not None else None,
        ]
        facts_text = ", ".join(f for f in facts if f)
        suffix = f" ({facts_text})" if facts_text else ""
        return f'<li>{item["quantity"]:g}&times; {esc(item["name"])}{suffix}</li>'

    items_html = "\n".join(item_line(item) for item in option["items"])
    heading = esc(option["option_label"]) if total > 1 else "What you get"
    return f"""
        <div class="option-card">
          <div class="option-card-head">
            <h2>{heading}</h2>
            <div class="option-price">
              <span class="now mono">{money(option["out_of_pocket"])}</span>
              {f'<span class="save mono">save {money(option["savings"])}</span>' if option.get("savings") else ""}
            </div>
          </div>
          {f'<p class="option-metrics mono">{metrics_row}</p>' if metrics_row else ""}
          <ul class="option-items">{items_html}</ul>
        </div>"""


def render_deal_detail_page(detail: dict, generated_at: str, *, brand_url_slug: str, deal_url_slug: str) -> str:
    options = sorted(
        detail["options"],
        key=lambda o: o["metrics"].get("protein_per_dollar") or 0,
        reverse=True,
    )
    # title/description feed straight into <title> text and a quoted meta
    # attribute -- both need real escaping since this text is scraped deal
    # copy, not something we wrote, and could contain '&', '"', etc.
    title = html.escape(page_title(detail["raw_title"], f' | {detail["brand_name"]} | Eatry'))
    description = html.escape(meta_description(
        detail["summary"] or detail["raw_title"],
        filler=f'{detail["brand_name"]} deal, ranked by protein and calories per dollar with real nutrition.'))
    options_html = "\n".join(
        render_deal_option(o, index=i, total=len(options)) for i, o in enumerate(options)
    )
    requires = []
    if detail.get("requires_app"):
        requires.append("Redeem in the app")
    if detail.get("requires_loyalty"):
        requires.append("Requires loyalty membership")
    if detail.get("min_purchase_amount"):
        requires.append(f'Requires a ${detail["min_purchase_amount"]:g}+ purchase')
    requires_html = (
        f'<p class="deal-requires">{" &middot; ".join(requires)}</p>' if requires else ""
    )

    body = f"""
<main>
  <section class="page-hero">
    <div class="page-hero-inner">
      <p class="hero-eyebrow"><a class="breadcrumb-link" href="/deals/{brand_url_slug}/">{esc(detail["brand_name"])}</a> &rsaquo; deal</p>
      <h1>{esc(detail["raw_title"])}</h1>
      {f'<p class="hero-sub">{esc(detail["summary"])}</p>' if detail.get("summary") else ""}
    </div>
  </section>
  <section class="deals-section">
    <div class="deals-inner narrow">
      {requires_html}
      {deal_credit(detail.get("source_url"))}
      {options_html}
      <p class="detail-back"><a href="/deals/{brand_url_slug}/">&larr; All {esc(detail["brand_name"])} deals</a></p>
    </div>
  </section>
</main>
"""
    canonical = f"{SITE_URL}/deals/{brand_url_slug}/{deal_url_slug}/"
    structured = breadcrumb_json_ld([
        ("Home", "/"), ("Deals", "/deals/"),
        (detail["brand_name"], f"/deals/{brand_url_slug}/"),
        (detail["raw_title"], f"/deals/{brand_url_slug}/{deal_url_slug}/"),
    ]) + deal_json_ld(detail, canonical=canonical)
    return (
        page_head(title=title, description=description, canonical=canonical, json_ld=structured)
        + body
        + PAGE_FOOT.format(generated_at=generated_at)
    )


def render_prose_page(*, title: str, description: str, body_html: str, generated_at: str, path: str, json_ld: str = "") -> str:
    body = f"""
<main>
  <section class="prose-section">
    <div class="prose-inner">
      {body_html}
    </div>
  </section>
</main>
"""
    return (
        page_head(title=title, description=description, canonical=f"{SITE_URL}{path}", json_ld=json_ld)
        + body
        + PAGE_FOOT.format(generated_at=generated_at)
    )


def render_about(generated_at: str) -> str:
    body_html = f"""
      <h1>How the ranking works</h1>
      <p class="prose-meta">Last updated {generated_at}</p>

      <p>Eatry ranks fast-food menu items and deals by what you actually get for your money &mdash; not by what a chain calls a "deal." Every item and every deal gets scored on three numbers:</p>
      <ul>
        <li><strong>Protein per dollar</strong> &mdash; grams of protein for every dollar spent. Higher is better.</li>
        <li><strong>Calories per dollar</strong> &mdash; how much energy you're getting for the price. Higher is better if you're optimizing for volume/cost.</li>
        <li><strong>Lean score</strong> &mdash; calories per gram of protein. Lower is better: it means less of the calorie total is coming from fat and carbs relative to the protein.</li>
        <li><strong>Lean per dollar</strong> &mdash; calories per gram of protein &times; dollars per gram of protein. Lower is better: it finds protein that is both lean and cheap. (The lean score alone ignores price, and dividing it by price would rank the pricier of two equally lean items first.)</li>
      </ul>

      <h2>Where the numbers come from</h2>
      <p>Nutrition figures come from one of two places, and we label which on every item:</p>
      <ul>
        <li><strong>Confirmed</strong> &mdash; read directly from the chain's own published disclosure (their nutrition page, PDF, or the label their ordering site itself displays).</li>
        <li><strong>Estimated</strong> &mdash; a hand-verified third-party source, used only for chains that don't publish their own per-item nutrition. We check these against the chain's own displayed calorie count where one exists before trusting them.</li>
      </ul>
      <p>Active deals are checked daily. Menu prices for most chains come from <a href="https://drivethruindex.com/">Drive Thru Index</a>, which reads every restaurant's pickup prices from the chain's own ordering app each day. Each week we take the median price across several restaurants whose prices sit at that chain's national typical level, dated with the day Drive Thru Index checked them. McDonald's, Subway and Panera aren't covered there, so theirs come from a national price survey (fastfoodmenuprices.com), dated with its own last update. Dave's Hot Chicken is in neither, so its prices are read by hand from a photo of a store's menu board (Trenton, NJ). Every price is dated on its item, and your store's price can differ. A deal only gets ranked once we can tie it to a specific, priced menu item &mdash; a promo that just says "meal deals, starting at $5" with no named item stays listed but unranked, rather than us guessing.</p>

      <h2>What we don't do</h2>
      <p>We don't rank every deal a chain runs. Vague bundles, "build your own" offers, and promos with no stated price aren't structured into the ranking &mdash; we'd rather leave a number out than make one up.</p>

      <p>Standing at the counter? <a href="/here/">The walk-in page</a> finds the chain you're at, scales its prices to your city, and builds the best order for your budget &mdash; or reads the menu board from a photo.</p>

      <p>Curious about the engineering? <a href="/built/">How Eatry is built</a> covers the scrapers, the data checks and the walk-in page.</p>
"""
    faq = faq_json_ld([
        (
            "What do protein per dollar, calories per dollar, lean score, and lean per dollar mean?",
            "Protein per dollar is grams of protein for every dollar spent (higher is better). Calories per dollar is how much energy you get for the price (higher is better if you're optimizing for volume/cost). Lean score is calories per gram of protein (lower is better -- it means less of the calorie total is coming from fat and carbs relative to the protein). Lean per dollar multiplies the lean score by the price of each gram of protein (calories per gram x dollars per gram, lower is better), so it finds protein that is both lean and cheap.",
        ),
        (
            "Where does Eatry's nutrition data come from?",
            "Either a chain's own published disclosure (labeled 'confirmed'), or a hand-verified third-party source for chains that don't publish their own per-item nutrition (labeled 'estimated'). Every item is labeled with which one it is.",
        ),
        (
            "Does Eatry rank every deal a chain runs?",
            "No. Vague bundles, build-your-own offers, and promos with no stated price aren't structured into the ranking -- Eatry leaves a number out rather than guessing one.",
        ),
    ])
    return render_prose_page(
        title="How Eatry Ranks Fast Food Deals | Eatry",
        description="How Eatry's protein-per-dollar, calories-per-dollar, and lean score rankings work, and where the nutrition and price data comes from.",
        body_html=body_html,
        generated_at=generated_at,
        path="/about/",
        json_ld=faq,
    )


def render_built(generated_at: str, *, chain_count: int, item_count: int, deal_count: int) -> str:
    """/built/ -- the engineering write-up: how the data gets in, how it is
    checked, and how the walk-in page works. Stats are passed in from main()
    so they match what this run actually wrote."""
    stages = [
        ("Collect", "Python scrapers on a GitHub Actions schedule: deals daily, full menus weekly. Each chain has its own scraper against its own source (a nutrition page or PDF, an ordering-site label, prices read from the chains&rsquo; own ordering apps by Drive Thru Index, or a reviewed photo of a menu board)."),
        ("Check", "Every nutrition row passes plausibility checks before it is written. A batch that looks wrong as a whole is refused, not partly written. Every price carries the date its source last updated it."),
        ("Store", "Supabase Postgres. Ranking is done in SQL functions (<code>get_top_items</code>, <code>get_top_deals</code>), so the site and the walk-in page read the same ranking."),
        ("Publish", "A Python generator renders every page as static HTML from the database each day and commits it; Render redeploys on the push. No framework and no build step, so pages are crawlable and load fast."),
        ("Use", "The walk-in page runs in the browser: it finds the chain you are at from OpenStreetMap, scales prices to your city, and can read a menu board from a photo."),
    ]
    stage_html = "\n".join(
        f'        <li><span class="built-step">{i}</span><div><strong>{esc(name)}</strong><p>{text}</p></div></li>'
        for i, (name, text) in enumerate(stages, 1)
    )
    body_html = f"""
      <h1>How Eatry is built</h1>
      <p class="prose-meta">Engineering notes &middot; last updated {generated_at}</p>

      <p>Eatry ranks fast-food menu items by protein per dollar, calories per dollar, and how lean the protein is. The point is to be useful at the counter: open it in a restaurant and see the best order for your goal and budget. That turns out to be mostly a data-quality problem. Chains publish nutrition in a dozen formats, prices vary by store and drift every month, and a wrong number ranked first is worse than no number.</p>

      <div class="built-stats">
        <div><span>{chain_count}</span>chains</div>
        <div><span>{item_count:,}</span>ranked items</div>
        <div><span>{deal_count}</span>deals tracked</div>
        <div><span>500+</span>automated tests</div>
      </div>

      <h2>The pipeline</h2>
      <ol class="built-flow">
{stage_html}
      </ol>

      <h2>Keeping the numbers honest</h2>
      <ul>
        <li><strong>Two nutrition tiers, labelled.</strong> &ldquo;Confirmed&rdquo; figures come from the chain&rsquo;s own disclosure. &ldquo;Estimated&rdquo; figures come from a third-party database, matched name by name by a tool that proposes matches and marks each one accepted, ambiguous or unmatched. Only matches a person has reviewed are written.</li>
        <li><strong>Checks that catch whole-batch mistakes.</strong> One check found a source giving values per 100 g instead of per serving: almost nothing on a fast-food menu stays under 700 kcal per serving. Another refuses a &ldquo;sauce&rdquo; with real protein in it, which is how biscuits and gravy once got filed as a condiment.</li>
        <li><strong>Prices from the chains&rsquo; own apps.</strong> Each week, for each chain, the pipeline picks restaurants in cities priced at that chain&rsquo;s national typical level, keeps those whose own basket is within 3% of typical, and takes each item&rsquo;s median price across them. Items are matched to Eatry&rsquo;s menu through a reviewed file, and a price that jumps more than 1.8&times; from the last one is held back as a likely mismatch.</li>
        <li><strong>Prices dated by their source.</strong> A price shows the month its source last updated it, not the day we scraped it. A footer banner appears on every page if the daily rebuild stops.</li>
        <li><strong>Leave it out rather than guess.</strong> A deal is ranked only once it can be tied to named, priced menu items. Taco Bell&rsquo;s current deals are &ldquo;build your own&rdquo; boxes with no fixed contents, so they are listed but not ranked.</li>
        <li><strong>Menus that shrink.</strong> A weekly scrape retires items its source no longer lists, but only if the page still has at least 20 priced items. A page that comes back half-empty does not wipe out a menu.</li>
      </ul>

      <h2>The walk-in page</h2>
      <ul>
        <li><strong>Finding the store.</strong> From your location or a ZIP code, it runs a spatial SQL query against OpenStreetMap (through Geofabrik&rsquo;s read-only Postpass API). Chains are matched by Wikidata brand ID, not by name. The same query flags stores inside an airport, where prices are higher and national deals usually don&rsquo;t apply.</li>
        <li><strong>Local prices.</strong> Menu prices are national typical prices. Drive Thru Index publishes, per city and per chain, how prices there compare to that chain&rsquo;s national typical price. The page scales prices by it and credits the source next to each adjusted price. If you correct a price, that store remembers it on your device.</li>
        <li><strong>Reading a menu board.</strong> Upload a photo and a Supabase Edge Function sends it to a vision model on OpenRouter, asking for structured JSON in a fixed schema. It uses free models only, tried in order: the ones that support strict JSON-schema output first, then ones whose output is validated after the fact. The photo is not stored. Back in the browser, each line is matched to the chain&rsquo;s known menu and its arithmetic is checked before anything is ranked.</li>
        <li><strong>Best order for a budget.</strong> Given a goal and a dollar amount, it builds an order item by item, each time adding the best remaining value that still fits. A deal&rsquo;s price is used once, the way a register rings it up, and breakfast is never mixed with the main menu.</li>
      </ul>

      <h2>The app</h2>
      <ul>
        <li><strong>Flutter, for web and Android.</strong> <a href="/app/">The app</a> ranks the same menus through the same SQL functions, and has the walk-in screen too: finding the store, local prices, the best order for a budget, and reading a menu board or receipt photo. <a href="/app/here">/app/here</a> opens it.</li>
        <li><strong>One set of rules, written twice, checked once.</strong> The walk-in and photo rules are JavaScript on this site and Dart in the app. A script runs the site&rsquo;s JavaScript on about 85 cases and saves the answers; the Python suite checks the site still gives them, and the app&rsquo;s test suite checks the Dart port does. Neither side can change a rule without the other noticing.</li>
        <li><strong>Built without Flutter installed.</strong> Every change to the app is analyzed, tested and built on GitHub&rsquo;s runners before it reaches the main branch, and each build also produces an installable Android APK.</li>
      </ul>

      <h2>Running it unattended</h2>
      <ul>
        <li>Each data source records every run. A freshness check marks a source BROKEN when its last run failed, or SILENT when it has stopped reporting, and fails the scheduled job.</li>
        <li>A failed scheduled run opens a GitHub issue, which emails the owner. The next successful run closes it.</li>
        <li>Database migrations are applied one file at a time through a manual workflow, never in bulk.</li>
        <li>The test suite runs on every push. It covers each scraper against saved pages, the nutrition checks, the matching rules, and the site generator.</li>
      </ul>

      <h2>Stack</h2>
      <p>Python (scrapers, nutrition pipeline, site generator) &middot; PostgreSQL on Supabase (ranking in SQL functions) &middot; Supabase Edge Functions in TypeScript &middot; vanilla JavaScript on the walk-in page &middot; Flutter (Dart) for the app &middot; GitHub Actions for scheduling, CI and alerts &middot; Render for hosting &middot; OpenStreetMap, Drive Thru Index and OpenRouter as outside services.</p>

      <p>The code is on GitHub: <a href="https://github.com/dabkeyanik/Eatry">dabkeyanik/Eatry</a>. For what the rankings mean, see <a href="/about/">how the ranking works</a>. To try it, open <a href="/here/">the walk-in page</a> or <a href="/app/">the app</a>.</p>
"""
    return render_prose_page(
        title="How Eatry Is Built | Eatry",
        description="The engineering behind Eatry: scheduled scrapers, nutrition checks, SQL ranking, a static site, and a walk-in page that reads menu boards.",
        body_html=body_html,
        generated_at=generated_at,
        path="/built/",
    )


def render_privacy(generated_at: str) -> str:
    body_html = f"""
      <h1>Privacy Policy</h1>
      <p class="prose-meta">Last updated {generated_at}</p>

      <p>Eatry ranks publicly available fast-food menu and price data. This page covers what we collect from you directly.</p>

      <h2>Account information</h2>
      <p>If you create an Eatry account, we store the email address and authentication details needed to sign you in, or the information Google provides if you sign in that way. We use this only to run your account &mdash; not for anything else.</p>

      <h2>Location</h2>
      <p>The app can use your device or browser location to find nearby restaurants. Location is used for that request and is not required to browse rankings &mdash; you can use Eatry without granting it.</p>
      <p>On the <a href="/here/">walk-in page</a>, your browser sends your location (or the ZIP code you type) straight to third-party map services to find nearby restaurants: <a href="https://postpass.geofabrik.de/">Geofabrik&rsquo;s Postpass</a> for restaurant locations, and <a href="https://www.zippopotam.us/">Zippopotam.us</a> or <a href="https://nominatim.org/">Nominatim</a> to turn a ZIP code into a map position. Eatry doesn&rsquo;t store it. Those services see the request like any website you visit, under their own privacy policies. Your goal, budget, last ZIP code, any price corrections you enter and the last menu you viewed are saved only in your own browser. The app&rsquo;s walk-in screen works the same way and keeps those settings on your device.</p>

      <h2>Menu and receipt photos</h2>
      <p>A photo you take of a menu board or receipt is sent to an AI model on <a href="https://openrouter.ai/">OpenRouter</a> to read its items and prices, and is not stored. To limit use, we count photo requests by a one-way hash of your IP address. If you choose to save the prices for the store, we store the items, prices, the store, the date and a random ID made on your device (so two phones agreeing on a price can be told apart), nothing else.</p>

      <h2>What we don't do</h2>
      <ul>
        <li>We don't sell your personal information.</li>
        <li>We don't share your account data with advertisers.</li>
      </ul>

      <h2>Questions</h2>
      <p>This is a small, independently-run project. If you have questions about your data, reach out through the app.</p>

      <p class="prose-meta">This page is a plain-language summary, not a substitute for legal advice specific to your jurisdiction.</p>
"""
    return render_prose_page(
        title="Privacy Policy | Eatry",
        description="What Eatry collects, why, and what we don't do with it: location for nearby stores, menu photos read and not kept, and we never sell your data.",
        body_html=body_html,
        generated_at=generated_at,
        path="/privacy/",
    )


def render_terms(generated_at: str) -> str:
    body_html = f"""
      <h1>Terms of Service</h1>
      <p class="prose-meta">Last updated {generated_at}</p>

      <p>By using Eatry &mdash; this site or the app &mdash; you agree to these terms.</p>

      <h2>What Eatry is</h2>
      <p>Eatry ranks fast-food menu items and deals using nutrition and price data we source from chains' own published disclosures and, where a chain doesn't publish its own, a hand-verified third-party source. We do our best to keep this accurate and current, but menus, prices, and deals change, and we can't guarantee a number here matches what you're charged at the counter. Always confirm price and availability with the restaurant.</p>

      <h2>Acceptable use</h2>
      <p>Don't use Eatry to scrape, resell, or republish our ranked data at scale without permission, and don't use the service in a way that disrupts it for other people.</p>

      <h2>No warranty</h2>
      <p>Eatry is provided as-is, without warranty of any kind. We're not liable for decisions made based on rankings shown here.</p>

      <h2>Changes</h2>
      <p>We may update these terms as the product changes. Continued use after an update means you accept the new terms.</p>

      <p class="prose-meta">This is standard boilerplate for a small independent project, not a substitute for legal advice specific to your situation.</p>
"""
    return render_prose_page(
        title="Terms of Service | Eatry",
        description="The terms for using Eatry's website and app: rankings are estimates from published nutrition and national prices, and your store's prices may differ.",
        body_html=body_html,
        generated_at=generated_at,
        path="/terms/",
    )


def brand_card(b: dict) -> str:
    top = b.get("top_item")
    if top:
        stat_html = f"""
          <p class="brand-card-stat mono">{top["protein_per_dollar"]:.1f}<span class="unit">g/$</span></p>
          <p class="brand-card-stat-label">Best value: {esc(truncate(top["title"], 30))}</p>"""
    else:
        stat_html = '<p class="brand-card-stat-empty">No rankable items yet</p>'

    links = []
    if b["item_count"]:
        plural = "" if b["item_count"] == 1 else "s"
        links.append(f'<a class="brand-card-link" href="/items/{b["url_slug"]}/">{b["item_count"]} item{plural} ranked &rarr;</a>')
    if b["deal_count"]:
        plural = "" if b["deal_count"] == 1 else "s"
        links.append(f'<a class="brand-card-link" href="/deals/{b["url_slug"]}/">{b["deal_count"]} active deal{plural} &rarr;</a>')

    return f"""
        <article class="brand-card">
          <div class="brand-card-head">
            <span class="brand-card-emoji" aria-hidden="true">{b["emoji"] or "🍽️"}</span>
            <h2>{esc(b["name"])}</h2>
          </div>
          {stat_html}
          <div class="brand-card-links">{"".join(links)}</div>
        </article>"""


def render_brands_index(brands: list[dict], generated_at: str) -> str:
    title = "Every Fast Food Chain We Rank | Eatry"
    description = f"Browse all {len(brands)} chains Eatry ranks by protein-per-dollar, calories-per-dollar, and lean score, and see every item and deal we can evaluate for each."
    cards_html = "".join(brand_card(b) for b in brands)
    body = f"""
<main>
  <section class="page-hero">
    <div class="page-hero-inner">
      <p class="hero-eyebrow">{len(brands)} chains covered</p>
      <h1>Every chain we rank, in one place.</h1>
      <p class="hero-sub">Browse by brand to see every item and deal we can evaluate. <a href="/compare/">Or compare their best items head to head &rarr;</a></p>
    </div>
  </section>
  <section class="deals-section">
    <div class="deals-inner">
      <div class="brand-grid">{cards_html}</div>
    </div>
  </section>
</main>
"""
    breadcrumb = breadcrumb_json_ld([("Home", "/"), ("Brands", "/brands/")])
    return (
        page_head(title=title, description=description, canonical=f"{SITE_URL}/brands/", json_ld=breadcrumb)
        + body
        + PAGE_FOOT.format(generated_at=generated_at)
    )


def render_compare_page(compare_by_metric: dict[str, list[dict]], generated_at: str,
                        vs_pages: list[tuple[str, str, str]] = ()) -> str:
    vs_links = ('<p class="hero-sub vs-inline">Head to head: '
                + " &middot; ".join(f'<a href="{path}">{esc(label)}</a>' for path, label, _ in vs_pages)
                + "</p>") if vs_pages else ""
    title = "Compare Fast Food Chains by Value | Eatry"
    description = "Every chain's single best-value item, head to head, ranked by protein-per-dollar, calories-per-dollar, and lean score."
    panels = render_item_metric_panels(compare_by_metric, show_brand=True)
    body = f"""
<main>
  <section class="page-hero">
    <div class="page-hero-inner">
      <p class="hero-eyebrow">One item per chain</p>
      <h1>Which chain actually wins?</h1>
      <p class="hero-sub">Each chain's single best-value item, ranked head to head. <a href="/items/">See every item instead? &rarr;</a></p>
      {vs_links}
      {render_controls('Search chains…')}
    </div>
  </section>
  <section class="deals-section">
    <div class="deals-inner">
      {panels}
    </div>
  </section>
</main>
"""
    breadcrumb = breadcrumb_json_ld([("Home", "/"), ("Compare", "/compare/")])
    return (
        page_head(title=title, description=description, canonical=f"{SITE_URL}/compare/", json_ld=breadcrumb)
        + body
        + PAGE_FOOT.format(generated_at=generated_at)
    )


def render_here(brands: list[dict], generated_at: str) -> str:
    """/here/ -- the walk-in page. The page itself is a shell; here.js finds
    the restaurant and ranks its menu live, so it is never a day stale. The
    chain list is embedded so the picker works with no network at all."""
    title = "What to Order Here | Eatry"
    description = ("Standing in a fast-food restaurant? Eatry finds which one and builds "
                   "the most protein or calories your budget buys there.")
    brands_json = json.dumps(
        [
            {"slug": b["db_slug"], "name": b["name"], "url_slug": b["url_slug"],
             "qids": BRAND_WIKIDATA.get(b["db_slug"], [])}
            for b in brands
        ],
        separators=(",", ":"),
    ).replace("</", "<\\/")
    extra_head = (
        '<link rel="manifest" href="/here/manifest.webmanifest">\n'
        '<link rel="apple-touch-icon" href="/here/icon-192.png">\n'
        '<meta name="apple-mobile-web-app-capable" content="yes">\n'
        '<meta name="apple-mobile-web-app-title" content="Eatry">'
    )
    body = f"""
<main class="here-main">
  <div id="here-app" class="here-app" tabindex="-1" aria-live="polite">
    <h1 class="visually-hidden">What to order at the restaurant you're in</h1>
    <div class="here-loading" role="status"><span class="here-spinner"></span>Loading&hellip;</div>
  </div>
  <noscript><p class="here-note">This page needs JavaScript to find where you are. <a href="/items/">Browse every chain's ranked menu instead.</a></p></noscript>
</main>
<script type="application/json" id="here-brands">{brands_json}</script>
<script src="{versioned('/photo.js')}" defer></script>
<script src="{versioned('/here.js')}" defer></script>
"""
    return (
        page_head(title=title, description=description, canonical=f"{SITE_URL}/here/", json_ld=extra_head)
        + body
        + PAGE_FOOT.format(generated_at=generated_at)
    )


def render_404(generated_at: str) -> str:
    title = "Page Not Found | Eatry"
    description = "This page doesn't exist. Browse every fast food item, deal and chain Eatry ranks by protein and calories per dollar instead."
    body = """
<main>
  <section class="prose-section">
    <div class="prose-inner">
      <h1>404 &mdash; nothing ranked here.</h1>
      <p>That page doesn't exist, or it moved. Try one of these instead:</p>
      <p>
        <a href="/deals/">Browse deals</a> &middot;
        <a href="/items/">Browse items</a> &middot;
        <a href="/brands/">All chains</a>
      </p>
    </div>
  </section>
</main>
"""
    return (
        page_head(title=title, description=description, canonical=f"{SITE_URL}/", noindex=True)
        + body
        + PAGE_FOOT.format(generated_at=generated_at)
    )


# Inline (not deferred) and placed first in <body> on the homepage only --
# see api_service.dart's _googleCallbackUrl comment for why Google OAuth
# lands here instead of directly on /app/. Runs synchronously before the
# rest of the homepage renders, so a real OAuth callback never gets far
# enough to show the marketing content behind it.
OAUTH_FORWARD_SCRIPT = """<script>
(function () {
  // supabase_flutter defaults to PKCE, which appends "?code=...&state=..."
  // to the query string (GoTrue's own _isAuthCallbackDeeplink check). The
  // implicit-flow "#access_token=..." hash is also handled in case that
  // default ever changes; error_description covers a failed/denied consent.
  var isAuthCallback = /[?&]code=/.test(location.search) ||
    /access_token=|error_description=/.test(location.hash);
  if (isAuthCallback) {
    location.replace('/app/' + location.search + location.hash);
  }
})();
</script>"""


DEALS_JS = """// Client-side metric toggle. Every metric's table is already
// present in the page HTML (see generate.py) so a crawler sees every
// number regardless of JS -- this only controls which one is *visible*.
document.querySelectorAll('.metric-toggle').forEach(function (toggle) {
  toggle.addEventListener('click', function (event) {
    var button = event.target.closest('button[data-metric]');
    if (!button) return;
    var metric = button.dataset.metric;
    toggle.querySelectorAll('button').forEach(function (b) {
      b.classList.toggle('active', b === button);
    });
    document.querySelectorAll('.metric-panel').forEach(function (panel) {
      if (panel.hasAttribute('data-sortable')) sortPanel(panel, metric);
      else panel.classList.toggle('active', panel.dataset.metric === metric);
    });
  });
});

// A data-sortable panel is one table for every metric: each row has its
// rank under each one (data-rank-<metric>) and all four values, of which
// CSS shows the panel's current metric. Re-order rows by that rank; a row
// with no rank under it (no value) is hidden.
function sortPanel(panel, metric) {
  panel.dataset.metric = metric;
  var attr = 'data-rank-' + metric;
  var body = panel.querySelector('tbody');
  var rows = Array.prototype.slice.call(body.rows);
  rows.sort(function (a, b) {
    var ra = a.hasAttribute(attr) ? Number(a.getAttribute(attr)) : Infinity;
    var rb = b.hasAttribute(attr) ? Number(b.getAttribute(attr)) : Infinity;
    return ra - rb;
  });
  rows.forEach(function (row) {
    var ranked = row.hasAttribute(attr);
    row.classList.toggle('unranked', !ranked);
    row.cells[0].textContent = ranked ? row.getAttribute(attr) : '';
    body.appendChild(row);
  });
}

// Client-side row filter. Every row is already server-rendered (see
// render_filter_input() in generate.py) -- this only hides non-matching
// rows by text content. Applied to every metric panel in scope at once
// (not just the currently-visible one) so the filter stays in effect when
// the metric toggle above is switched, with no need to re-run it there.
document.querySelectorAll('.table-filter').forEach(function (input) {
  var scope = document.querySelector(input.dataset.filterScope);
  if (!scope) return;
  input.addEventListener('input', function () {
    var query = input.value.trim().toLowerCase();
    scope.querySelectorAll('.metric-panel').forEach(function (panel) {
      var visible = 0;
      panel.querySelectorAll('tbody tr').forEach(function (row) {
        var match = !query || row.textContent.toLowerCase().indexOf(query) !== -1;
        row.style.display = match ? '' : 'none';
        if (match) visible++;
      });
      var notice = panel.querySelector('.filter-empty-state');
      if (notice) notice.hidden = !(query && visible === 0);
    });
  });
});
"""

# ---------- one page per item, "best of" lists, head-to-head pages ----------
#
# Search traffic for fast food is specific: "big mac protein", "cheapest
# high protein fast food", "mcdonalds vs wendys". The chain tables answer
# none of those on a page of their own, so these pages do -- every one built
# from the same get_top_items() rows the tables use, nothing extra fetched.

# item_id -> "/items/<brand>/<item>/", filled by main() before any table is
# rendered so every table row can link to its item's page.
ITEM_URLS: dict[str, str] = {}


def assign_item_urls(items: list[dict]) -> dict[str, str]:
    """A stable path per item: the brand's folder plus the slugged title.
    Two items of one brand with the same slug (rare: a renamed duplicate)
    keep the lower id on the plain slug and give the other its id."""
    urls: dict[str, str] = {}
    taken: set[str] = set()
    for item in sorted(items, key=lambda i: int(i["item_id"])):
        brand = item.get("brand_url_slug")
        if not brand:
            continue
        slug = slugify(item["title"]) or f"item-{item['item_id']}"
        path = f"/items/{brand}/{slug}/"
        if path in taken:
            path = f"/items/{brand}/{slug}-{item['item_id']}/"
        taken.add(path)
        urls[item["item_id"]] = path
    return urls


def item_link(item: dict) -> str:
    url = ITEM_URLS.get(item["item_id"])
    return f'<a href="{url}">{esc(item["title"])}</a>' if url else esc(item["title"])


def grams(value) -> str:
    return "&mdash;" if value is None else f'{value:,.0f}<span class="unit">g</span>'


def whole(value) -> str:
    return "&mdash;" if value is None else f"{value:,.0f}"


CHICKEN_CHAINS = {"chick_fil_a", "popeyes", "kfc", "raising_cane_s", "zaxby_s", "wingstop",
                  "dave_s_hot_chicken", "el_pollo_loco"}


def item_group(item: dict) -> str | None:
    """burgers / chicken / breakfast / mexican, or None for sides, desserts
    and anything the chains' own category names don't place. Categories are
    each chain's own words ("Burgers & Chicken", "Chicken & Fish"), so this
    reads them loosely; a chicken chain's entrees count as chicken."""
    cat = (item.get("category") or "").lower()
    kind = item.get("item_kind")
    if kind == "breakfast" or "breakfast" in cat:
        return "breakfast"
    if kind in ("side", "dessert", "snack") or any(
            w in cat for w in ("side", "dessert", "sweet", "shake", "fries", "appetizer", "kids")):
        return None
    if "burger" in cat and "chicken" not in cat:
        return "burgers"
    if any(w in cat for w in ("chicken", "nugget", "wing", "strip", "tender")):
        return "chicken"
    if item.get("brand_slug") in CHICKEN_CHAINS and kind in ("entree", "combo"):
        return "chicken"
    if any(w in cat for w in ("burrito", "taco", "quesadilla", "crunchwrap", "nacho", "tostada")):
        return "mexican"
    return None


def _pick(items, *, key, desc, where=lambda i: True):
    pool = [i for i in items if where(i) and i.get(key) is not None]
    return sorted(pool, key=lambda i: (-i[key] if desc else i[key], i["title"]))


# (key, column label, formatter, sort field, descending)
VALUE_COLUMNS = {
    "protein": ("Protein/$", lambda i: metric_value(i, "protein"), "protein_per_dollar", True),
    "calories": ("Cals/$", lambda i: metric_value(i, "calories"), "calories_per_dollar", True),
    "lean": ("Cal per g", lambda i: metric_value(i, "lean"), "lean", False),
    "grams": ("Protein", lambda i: grams(i.get("protein_g")), "protein_g", True),
}


def ranked_list_table(items: list[dict], value_key: str, *, show_brand: bool = True) -> str:
    """A short ranked table: item (linked to its page), price, protein,
    calories and the list's own measure. Shows protein and calories as
    their own columns because these lists are read, not sorted."""
    label, fmt, _, _ = VALUE_COLUMNS[value_key]
    extra_protein = value_key != "grams"
    rows = []
    for n, item in enumerate(items, start=1):
        brand = (f'<p class="row-brand"><a href="/items/{item["brand_url_slug"]}/">{esc(item["brand_name"])}</a></p>'
                 if show_brand and item.get("brand_url_slug") else "")
        deal = ' <span class="price-asof">deal</span>' if item.get("price_is_deal") else ""
        rows.append(f"""
      <tr>
        <td class="col-rank mono">{n}</td>
        <td class="col-deal"><p class="row-title">{item_link(item)}</p>{brand}</td>
        <td class="col-price mono">{money(item["price"])}{deal}</td>
        {f'<td class="col-price col-wide mono">{grams(item.get("protein_g"))}</td>' if extra_protein else ""}
        <td class="col-price col-wide mono">{whole(item.get("calories"))}</td>
        <td class="col-metric mono">{fmt(item)}</td>
      </tr>""")
    protein_head = '<th class="col-price col-wide">Protein</th>' if extra_protein else ""
    return f"""
    <div class="table-wrap">
      <table class="deal-table">
        <thead>
          <tr>
            <th class="col-rank">#</th>
            <th class="col-deal">Item</th>
            <th class="col-price">Price</th>
            {protein_head}
            <th class="col-price col-wide">Cal</th>
            <th class="col-metric">{label}</th>
          </tr>
        </thead>
        <tbody>{"".join(rows)}
        </tbody>
      </table>
    </div>"""


def item_list_json_ld(items: list[dict], *, name: str) -> str:
    return json_ld_script({
        "@context": "https://schema.org",
        "@type": "ItemList",
        "name": name,
        "itemListElement": [
            {"@type": "ListItem", "position": n, "name": f'{i["title"]} ({i["brand_name"]})',
             "url": f"{SITE_URL}{ITEM_URLS[i['item_id']]}"}
            for n, i in enumerate(items, start=1) if i["item_id"] in ITEM_URLS
        ],
    })


def month_label(generated_at: str) -> str:
    return _month_label(generated_at) or ""


def standard_page(*, title: str, description: str, path: str, json_ld: str, hero: str, body: str,
                  generated_at: str, narrow: bool = True) -> str:
    return (
        page_head(title=html.escape(title), description=html.escape(description),
                  canonical=f"{SITE_URL}{path}", json_ld=json_ld)
        + f"""
<main>
  <section class="page-hero">
    <div class="page-hero-inner{' narrow' if narrow else ''}">
      {hero}
    </div>
  </section>
  <section class="deals-section">
    <div class="deals-inner{' narrow' if narrow else ''} seo-body">
      {body}
    </div>
  </section>
</main>
"""
        + PAGE_FOOT.format(generated_at=generated_at)
    )


# ---- /best/<list>/ ----

# slug, <title>, h1, what the list is, value column, filter, sort field, descending, minimum to publish
BEST_LISTS = [
    dict(slug="protein-per-dollar", title="Most Protein per Dollar at Fast Food Chains",
         h1="The most protein per dollar in fast food",
         blurb="Every item we rank, across every chain, by grams of protein for each dollar you pay.",
         value="protein", where=lambda i: True),
    dict(slug="cheap-high-protein", title="Cheap High-Protein Fast Food: 20g+ Protein Under $5",
         h1="Cheap high-protein fast food: 20g or more, under $5",
         blurb="Items with at least 20 grams of protein that cost $5 or less, best protein per dollar first.",
         value="protein", where=lambda i: (i.get("protein_g") or 0) >= 20 and (i.get("price") or 99) <= 5),
    dict(slug="high-protein", title="Highest-Protein Fast Food Items, With Prices",
         h1="The highest-protein fast food items",
         blurb="The most grams of protein in a single menu item, with what each costs.",
         value="grams", where=lambda i: True),
    dict(slug="lean-protein", title="Leanest High-Protein Fast Food: Fewest Calories per Gram",
         h1="The leanest high-protein fast food",
         blurb="Items with at least 20 grams of protein, ranked by calories per gram of protein. Lower is leaner.",
         value="lean", where=lambda i: (i.get("protein_g") or 0) >= 20),
    dict(slug="calories-per-dollar", title="Most Calories per Dollar at Fast Food Chains",
         h1="The most calories per dollar in fast food",
         blurb="The cheapest way to fill up: calories for each dollar you pay, across every chain.",
         value="calories", where=lambda i: True),
    dict(slug="burgers", title="Best Value Fast Food Burgers, Ranked by Protein per Dollar",
         h1="The best-value fast food burgers",
         blurb="Every burger we rank, across every chain, by grams of protein per dollar.",
         value="protein", where=lambda i: item_group(i) == "burgers"),
    dict(slug="chicken", title="Best Value Fast Food Chicken, Ranked by Protein per Dollar",
         h1="The best-value fast food chicken",
         blurb="Chicken sandwiches, tenders, nuggets and wings across every chain, by grams of protein per dollar.",
         value="protein", where=lambda i: item_group(i) == "chicken"),
    dict(slug="breakfast", title="Best Value Fast Food Breakfast, Ranked by Protein per Dollar",
         h1="The best-value fast food breakfast",
         blurb="Breakfast sandwiches, burritos and platters across every chain, by grams of protein per dollar.",
         value="protein", where=lambda i: item_group(i) == "breakfast"),
    dict(slug="tacos-and-burritos", title="Best Value Tacos & Burritos, Ranked by Protein per Dollar",
         h1="The best-value fast food tacos and burritos",
         blurb="Tacos, burritos, quesadillas and nachos across every chain, by grams of protein per dollar.",
         value="protein", where=lambda i: item_group(i) == "mexican"),
]
BEST_LIST_SIZE = 25
BEST_LIST_MINIMUM = 8  # fewer qualifying items than this and the page would be thin: skip it


def best_list_rows(spec: dict, items: list[dict]) -> list[dict]:
    _, _, field, desc = VALUE_COLUMNS[spec["value"]]
    return _pick(items, key=field, desc=desc, where=spec["where"])


def lead_sentence(item: dict, value_key: str) -> str:
    name = f'{esc(item["title"])} at {esc(item["brand_name"])}'
    if value_key == "protein":
        return (f'{name} leads with {item["protein_per_dollar"]:.1f} g of protein per dollar '
                f'({item["protein_g"]:.0f} g for {money(item["price"])}).')
    if value_key == "calories":
        return (f'{name} leads with {item["calories_per_dollar"]:,.0f} calories per dollar '
                f'({item["calories"]:,.0f} calories for {money(item["price"])}).')
    if value_key == "lean":
        return (f'{name} leads with {item["lean"]:.1f} calories per gram of protein '
                f'({item["protein_g"]:.0f} g of protein in {item["calories"]:,.0f} calories).')
    return f'{name} leads with {item["protein_g"]:.0f} g of protein for {money(item["price"])}.'


def render_best_page(spec: dict, rows: list[dict], *, chain_count: int, generated_at: str,
                     others: list[dict]) -> str:
    path = f"/best/{spec['slug']}/"
    top = rows[:BEST_LIST_SIZE]
    _, _, field, desc = VALUE_COLUMNS[spec["value"]]
    per_chain: dict[str, dict] = {}
    for item in rows:  # rows are already best-first
        per_chain.setdefault(item["brand_slug"], item)
    chain_rows = list(per_chain.values())
    month = month_label(generated_at)
    hero = f"""<p class="hero-eyebrow"><a class="breadcrumb-link" href="/best/">Best lists</a> &rsaquo; {esc(month)}</p>
      <h1>{esc(spec["h1"])}</h1>
      <p class="hero-sub">{esc(spec["blurb"])} {lead_sentence(top[0], spec["value"])}</p>"""
    other_links = " &middot; ".join(f'<a href="/best/{o["slug"]}/">{esc(o["h1"][0].upper() + o["h1"][1:])}</a>'
                                    for o in others if o["slug"] != spec["slug"])
    body = f"""
      <h2 class="seo-h2">Top {len(top)} of {len(rows)}</h2>
      {ranked_list_table(top, spec["value"])}
      <h2 class="seo-h2">The best at each chain</h2>
      <p class="seo-note">{len(chain_rows)} of the {chain_count} chains we rank have an item on this list. Each chain's best:</p>
      {ranked_list_table(chain_rows, spec["value"])}
      <h2 class="seo-h2">How this is ranked</h2>
      <p class="seo-note">Nutrition comes from each chain's own published figures, or a hand-checked third-party source where a chain publishes none. Prices are typical US menu prices (mostly from Drive Thru Index), with a deal's price used where one makes an item cheaper; your store may charge more. <a href="/about/">More on the method</a>.</p>
      <h2 class="seo-h2">More lists</h2>
      <p class="seo-links">{other_links}</p>"""
    first = top[0]
    description = meta_description(
        f'{spec["blurb"]} #1: {first["title"]} at {first["brand_name"]}. Updated daily from {chain_count} chains.')
    json_ld = (breadcrumb_json_ld([("Home", "/"), ("Best lists", "/best/"), (spec["h1"], path)])
               + item_list_json_ld(top, name=spec["title"]))
    title = spec["title"] if len(spec["title"]) + len(" | Eatry") > 65 else spec["title"] + " | Eatry"
    return standard_page(title=title, description=description, path=path, json_ld=json_ld,
                         hero=hero, body=body, generated_at=generated_at)


# ---- /compare/<a>-vs-<b>/ ----

# The pairs people actually search; both chains need ranked items or the page is skipped.
VS_PAIRS = [
    ("mcdonalds", "wendys"),
    ("mcdonalds", "burger-king"),
    ("burger-king", "wendys"),
    ("mcdonalds", "chick-fil-a"),
    ("mcdonalds", "whataburger"),
    ("chick-fil-a", "popeyes"),
    ("chick-fil-a", "raising-canes"),
    ("kfc", "popeyes"),
    ("raising-canes", "zaxbys"),
    ("taco-bell", "del-taco"),
    ("carls-jr", "jack-in-the-box"),
    ("subway", "panera-bread"),
]


def median(values: list[float]) -> float | None:
    values = sorted(v for v in values if v is not None)
    if not values:
        return None
    mid = len(values) // 2
    return values[mid] if len(values) % 2 else (values[mid - 1] + values[mid]) / 2


def vs_path(a: str, b: str) -> str:
    return f"/compare/{a}-vs-{b}/"


def render_vs_page(a: dict, b: dict, items_a: list[dict], items_b: list[dict], *, generated_at: str) -> str:
    """a, b: {"name", "url_slug"}; items: that chain's ranked items."""
    path = vs_path(a["url_slug"], b["url_slug"])
    na, nb = esc(a["name"]), esc(b["name"])

    measures = [
        ("Protein per dollar", "protein", lambda i: True),
        ("Most protein in one item", "grams", lambda i: True),
        ("Calories per dollar", "calories", lambda i: True),
        ("Leanest (20g+ protein)", "lean", lambda i: (i.get("protein_g") or 0) >= 20),
    ]
    rows = []
    for label, key, where in measures:
        _, fmt, field, desc = VALUE_COLUMNS[key]
        best_a = (_pick(items_a, key=field, desc=desc, where=where) or [None])[0]
        best_b = (_pick(items_b, key=field, desc=desc, where=where) or [None])[0]

        def cell(item):
            return f'{item_link(item)}<br><span class="mono">{fmt(item)}</span>' if item else "&mdash;"
        edge = "&mdash;"
        if best_a and best_b and best_a[field] != best_b[field]:
            a_wins = (best_a[field] > best_b[field]) == desc
            edge = na if a_wins else nb
        rows.append(f"<tr><td>{label}</td><td>{cell(best_a)}</td><td>{cell(best_b)}</td><td>{edge}</td></tr>")

    med = {
        name: (median([i["protein_per_dollar"] for i in its]), median([i["calories_per_dollar"] for i in its]),
               median([i["price"] for i in its]))
        for name, its in ((a["name"], items_a), (b["name"], items_b))
    }
    (pa, ca, pra), (pb, cb, prb) = med[a["name"]], med[b["name"]]

    def edge(x, y, decimals):
        if x is None or y is None or round(x, decimals) == round(y, decimals):
            return None
        return na if x > y else nb

    def fig(x, y, unit, decimals):
        hi, lo = max(x, y), min(x, y)
        return f"median {hi:,.{decimals}f} vs {lo:,.{decimals}f} {unit}"

    p_edge, c_edge = edge(pa, pb, 1), edge(ca, cb, 0)
    p_fig, c_fig = fig(pa, pb, "g/$", 1), fig(ca, cb, "cal/$", 0)
    if p_edge and p_edge == c_edge:
        verdict = (f"Across their whole ranked menus, {p_edge} gets you more for your money on both counts: "
                   f"protein per dollar ({p_fig}) and calories per dollar ({c_fig}).")
    elif p_edge and c_edge:
        verdict = (f"Across their whole ranked menus, {p_edge} gets you more protein per dollar ({p_fig}), "
                   f"while {c_edge} gets you more calories per dollar ({c_fig}).")
    elif p_edge:
        verdict = (f"Across their whole ranked menus, {p_edge} gets you more protein per dollar ({p_fig}); "
                   f"on calories per dollar they are level.")
    elif c_edge:
        verdict = (f"Across their whole ranked menus, {c_edge} gets you more calories per dollar ({c_fig}); "
                   f"on protein per dollar they are level.")
    else:
        verdict = "Across their whole ranked menus, the two are level on protein and calories per dollar."
    top_a = _pick(items_a, key="protein_per_dollar", desc=True)[:5]
    top_b = _pick(items_b, key="protein_per_dollar", desc=True)[:5]
    hero = f"""<p class="hero-eyebrow"><a class="breadcrumb-link" href="/compare/">Compare</a> &rsaquo; head to head</p>
      <h1>{na} vs {nb}: which is better value?</h1>
      <p class="hero-sub">{verdict}</p>"""
    body = f"""
      <h2 class="seo-h2">Best item at each, by measure</h2>
      <div class="table-wrap">
        <table class="deal-table vs-table">
          <thead><tr><th>Measure</th><th>{na}</th><th>{nb}</th><th>Edge</th></tr></thead>
          <tbody>{"".join(rows)}</tbody>
        </table>
      </div>
      <h2 class="seo-h2">Across the whole menu</h2>
      <div class="table-wrap">
        <table class="deal-table vs-table">
          <thead><tr><th></th><th>{na}</th><th>{nb}</th></tr></thead>
          <tbody>
            <tr><td>Items we rank</td><td class="mono">{len(items_a)}</td><td class="mono">{len(items_b)}</td></tr>
            <tr><td>Median protein per dollar</td><td class="mono">{pa:.1f} g/$</td><td class="mono">{pb:.1f} g/$</td></tr>
            <tr><td>Median calories per dollar</td><td class="mono">{ca:,.0f} cal/$</td><td class="mono">{cb:,.0f} cal/$</td></tr>
            <tr><td>Median price</td><td class="mono">{money(pra)}</td><td class="mono">{money(prb)}</td></tr>
          </tbody>
        </table>
      </div>
      <h2 class="seo-h2">Top 5 at {na}</h2>
      {ranked_list_table(top_a, "protein", show_brand=False)}
      <p class="seo-links"><a href="/items/{a["url_slug"]}/">Every {na} item ranked &rarr;</a></p>
      <h2 class="seo-h2">Top 5 at {nb}</h2>
      {ranked_list_table(top_b, "protein", show_brand=False)}
      <p class="seo-links"><a href="/items/{b["url_slug"]}/">Every {nb} item ranked &rarr;</a></p>
      <p class="seo-note">Typical US menu prices; your store may differ. <a href="/compare/">See every chain's best item side by side</a>.</p>"""
    title = page_title(f'{a["name"]} vs {b["name"]}', ": Protein per Dollar Compared")
    short = (f"{html.unescape(p_edge)} gives more protein per dollar ({p_fig})" if p_edge
             else "They are level on protein per dollar")
    description = meta_description(
        f'{a["name"]} or {b["name"]}? {short}. Their best items, side by side.')
    json_ld = breadcrumb_json_ld([("Home", "/"), ("Compare", "/compare/"), (f'{a["name"]} vs {b["name"]}', path)])
    return standard_page(title=title, description=description, path=path, json_ld=json_ld,
                         hero=hero, body=body, generated_at=generated_at)


# ---- /items/<brand>/<item>/ ----

ITEM_METRIC_ROWS = [
    ("protein", "Protein per dollar"),
    ("calories", "Calories per dollar"),
    ("lean", "Calories per gram of protein"),
    ("leanvalue", "Lean per dollar"),
]


def render_item_page(item: dict, *, ranks: dict, counts: dict, brand_items: list[dict],
                     similar: list[dict], best_link: tuple[str, str] | None, chain_count: int,
                     generated_at: str) -> str:
    """ranks: metric -> (overall rank, brand rank) or None; counts: metric -> (overall n, brand n)."""
    path = ITEM_URLS[item["item_id"]]
    name, brand = item["title"], item["brand_name"]
    brand_url = f'/items/{item["brand_url_slug"]}/'
    if item["price_is_deal"] and item.get("price_deal_title"):
        price_text = (f'{money(item["price"])} with the &ldquo;{esc(item["price_deal_title"])}&rdquo; deal'
                      + (f' (normally {money(item["regular_price"])})' if item.get("regular_price") else ""))
    else:
        price_text = f'about {money(item["price"])}'
    sentence = f'{esc(name)} at {esc(brand)} costs {price_text}'
    if item.get("protein_g") is not None and item.get("calories") is not None:
        sentence += f' and has {item["protein_g"]:.0f} g of protein and {item["calories"]:,.0f} calories.'
    else:
        sentence += "."
    if ranks.get("protein") and item.get("protein_per_dollar"):
        (r_all, r_brand), (n_all, n_brand) = ranks["protein"], counts["protein"]
        sentence += (f' That&rsquo;s {item["protein_per_dollar"]:.1f} g of protein per dollar: '
                     f'#{r_brand} of {n_brand} at {esc(brand)} and #{r_all} of {n_all} across the {chain_count} chains we rank.')

    facts = [
        (money(item["price"]), "Price" + (" (deal)" if item["price_is_deal"] else "")),
        (grams(item.get("protein_g")), "Protein"),
        (whole(item.get("calories")), "Calories"),
        (metric_value(item, "protein"), "Protein per dollar"),
        (metric_value(item, "calories"), "Calories per dollar"),
        (metric_value(item, "lean"), "Calories per g protein"),
    ]
    facts_html = "".join(f'<div class="fact"><p class="fact-value mono">{v}</p><p class="fact-label">{l}</p></div>'
                         for v, l in facts)

    rank_rows = []
    for key, label in ITEM_METRIC_ROWS:
        rank = ranks.get(key)
        if not rank:
            continue
        (r_all, r_brand), (n_all, n_brand) = rank, counts[key]
        rank_rows.append(f'<tr><td>{label}</td><td class="col-price mono">{metric_value(item, key)}</td>'
                         f'<td class="col-price mono">#{r_brand} of {n_brand}</td>'
                         f'<td class="col-price mono">#{r_all} of {n_all}</td></tr>')

    nutrition_rows = "".join(
        f'<tr><td>{label}</td><td class="col-price mono">{val}</td></tr>'
        for label, val in [
            ("Calories", whole(item.get("calories"))),
            ("Protein", grams(item.get("protein_g"))),
            ("Carbohydrates", grams(item.get("carbs_g"))),
            ("Fat", grams(item.get("fat_g"))),
        ]
    )
    if item.get("nutrition_confidence") == "confirmed":
        source_note = 'Nutrition from the chain&rsquo;s own published figures'
    else:
        source_note = 'Nutrition is a hand-checked third-party estimate, since the chain publishes none for this item'
    if item.get("nutrition_source_url", "").startswith("https://"):
        source_note += f' (<a href="{esc(item["nutrition_source_url"])}" rel="nofollow noopener">source</a>)'
    price_note = ("Price is today&rsquo;s deal price." if item["price_is_deal"]
                  else f'Price is a typical US menu price{f" as of {esc(item["price_as_of"])}" if item.get("price_as_of") else ""}; your store may differ.')

    better = [i for i in brand_items if i["item_id"] != item["item_id"]][:5]
    if better:
        better_html = f"""
      <h2 class="seo-h2">Best protein per dollar at {esc(brand)}</h2>
      {ranked_list_table(better, "protein", show_brand=False)}"""
    else:
        better_html = ""
    similar_html = ""
    if similar:
        similar_html = f"""
      <h2 class="seo-h2">Similar items at other chains</h2>
      {ranked_list_table(similar, "protein")}"""
    links = [f'<a href="{brand_url}">Every {esc(brand)} item ranked</a>',
             f'<a href="/here/?chain={item["brand_url_slug"]}">At a {esc(brand)} now? Find the best order</a>']
    if best_link:
        links.append(f'<a href="{best_link[0]}">{esc(best_link[1])}</a>')

    hero = f"""<p class="hero-eyebrow"><a class="breadcrumb-link" href="/items/">Items</a> &rsaquo; <a class="breadcrumb-link" href="{brand_url}">{esc(brand)}</a></p>
      <h1>{esc(name)}</h1>
      <p class="hero-sub">{sentence}</p>"""
    body = f"""
      <div class="fact-grid">{facts_html}</div>
      <h2 class="seo-h2">How it ranks</h2>
      <div class="table-wrap">
        <table class="deal-table">
          <thead><tr><th>Measure</th><th class="col-price">Value</th><th class="col-price">At {esc(brand)}</th><th class="col-price">All chains</th></tr></thead>
          <tbody>{"".join(rank_rows)}</tbody>
        </table>
      </div>
      <h2 class="seo-h2">Nutrition</h2>
      <div class="table-wrap">
        <table class="deal-table nutrition-table"><tbody>{nutrition_rows}</tbody></table>
      </div>
      <p class="seo-note">{source_note}. {price_note}</p>
      {better_html}
      {similar_html}
      <p class="seo-links">{" &middot; ".join(links)}</p>"""

    title = page_title(name, f" Protein, Calories & Price | {brand}")
    if title.count("…"):  # a long name: keep it whole and drop the suffix instead
        title = page_title(name, f" | {brand}")
    description = meta_description(html.unescape(re.sub(r"<[^>]+>", "", sentence)),
                                   filler="Ranked by protein per dollar with real nutrition.")
    menu_item = {
        "@context": "https://schema.org",
        "@type": "MenuItem",
        "name": name,
        "url": f"{SITE_URL}{path}",
        "offers": {"@type": "Offer", "price": f'{item["price"]:.2f}', "priceCurrency": "USD",
                   "url": f"{SITE_URL}{path}",
                   "seller": {"@type": "Organization", "name": brand}},
    }
    nutrition = {k: v for k, v in {
        "calories": f'{item["calories"]:.0f} calories' if item.get("calories") is not None else None,
        "proteinContent": f'{item["protein_g"]:.0f} g' if item.get("protein_g") is not None else None,
        "carbohydrateContent": f'{item["carbs_g"]:.0f} g' if item.get("carbs_g") is not None else None,
        "fatContent": f'{item["fat_g"]:.0f} g' if item.get("fat_g") is not None else None,
    }.items() if v}
    if nutrition:
        menu_item["nutrition"] = {"@type": "NutritionInformation", **nutrition}
    json_ld = breadcrumb_json_ld([("Home", "/"), ("Items", "/items/"), (brand, brand_url), (name, path)]) \
        + json_ld_script(menu_item)
    return standard_page(title=title, description=description, path=path, json_ld=json_ld,
                         hero=hero, body=body, generated_at=generated_at)


# ---- quick picks on /items/<brand>/ ----

def brand_picks(items: list[dict]) -> list[tuple[str, dict, str]]:
    """(label, item, value html) for the chain page's quick picks."""
    picks = []
    for label, key, where in [
        ("Most protein per dollar", "protein", lambda i: True),
        ("Most protein", "grams", lambda i: True),
        ("Best under $5", "protein", lambda i: (i.get("price") or 99) <= 5 and (i.get("protein_g") or 0) >= 10),
        ("Leanest (20g+ protein)", "lean", lambda i: (i.get("protein_g") or 0) >= 20),
        ("Most calories per dollar", "calories", lambda i: True),
    ]:
        _, fmt, field, desc = VALUE_COLUMNS[key]
        best = _pick(items, key=field, desc=desc, where=where)
        if best:
            picks.append((label, best[0], fmt(best[0])))
    return picks


def render_brand_picks(brand_name: str, url_slug: str, items: list[dict]) -> str:
    picks = brand_picks(items)
    if not picks:
        return ""
    cards = "".join(f"""
        <div class="pick-card">
          <p class="pick-label">{label}</p>
          <h3 class="pick-title">{item_link(item)}</h3>
          <p class="pick-value mono">{value} &middot; {money(item["price"])}</p>
        </div>""" for label, item, value in picks)
    vs = [(p, q) for p, q in VS_PAIRS if url_slug in (p, q)]
    vs_links = "".join(
        f' &middot; <a href="{vs_path(p, q)}">{esc(VS_NAMES.get(p, p))} vs {esc(VS_NAMES.get(q, q))}</a>' for p, q in vs)
    return f"""
  <section class="picks-section">
    <div class="deals-inner">
      <h2 class="seo-h2">Best picks at {esc(brand_name)}</h2>
      <div class="pick-grid">{cards}
      </div>
      <p class="seo-links"><a href="/best/">Best lists across every chain</a>{vs_links}</p>
    </div>
  </section>"""


VS_NAMES: dict[str, str] = {}  # url slug -> brand name, filled by main()


def render_best_index(lists: list[dict], vs_pages: list[tuple[str, str, str]], *, chain_count: int,
                      generated_at: str) -> str:
    cards = "".join(f"""
        <div class="pick-card">
          <h2 class="pick-title"><a href="/best/{s["slug"]}/">{esc(s["h1"][0].upper() + s["h1"][1:])}</a></h2>
          <p class="pick-label">{esc(s["blurb"])}</p>
          <p class="pick-value">#1: {item_link(s["top"])} <span class="row-brand">{esc(s["top"]["brand_name"])}</span></p>
        </div>""" for s in lists)
    vs = "".join(f'<li><a href="{path}">{esc(label)}</a></li>' for path, label, _ in vs_pages)
    hero = f"""<p class="hero-eyebrow">{len(lists)} lists &middot; {chain_count} chains</p>
      <h1>The best fast food, by what you get for your money</h1>
      <p class="hero-sub">Ranked lists across every chain we cover: most protein per dollar, cheap high-protein picks, the leanest options and the best burgers, chicken and breakfast.</p>"""
    body = f"""
      <div class="pick-grid best-grid">{cards}
      </div>
      <h2 class="seo-h2">Head to head</h2>
      <ul class="vs-list">{vs}</ul>"""
    return standard_page(
        title="Best Fast Food for Protein, Calories & Price | Eatry",
        description=f"Ranked lists of the best fast food across {chain_count} chains: most protein per dollar, cheap high-protein items, leanest picks, burgers, chicken and breakfast.",
        path="/best/",
        json_ld=breadcrumb_json_ld([("Home", "/"), ("Best lists", "/best/")]),
        hero=hero, body=body, generated_at=generated_at, narrow=False)


# ---- sitemap lastmod that only moves when a page does ----

SITEMAP_STATE = "sitemap-state.json"


def page_fingerprint(text: str, generated_at: str) -> str:
    """Hash of a page minus the build date, which every page prints in its
    footer: a page whose only change is today's date has not changed."""
    return hashlib.sha256(text.replace(generated_at, "").encode("utf-8")).hexdigest()[:16]


def sitemap_lastmods(root: Path, paths: list[str], generated_at: str) -> dict[str, str]:
    """path -> the date its content last changed. Reads and rewrites
    sitemap-state.json next to the pages. A sitemap whose every lastmod is
    today, every day, tells a crawler nothing, and search engines learn to
    ignore it (they say so)."""
    state_file = root / SITEMAP_STATE
    try:
        state = json.loads(state_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        state = {}
    new_state: dict[str, list[str]] = {}
    for path in paths:
        page = root / path.strip("/") / "index.html" if path != "/" else root / "index.html"
        fp = page_fingerprint(page.read_text(encoding="utf-8"), generated_at)
        old = state.get(path)
        new_state[path] = [fp, old[1]] if old and old[0] == fp else [fp, generated_at]
    state_file.write_text(json.dumps(new_state, indent=0, sort_keys=True) + "\n", encoding="utf-8")
    return {path: v[1] for path, v in new_state.items()}



def page_title(name: str, suffix: str, limit: int = 65) -> str:
    """name + suffix, the name cut at a word (with "…") to fit `limit`."""
    room = limit - len(suffix)
    if len(name) > room:
        cut = name[: room - 1].rsplit(" ", 1)[0].rstrip(" -–—,:;&")
        name = cut + "…"
    return name + suffix


def meta_description(text: str, *, filler: str = "", low: int = 70, high: int = 158) -> str:
    """A meta description of 70-158 characters: too long is cut at a word
    (with "…"); too short gets `filler` appended."""
    text = " ".join(text.split())
    if len(text) < low and filler:
        text = f"{text.rstrip('.')}. {filler}"
    if len(text) > high:
        text = text[: high - 1].rsplit(" ", 1)[0].rstrip(" -–—,:;&") + "…"
    return text


def versioned(path: str, content: str | bytes | None = None) -> str:
    """'/styles.css' -> '/styles.css?v=<hash of its content>'.

    CSS and JS are served with a year-long cache (render.yaml); the hash
    changes the URL whenever the file does, so a visitor never runs new
    HTML against an old cached script."""
    if content is None:
        content = (ROOT / path.lstrip("/")).read_bytes()
    if isinstance(content, str):
        content = content.encode("utf-8")
    return f"{path}?v={hashlib.sha256(content).hexdigest()[:10]}"


PAGE_HEAD = PAGE_HEAD.replace('href="/styles.css"', f'href="{versioned("/styles.css")}"')
PAGE_FOOT = PAGE_FOOT.replace('src="/deals.js"', f'src="{versioned("/deals.js", DEALS_JS)}"')


_METRIC_SORT_FIELD = {"protein": "protein_per_dollar", "calories": "calories_per_dollar", "lean": "lean", "leanvalue": "leanvalue"}
# lean and leanvalue: lower is better
_METRIC_SORT_DESC = {"protein": True, "calories": True, "lean": False, "leanvalue": False}


def remove_stale_pages(root: Path, written_paths: list[str]) -> list[str]:
    """Delete index.html pages under deals/, items/, best/ and compare/ not in written_paths
    (site paths like "/deals/wendys/"), and folders left empty. Returns the
    removed paths."""
    written = set(written_paths)
    removed: list[str] = []
    for section in ("deals", "items", "best", "compare"):
        base = root / section
        if not base.is_dir():
            continue
        for page in sorted(base.rglob("index.html")):
            path = "/" + page.parent.relative_to(root).as_posix() + "/"
            if path not in written:
                page.unlink()
                removed.append(path)
        for folder in sorted(base.rglob("*"), key=lambda p: len(p.parts), reverse=True):
            if folder.is_dir() and not any(folder.iterdir()):
                folder.rmdir()
    return removed


def main() -> None:
    from datetime import date

    generated_at = date.today().isoformat()
    conn = psycopg2.connect(load_database_url(), cursor_factory=psycopg2.extras.RealDictCursor)
    cur = conn.cursor()

    sitemap_paths: list[str] = ["/"]  # every page written below appends its own path here

    seen_deals: dict[str, dict] = {}  # deal_id -> {brand_url_slug, deal_url_slug}

    def remember(formatted: list[dict]) -> None:
        for d in formatted:
            if d["brand_url_slug"]:
                seen_deals[d["deal_id"]] = {
                    "brand_url_slug": d["brand_url_slug"],
                    "deal_url_slug": d["deal_url_slug"],
                }

    # ---- /deals ----
    all_by_metric: dict[str, list[dict]] = {}
    for db_metric, key, _, _ in METRICS:
        if db_metric is None:
            continue
        raw = fetch_deals(cur, metric=db_metric, brand_slugs=None)
        all_by_metric[key] = [format_deal(d, key) for d in raw]
        remember(all_by_metric[key])
    all_by_metric["leanvalue"] = rank_lean_value(all_by_metric["protein"])

    deals_dir = ROOT / "deals"
    deals_dir.mkdir(exist_ok=True)
    (deals_dir / "index.html").write_text(
        render_deals_index(all_by_metric, generated_at), encoding="utf-8"
    )
    sitemap_paths.append("/deals/")
    print(f"wrote deals/index.html ({len(all_by_metric['protein'])} protein-ranked deals)")

    # ---- /deals/<brand> ----
    brands_with_deals = 0
    brand_deal_count: dict[str, int] = {}
    for db_slug, url_slug in BRAND_SLUGS.items():
        cur.execute("SELECT name FROM brands WHERE slug = %s", (db_slug,))
        row = cur.fetchone()
        if not row:
            print(f"skip {db_slug}: no such brand")
            continue
        brand_name = row["name"]

        by_metric: dict[str, list[dict]] = {}
        for db_metric, key, _, _ in METRICS:
            if db_metric is None:
                continue
            raw = fetch_deals(cur, metric=db_metric, brand_slugs=[db_slug])
            by_metric[key] = [format_deal(d, key) for d in raw]
            remember(by_metric[key])
        by_metric["leanvalue"] = rank_lean_value(by_metric["protein"])

        brand_deal_count[db_slug] = len(by_metric["protein"])
        if not any(by_metric.values()):
            print(f"skip {db_slug}: zero evaluated deals")
            continue

        brand_dir = deals_dir / url_slug
        brand_dir.mkdir(exist_ok=True)
        (brand_dir / "index.html").write_text(
            render_brand_page(brand_name, url_slug, by_metric, generated_at), encoding="utf-8"
        )
        sitemap_paths.append(f"/deals/{url_slug}/")
        print(f"wrote deals/{url_slug}/index.html ({len(by_metric['protein'])} deals)")
        brands_with_deals += 1

    # ---- /deals/<brand>/<deal-slug> ----
    slug_owner: dict[tuple[str, str], str] = {}  # (brand_url_slug, deal_url_slug) -> deal_id
    written_details = 0
    for deal_id, loc in seen_deals.items():
        key = (loc["brand_url_slug"], loc["deal_url_slug"])
        if key in slug_owner:
            print(f"WARNING: slug collision at /deals/{key[0]}/{key[1]}/ between "
                  f"deal {slug_owner[key]} and deal {deal_id} -- second one skipped")
            continue
        slug_owner[key] = deal_id

        detail = fetch_deal_detail(cur, deal_id)
        detail["source_url"] = fetch_deal_source(cur, deal_id)
        detail_dir = deals_dir / loc["brand_url_slug"] / loc["deal_url_slug"]
        detail_dir.mkdir(parents=True, exist_ok=True)
        (detail_dir / "index.html").write_text(
            render_deal_detail_page(
                detail, generated_at,
                brand_url_slug=loc["brand_url_slug"], deal_url_slug=loc["deal_url_slug"],
            ),
            encoding="utf-8",
        )
        sitemap_paths.append(f"/deals/{loc['brand_url_slug']}/{loc['deal_url_slug']}/")
        written_details += 1
    print(f"wrote {written_details} deal detail pages")

    # ---- /items ----
    all_items_by_metric: dict[str, list[dict]] = {}
    for db_metric, key, _, _ in METRICS:
        if db_metric is None:
            continue
        raw = fetch_items(cur, metric=db_metric, brand_slugs=None)
        all_items_by_metric[key] = [format_item(i, key) for i in raw]
    all_items_by_metric["leanvalue"] = rank_lean_value(all_items_by_metric["protein"])

    # Item pages are linked from every table, so their paths come first.
    ITEM_URLS.clear()
    ITEM_URLS.update(assign_item_urls(all_items_by_metric["protein"]))
    VS_NAMES.clear()
    VS_NAMES.update({i["brand_url_slug"]: i["brand_name"] for i in all_items_by_metric["protein"] if i["brand_url_slug"]})

    items_dir = ROOT / "items"
    items_dir.mkdir(exist_ok=True)
    (items_dir / "index.html").write_text(
        render_items_index(all_items_by_metric, generated_at), encoding="utf-8"
    )
    sitemap_paths.append("/items/")
    print(f"wrote items/index.html ({len(all_items_by_metric['protein'])} rankable items, every brand)")

    # ---- /items/<brand> (also collects per-brand stats for /brands/ and /compare/) ----
    brands_with_items = 0
    brand_directory: list[dict] = []
    brand_top_by_metric: dict[str, dict[str, dict]] = {}  # db_slug -> metric_key -> item dict
    brand_ranked: dict[str, list[dict]] = {}  # url slug -> that chain's items, best protein/$ first
    for db_slug, url_slug in BRAND_SLUGS.items():
        cur.execute("SELECT name FROM brands WHERE slug = %s", (db_slug,))
        row = cur.fetchone()
        if not row:
            continue
        brand_name = row["name"]

        by_metric: dict[str, list[dict]] = {}
        for db_metric, key, _, _ in METRICS:
            if db_metric is None:
                continue
            raw = fetch_items(cur, metric=db_metric, brand_slugs=[db_slug])
            by_metric[key] = [format_item(i, key) for i in raw]
        by_metric["leanvalue"] = rank_lean_value(by_metric["protein"])

        item_count = len(by_metric["protein"])
        brand_directory.append({
            "db_slug": db_slug,
            "name": brand_name,
            "url_slug": url_slug,
            "emoji": BRAND_EMOJI.get(db_slug, ""),
            "item_count": item_count,
            "deal_count": brand_deal_count.get(db_slug, 0),
            "top_item": by_metric["protein"][0] if by_metric["protein"] else None,
        })
        brand_top_by_metric[db_slug] = {
            key: (vals[0] if vals else None) for key, vals in by_metric.items()
        }

        if not any(by_metric.values()):
            print(f"skip {db_slug}: zero rankable items")
            continue

        brand_ranked[url_slug] = by_metric["protein"]
        brand_dir = items_dir / url_slug
        brand_dir.mkdir(exist_ok=True)
        (brand_dir / "index.html").write_text(
            render_item_brand_page(brand_name, url_slug, by_metric, generated_at), encoding="utf-8"
        )
        sitemap_paths.append(f"/items/{url_slug}/")
        print(f"wrote items/{url_slug}/index.html ({len(by_metric['protein'])} items)")
        brands_with_items += 1
    print(f"{brands_with_items} brands with an items page")

    # ---- /items/<brand>/<item>/ ----
    rank_of: dict[str, dict[str, tuple[int, int]]] = {}
    counts: dict[str, tuple[int, dict[str, int]]] = {}
    for _, key, _, _ in METRICS:
        per_brand: dict[str, int] = {}
        for row in all_items_by_metric[key]:
            rank_of.setdefault(row["item_id"], {})[key] = (row["rank"], row["brand_rank"])
            per_brand[row["brand_slug"]] = per_brand.get(row["brand_slug"], 0) + 1
        counts[key] = (len(all_items_by_metric[key]), per_brand)
    ranked_protein = _pick(all_items_by_metric["protein"], key="protein_per_dollar", desc=True)
    group_best_list = {"burgers": "burgers", "chicken": "chicken", "breakfast": "breakfast", "mexican": "tacos-and-burritos"}
    best_by_slug = {spec["slug"]: spec for spec in BEST_LISTS}
    written_items = 0
    for item in all_items_by_metric["protein"]:
        path = ITEM_URLS.get(item["item_id"])
        if not path:
            continue
        group = item_group(item)
        if group:
            similar = [i for i in ranked_protein if i["brand_slug"] != item["brand_slug"] and item_group(i) == group]
        elif item.get("item_kind") not in (None, "unknown"):
            similar = [i for i in ranked_protein if i["brand_slug"] != item["brand_slug"]
                       and i.get("item_kind") == item["item_kind"]]
        else:
            similar = []
        seen_brands: set[str] = set()
        similar = [i for i in similar if not (i["brand_slug"] in seen_brands or seen_brands.add(i["brand_slug"]))][:5]
        best_spec = best_by_slug[group_best_list[group]] if group else best_by_slug["protein-per-dollar"]
        item_counts = {key: (counts[key][0], counts[key][1].get(item["brand_slug"], 0)) for key in counts}
        page = ROOT / path.strip("/") / "index.html"
        page.parent.mkdir(parents=True, exist_ok=True)
        page.write_text(render_item_page(
            item, ranks=rank_of.get(item["item_id"], {}), counts=item_counts,
            brand_items=brand_ranked.get(item["brand_url_slug"], []), similar=similar,
            best_link=(f"/best/{best_spec['slug']}/", best_spec["title"]),
            chain_count=brands_with_items, generated_at=generated_at), encoding="utf-8")
        sitemap_paths.append(path)
        written_items += 1
    print(f"wrote {written_items} item pages")

    # ---- /best/<list>/ and /best/ ----
    best_dir = ROOT / "best"
    published_lists = []
    for spec in BEST_LISTS:
        rows = best_list_rows(spec, all_items_by_metric["protein"])
        if len(rows) < BEST_LIST_MINIMUM:
            print(f"skip /best/{spec['slug']}/: only {len(rows)} items")
            continue
        published_lists.append(dict(spec, rows=rows, top=rows[0]))
    for spec in published_lists:
        page = best_dir / spec["slug"] / "index.html"
        page.parent.mkdir(parents=True, exist_ok=True)
        page.write_text(render_best_page(spec, spec["rows"], chain_count=brands_with_items,
                                         generated_at=generated_at, others=published_lists), encoding="utf-8")
        sitemap_paths.append(f"/best/{spec['slug']}/")
    print(f"wrote {len(published_lists)} best lists")

    # ---- /compare/<a>-vs-<b>/ ----
    vs_pages: list[tuple[str, str, str]] = []  # (path, label, a slug)
    for a_slug, b_slug in VS_PAIRS:
        if not (brand_ranked.get(a_slug) and brand_ranked.get(b_slug)):
            print(f"skip {a_slug} vs {b_slug}: a chain has no ranked items")
            continue
        path = vs_path(a_slug, b_slug)
        page = ROOT / path.strip("/") / "index.html"
        page.parent.mkdir(parents=True, exist_ok=True)
        page.write_text(render_vs_page(
            {"name": VS_NAMES[a_slug], "url_slug": a_slug}, {"name": VS_NAMES[b_slug], "url_slug": b_slug},
            brand_ranked[a_slug], brand_ranked[b_slug], generated_at=generated_at), encoding="utf-8")
        sitemap_paths.append(path)
        vs_pages.append((path, f"{VS_NAMES[a_slug]} vs {VS_NAMES[b_slug]}", a_slug))
    print(f"wrote {len(vs_pages)} head-to-head pages")

    best_dir.mkdir(exist_ok=True)
    (best_dir / "index.html").write_text(
        render_best_index(published_lists, vs_pages, chain_count=brands_with_items, generated_at=generated_at),
        encoding="utf-8")
    sitemap_paths.append("/best/")

    (ROOT / "deals.js").write_text(DEALS_JS, encoding="utf-8")
    print("wrote deals.js")

    # ---- /brands (directory of every covered chain) ----
    brand_directory.sort(key=lambda b: b["item_count"], reverse=True)
    brands_dir = ROOT / "brands"
    brands_dir.mkdir(exist_ok=True)
    (brands_dir / "index.html").write_text(
        render_brands_index(brand_directory, generated_at), encoding="utf-8"
    )
    sitemap_paths.append("/brands/")
    print(f"wrote brands/index.html ({len(brand_directory)} chains)")

    # ---- /compare (each brand's single best item, per metric, head to head) ----
    compare_by_metric: dict[str, list[dict]] = {}
    for _, key, _, _ in METRICS:
        rows = [top[key] for top in brand_top_by_metric.values() if top.get(key)]
        field, desc = _METRIC_SORT_FIELD[key], _METRIC_SORT_DESC[key]
        # A row's own field is never None in today's data (get_top_items's
        # rankable gate requires calories/protein_g NOT NULL for everything
        # returned), but a 0-protein food item is theoretically legal and
        # would make "lean" None -- sort it last rather than crash the run.
        worst = float("-inf") if desc else float("inf")
        rows.sort(key=lambda it, f=field, w=worst: it[f] if it[f] is not None else w, reverse=desc)
        compare_by_metric[key] = rows
    compare_dir = ROOT / "compare"
    compare_dir.mkdir(exist_ok=True)
    (compare_dir / "index.html").write_text(
        render_compare_page(compare_by_metric, generated_at, vs_pages), encoding="utf-8"
    )
    sitemap_paths.append("/compare/")
    print(f"wrote compare/index.html ({len(compare_by_metric['protein'])} chains compared)")

    # ---- / (homepage) ----
    (ROOT / "index.html").write_text(
        render_homepage(
            all_by_metric,
            total_deals=len(seen_deals),
            brand_count=brands_with_deals,
            item_count=len(all_items_by_metric["protein"]),
            item_brand_count=brands_with_items,
            generated_at=generated_at,
        ),
        encoding="utf-8",
    )
    print(f"wrote index.html ({len(seen_deals)} deals, {brands_with_deals} brands)")

    # ---- /built/ (engineering write-up; stats from this run) ----
    built_dir = ROOT / "built"
    built_dir.mkdir(exist_ok=True)
    (built_dir / "index.html").write_text(
        render_built(
            generated_at,
            chain_count=brands_with_items,
            item_count=len(all_items_by_metric["protein"]),
            deal_count=len(seen_deals),
        ),
        encoding="utf-8",
    )
    sitemap_paths.append("/built/")
    print("wrote built/index.html")

    # ---- static informational pages (no DB dependency, generated here
    # anyway so the header/nav/footer markup lives in one place) ----
    for dirname, renderer in [
        ("about", render_about),
        ("privacy", render_privacy),
        ("terms", render_terms),
    ]:
        page_dir = ROOT / dirname
        page_dir.mkdir(exist_ok=True)
        (page_dir / "index.html").write_text(renderer(generated_at), encoding="utf-8")
        sitemap_paths.append(f"/{dirname}/")
        print(f"wrote {dirname}/index.html")

    # ---- /here/ (walk-in page; chains listed alphabetically for the picker) ----
    here_dir = ROOT / "here"
    here_dir.mkdir(exist_ok=True)
    import price_index  # website/price_index.py, next to this file
    print(price_index.write(here_dir / "price-index.json"))
    here_brands = sorted((b for b in brand_directory if b["item_count"]), key=lambda b: b["name"])
    (here_dir / "index.html").write_text(render_here(here_brands, generated_at), encoding="utf-8")
    sitemap_paths.append("/here/")
    print(f"wrote here/index.html ({len(here_brands)} chains)")

    # ---- 404 (not in the sitemap -- it's explicitly noindexed) ----
    (ROOT / "404.html").write_text(render_404(generated_at), encoding="utf-8")
    print("wrote 404.html")

    # ---- remove pages this run didn't write ----
    # A deal that ended or a chain that dropped out leaves its old page behind
    # otherwise, still served and reachable from search and old links. Every
    # page written above is in sitemap_paths; anything else under /deals/ or
    # /items/ is from an earlier run.
    for removed in remove_stale_pages(ROOT, sitemap_paths):
        print(f"removed stale {removed}")

    # ---- robots.txt + sitemap.xml ----
    # /app/ is the Flutter SPA -- canvas-rendered, not crawlable (see
    # food_deals/WEB.md), so crawl budget is better spent on this site's own
    # real HTML pages. The audit (2026-12-26) unlinked /app/ while it lagged the
# site; it's linked again from the footer and /built/ now that it has the
# walk-in screen, but still kept out of crawls.
    robots_txt = f"""User-agent: *
Allow: /
Disallow: /app/

Sitemap: {SITE_URL}/sitemap.xml
"""
    (ROOT / "robots.txt").write_text(robots_txt, encoding="utf-8")
    print("wrote robots.txt")

    lastmods = sitemap_lastmods(ROOT, sitemap_paths, generated_at)
    sitemap_entries = "\n".join(
        f"""  <url>
    <loc>{SITE_URL}{path}</loc>
    <lastmod>{lastmods[path]}</lastmod>
  </url>"""
        for path in sitemap_paths
    )
    sitemap_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"{sitemap_entries}\n"
        "</urlset>\n"
    )
    (ROOT / "sitemap.xml").write_text(sitemap_xml, encoding="utf-8")
    print(f"wrote sitemap.xml ({len(sitemap_paths)} urls)")

    conn.close()


if __name__ == "__main__":
    main()
