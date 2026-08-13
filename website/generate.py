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

METRICS = [
    ("protein_per_dollar", "protein", "Protein/$", "g/$"),
    ("calories_per_dollar", "calories", "Cals/$", "cal/$"),
    ("protein_per_calorie", "lean", "Lean", "cal/g"),
]

# db brand_slug -> clean URL slug, for every brand in the brands table (not
# just ones with a page today — see module docstring for the per-page-type
# gating). One shared mapping so a brand's URL is the same whether it's
# reached from /deals or /items.
BRAND_SLUGS = {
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
    "taco_bell": "taco-bell",
    "wendy_s": "wendys",
    "whataburger": "whataburger",
}

# Purely decorative, matches the original homepage design's per-brand emoji.
BRAND_EMOJI = {
    "mcdonald_s": "🍔",
    "wendy_s": "🍔",
    "taco_bell": "🌮",
    "sonic_drive_in": "🍟",
    "jack_in_the_box": "🌮",
}


def load_database_url() -> str:
    for line in BACKEND_ENV.read_text(encoding="utf-8").splitlines():
        if line.startswith("DATABASE_URL="):
            return line.split("=", 1)[1].strip()
    raise RuntimeError(f"DATABASE_URL not found in {BACKEND_ENV}")


def fetch_deals(cur, *, metric: str, brand_slugs: list[str] | None, top_n: int = 50) -> list[dict]:
    cur.execute(
        "SELECT get_top_deals(%s, %s, 0, %s, NULL, NULL)",
        (metric, top_n, brand_slugs),
    )
    return [row["get_top_deals"] for row in cur.fetchall()]


def fetch_deal_detail(cur, deal_id: str) -> dict:
    cur.execute("SELECT get_deal_detail(%s, 'protein_per_dollar')", (deal_id,))
    return cur.fetchone()["get_deal_detail"]


def fetch_items(cur, *, metric: str, brand_slugs: list[str] | None, top_n: int = 50) -> list[dict]:
    # get_top_items clamps p_top_n to 50 server-side (see backend/schema.sql),
    # so top_n here is a request cap, not a guarantee -- callers that want
    # "every rankable item for this brand" should pass a generous top_n and
    # rely on the brand already being scoped to a handful of items.
    cur.execute(
        "SELECT get_top_items(%s, %s, 0, %s, NULL, NULL, NULL, NULL, NULL)",
        (metric, top_n, brand_slugs),
    )
    return [row["get_top_items"] for row in cur.fetchall()]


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
        "protein_per_dollar": m.get("protein_per_dollar"),
        "calories_per_dollar": m.get("calories_per_dollar"),
        "lean": lean,
        "highlight_metric": metric_key,
    }


def esc(value) -> str:
    if value is None:
        return "&mdash;"
    return html.escape(str(value))


def money(value) -> str:
    return "&mdash;" if value is None else f"${value:,.2f}"


def metric_value(deal: dict, metric_key: str) -> str:
    value = deal.get({"protein": "protein_per_dollar", "calories": "calories_per_dollar", "lean": "lean"}[metric_key])
    if value is None:
        return "&mdash;"
    unit = {"protein": "g/$", "calories": "cal/$", "lean": "cal/g"}[metric_key]
    decimals = 0 if metric_key == "calories" else 1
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
    </div>"""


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
    return f"""
      <tr>
        <td class="col-rank mono">{item["brand_rank"] if not show_brand else item["rank"]}</td>
        <td class="col-deal">
          <p class="row-title">{esc(item["title"])}</p>
          {f'<p class="row-brand">{brand_link}</p>' if show_brand else ""}
        </td>
        <td class="col-price mono">{money(item["price"])}</td>
        <td class="col-save mono">{save_cell}</td>
        <td class="col-metric mono">{metric_value(item, metric_key)}</td>
      </tr>"""


def render_item_table(items: list[dict], metric_key: str, *, show_brand: bool) -> str:
    if not items:
        return '<p class="empty-state">No rankable items for this metric right now &mdash; check back tomorrow.</p>'
    rows = "\n".join(item_row(i, metric_key, show_brand=show_brand) for i in items)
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
    </div>"""


def render_item_metric_panels(items_by_metric: dict[str, list[dict]], *, show_brand: bool) -> str:
    panels = []
    for db_metric, metric_key, label, unit in METRICS:
        active = "active" if metric_key == "protein" else ""
        table_html = render_item_table(items_by_metric[metric_key], metric_key, show_brand=show_brand)
        panels.append(f'<div class="metric-panel {active}" data-metric="{metric_key}">{table_html}</div>')
    return "\n".join(panels)


def render_toggle() -> str:
    buttons = "\n".join(
        f'<button type="button" data-metric="{key}" class="{"active" if key == "protein" else ""}">{label}</button>'
        for _, key, label, _ in METRICS
    )
    return f'<div class="metric-toggle" role="group" aria-label="Rank by metric">{buttons}</div>'


def truncate(text: str, max_len: int) -> str:
    return text if len(text) <= max_len else text[: max_len - 1].rstrip() + "&hellip;"


def stat_card(*, value: str, unit: str, label: str, caption: str, href: str) -> str:
    return f"""
        <a class="stat-card" href="{href}">
          <div class="stat-value mono">{value}<span class="unit">{unit}</span></div>
          <p class="stat-label">{esc(label)}</p>
          <p class="stat-caption">{esc(caption)}</p>
        </a>"""


METRIC_LABELS = {"protein": "Protein per dollar", "calories": "Calories per dollar", "lean": "Lean score"}


def secondary_metrics_html(deal: dict, primary_key: str) -> str:
    """The two metrics *not* currently primary, always in protein/calories/lean
    order, so a card reads consistently regardless of which panel it's in."""
    css_class = {"protein": "amber", "calories": "amber", "lean": "neutral"}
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
    generated_at: str,
) -> str:
    title = "Eatry — Fast Food Deals Ranked by Value"
    description = "Find the best-value fast food deals near you, ranked by protein-per-dollar, calories-per-dollar, and lean score. We run the numbers on every deal so you don't have to."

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
        <a class="stat-card" href="/deals/">
          <div class="stat-value mono">{total_deals}</div>
          <p class="stat-label">Deals ranked</p>
          <p class="stat-caption">Across {brand_count} chains</p>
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
        <p class="hero-eyebrow">{total_deals} deals ranked &middot; {brand_count} chains &middot; updated daily</p>
        <h1>Find the best&#8209;value fast food, ranked.</h1>
        <p class="hero-sub">Protein-per-dollar. Calories-per-dollar. Lean score. We run the numbers on every deal so you don't have to.</p>
        <div class="hero-actions">
          <a class="btn btn-on-coral" href="/deals/">Browse deals</a>
          <a class="btn btn-ghost-coral" href="/app/">📱 Download app</a>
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
          <p>Menu prices and active deals are checked daily, so a ranking reflects what you'd actually pay today.</p>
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
      <a class="btn btn-cta-primary" href="/app/">📱 Download the app</a>
      <a class="btn btn-cta-secondary" href="/deals/">Browse deals first</a>
    </div>
  </section>
</main>
"""
    return (
        PAGE_HEAD.format(title=title, description=description)
        + body
        + PAGE_FOOT.format(generated_at=generated_at)
    )


PAGE_HEAD = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<meta name="description" content="{description}">
<meta name="theme-color" content="#F67754">

<meta property="og:type" content="website">
<meta property="og:site_name" content="Eatry">
<meta property="og:title" content="{title}">
<meta property="og:description" content="{description}">
<meta property="og:image" content="/og-image.png">
<meta name="twitter:card" content="summary_large_image">

<link rel="icon" type="image/png" href="/favicon.png">
<link rel="preload" href="/fonts/DMSans-Variable.ttf" as="font" type="font/ttf" crossorigin>
<link rel="preload" href="/fonts/JetBrainsMono-Variable.ttf" as="font" type="font/ttf" crossorigin>
<link rel="stylesheet" href="/styles.css">
</head>
<body>
<header class="site-header">
  <div class="header-inner">
    <a class="wordmark" href="/">eat<span>ry</span></a>
    <ul class="main-nav">
      <li><a href="/deals/">Deals</a></li>
      <li><a href="/items/">Items</a></li>
      <li><a href="/about/">About</a></li>
    </ul>
    <a class="btn btn-ink" href="/app/">Open app ↗</a>
  </div>
</header>
"""

PAGE_FOOT = """
<footer class="site-footer">
  <div class="footer-inner">
    <a class="wordmark" href="/">eat<span>ry</span></a>
    <ul class="footer-links">
      <li><a href="/deals/">Deals</a></li>
      <li><a href="/items/">Items</a></li>
      <li><a href="/about/">How it works</a></li>
      <li><a href="/privacy/">Privacy</a></li>
      <li><a href="/terms/">Terms</a></li>
    </ul>
    <p class="footer-note">Nutrition data sourced from each chain's own disclosures. Prices and deals checked daily &mdash; last updated {generated_at}.</p>
  </div>
</footer>
<script src="/deals.js"></script>
</body>
</html>"""


def render_deals_index(deals_by_metric: dict[str, list[dict]], generated_at: str) -> str:
    title = "Fast Food Deals Ranked by Value | Eatry"
    description = "Every active fast-food deal we can evaluate, ranked by protein-per-dollar, calories-per-dollar, and lean score. Real prices, real nutrition, updated daily."
    panels = render_metric_panels(deals_by_metric, show_brand=True)
    body = f"""
<main>
  <section class="page-hero">
    <div class="page-hero-inner">
      <p class="hero-eyebrow">Updated daily</p>
      <h1>Every deal we can rank, in one list.</h1>
      <p class="hero-sub">Sorted by what you actually get for your money &mdash; not what's advertised as a "deal." <a href="/items/">Browse the full menu instead? &rarr;</a></p>
      {render_toggle()}
    </div>
  </section>
  <section class="deals-section">
    <div class="deals-inner">
      {panels}
    </div>
  </section>
</main>
"""
    return (
        PAGE_HEAD.format(title=title, description=description)
        + body
        + PAGE_FOOT.format(generated_at=generated_at)
    )


def render_brand_page(brand_name: str, deals_by_metric: dict[str, list[dict]], generated_at: str) -> str:
    safe_name = html.escape(brand_name)
    title = f"{safe_name} Deals Ranked by Value | Eatry"
    description = f"Every active {safe_name} deal we can evaluate, ranked by protein-per-dollar, calories-per-dollar, and lean score."
    panels = render_metric_panels(deals_by_metric, show_brand=False)
    body = f"""
<main>
  <section class="page-hero">
    <div class="page-hero-inner">
      <p class="hero-eyebrow">{esc(brand_name)}</p>
      <h1>{esc(brand_name)} deals, ranked.</h1>
      <p class="hero-sub">Every {esc(brand_name)} deal we can evaluate, sorted by what you actually get for your money.</p>
      {render_toggle()}
    </div>
  </section>
  <section class="deals-section">
    <div class="deals-inner">
      {panels}
    </div>
  </section>
</main>
"""
    return (
        PAGE_HEAD.format(title=title, description=description)
        + body
        + PAGE_FOOT.format(generated_at=generated_at)
    )


def render_items_index(items_by_metric: dict[str, list[dict]], generated_at: str) -> str:
    title = "Fast Food Menu Items Ranked by Value | Eatry"
    description = "Every menu item we can rank across every chain we cover, by protein-per-dollar, calories-per-dollar, and lean score — not just items with an active deal."
    panels = render_item_metric_panels(items_by_metric, show_brand=True)
    body = f"""
<main>
  <section class="page-hero">
    <div class="page-hero-inner">
      <p class="hero-eyebrow">Updated daily</p>
      <h1>Every item we can rank, deal or no deal.</h1>
      <p class="hero-sub">The full menu, not just what's on promotion right now. <a href="/deals/">Looking for today's deals instead? &rarr;</a></p>
      {render_toggle()}
    </div>
  </section>
  <section class="deals-section">
    <div class="deals-inner">
      {panels}
    </div>
  </section>
</main>
"""
    return (
        PAGE_HEAD.format(title=title, description=description)
        + body
        + PAGE_FOOT.format(generated_at=generated_at)
    )


def render_item_brand_page(brand_name: str, items_by_metric: dict[str, list[dict]], generated_at: str) -> str:
    safe_name = html.escape(brand_name)
    title = f"{safe_name} Menu Ranked by Value | Eatry"
    description = f"Every {safe_name} menu item we can rank, by protein-per-dollar, calories-per-dollar, and lean score."
    panels = render_item_metric_panels(items_by_metric, show_brand=False)
    body = f"""
<main>
  <section class="page-hero">
    <div class="page-hero-inner">
      <p class="hero-eyebrow">{esc(brand_name)}</p>
      <h1>{esc(brand_name)} menu, ranked.</h1>
      <p class="hero-sub">Every {esc(brand_name)} item we can rank, sorted by what you actually get for your money.</p>
      {render_toggle()}
    </div>
  </section>
  <section class="deals-section">
    <div class="deals-inner">
      {panels}
    </div>
  </section>
</main>
"""
    return (
        PAGE_HEAD.format(title=title, description=description)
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
            <h3>{heading}</h3>
            <div class="option-price">
              <span class="now mono">{money(option["out_of_pocket"])}</span>
              {f'<span class="save mono">save {money(option["savings"])}</span>' if option.get("savings") else ""}
            </div>
          </div>
          {f'<p class="option-metrics mono">{metrics_row}</p>' if metrics_row else ""}
          <ul class="option-items">{items_html}</ul>
        </div>"""


def render_deal_detail_page(detail: dict, generated_at: str, *, brand_url_slug: str) -> str:
    options = sorted(
        detail["options"],
        key=lambda o: o["metrics"].get("protein_per_dollar") or 0,
        reverse=True,
    )
    # title/description feed straight into <title> text and a quoted meta
    # attribute -- both need real escaping since this text is scraped deal
    # copy, not something we wrote, and could contain '&', '"', etc.
    title = html.escape(f'{detail["raw_title"]} | {detail["brand_name"]} | Eatry')
    description = html.escape((detail["summary"] or detail["raw_title"])[:300])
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
      {options_html}
      <p class="detail-back"><a href="/deals/{brand_url_slug}/">&larr; All {esc(detail["brand_name"])} deals</a></p>
    </div>
  </section>
</main>
"""
    return (
        PAGE_HEAD.format(title=title, description=description)
        + body
        + PAGE_FOOT.format(generated_at=generated_at)
    )


def render_prose_page(*, title: str, description: str, body_html: str, generated_at: str) -> str:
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
        PAGE_HEAD.format(title=title, description=description)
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
      </ul>

      <h2>Where the numbers come from</h2>
      <p>Nutrition figures come from one of two places, and we label which on every item:</p>
      <ul>
        <li><strong>Confirmed</strong> &mdash; read directly from the chain's own published disclosure (their nutrition page, PDF, or the label their ordering site itself displays).</li>
        <li><strong>Estimated</strong> &mdash; a hand-verified third-party source, used only for chains that don't publish their own per-item nutrition. We check these against the chain's own displayed calorie count where one exists before trusting them.</li>
      </ul>
      <p>Prices and active deals are checked daily. A deal only gets ranked once we can tie it to a specific, priced menu item &mdash; a promo that just says "meal deals, starting at $5" with no named item stays listed but unranked, rather than us guessing.</p>

      <h2>What we don't do</h2>
      <p>We don't rank every deal a chain runs. Vague bundles, "build your own" offers, and promos with no stated price aren't structured into the ranking &mdash; we'd rather leave a number out than make one up.</p>

      <p>Want the full experience &mdash; location-aware search, saved deals, nearby restaurants? <a href="/app/">Open the app</a>.</p>
"""
    return render_prose_page(
        title="How Eatry Ranks Fast Food Deals | Eatry",
        description="How Eatry's protein-per-dollar, calories-per-dollar, and lean score rankings work, and where the nutrition and price data comes from.",
        body_html=body_html,
        generated_at=generated_at,
    )


def render_privacy(generated_at: str) -> str:
    body_html = f"""
      <h1>Privacy Policy</h1>
      <p class="prose-meta">Last updated {generated_at}</p>

      <p>Eatry ranks publicly available fast-food menu and price data. This page covers what we collect from you directly.</p>

      <h2>Account information</h2>
      <p>If you create an Eatry account, we store the email address and authentication details needed to sign you in, or the information Google provides if you sign in that way. We use this only to run your account &mdash; not for anything else.</p>

      <h2>Location</h2>
      <p>The app can use your device or browser location to find nearby restaurants and localize pricing. Location is used for that request and is not required to browse rankings &mdash; you can use Eatry without granting it.</p>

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
        description="What Eatry collects, why, and what we don't do with it.",
        body_html=body_html,
        generated_at=generated_at,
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
        description="The terms for using Eatry's website and app.",
        body_html=body_html,
        generated_at=generated_at,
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


DEALS_JS = """// Client-side metric toggle. All three metrics' tables are already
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
      panel.classList.toggle('active', panel.dataset.metric === metric);
    });
  });
});
"""


def main() -> None:
    from datetime import date

    generated_at = date.today().isoformat()
    conn = psycopg2.connect(load_database_url(), cursor_factory=psycopg2.extras.RealDictCursor)
    cur = conn.cursor()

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
        raw = fetch_deals(cur, metric=db_metric, brand_slugs=None, top_n=50)
        all_by_metric[key] = [format_deal(d, key) for d in raw]
        remember(all_by_metric[key])

    deals_dir = ROOT / "deals"
    deals_dir.mkdir(exist_ok=True)
    (deals_dir / "index.html").write_text(
        render_deals_index(all_by_metric, generated_at), encoding="utf-8"
    )
    print(f"wrote deals/index.html ({len(all_by_metric['protein'])} protein-ranked deals)")

    # ---- /deals/<brand> ----
    brands_with_deals = 0
    for db_slug, url_slug in BRAND_SLUGS.items():
        cur.execute("SELECT name FROM brands WHERE slug = %s", (db_slug,))
        row = cur.fetchone()
        if not row:
            print(f"skip {db_slug}: no such brand")
            continue
        brand_name = row["name"]

        by_metric: dict[str, list[dict]] = {}
        for db_metric, key, _, _ in METRICS:
            raw = fetch_deals(cur, metric=db_metric, brand_slugs=[db_slug], top_n=25)
            by_metric[key] = [format_deal(d, key) for d in raw]
            remember(by_metric[key])

        if not any(by_metric.values()):
            print(f"skip {db_slug}: zero evaluated deals")
            continue

        brand_dir = deals_dir / url_slug
        brand_dir.mkdir(exist_ok=True)
        (brand_dir / "index.html").write_text(
            render_brand_page(brand_name, by_metric, generated_at), encoding="utf-8"
        )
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
        detail_dir = deals_dir / loc["brand_url_slug"] / loc["deal_url_slug"]
        detail_dir.mkdir(parents=True, exist_ok=True)
        (detail_dir / "index.html").write_text(
            render_deal_detail_page(detail, generated_at, brand_url_slug=loc["brand_url_slug"]),
            encoding="utf-8",
        )
        written_details += 1
    print(f"wrote {written_details} deal detail pages")

    # ---- /items ----
    all_items_by_metric: dict[str, list[dict]] = {}
    for db_metric, key, _, _ in METRICS:
        raw = fetch_items(cur, metric=db_metric, brand_slugs=None, top_n=50)
        all_items_by_metric[key] = [format_item(i, key) for i in raw]

    items_dir = ROOT / "items"
    items_dir.mkdir(exist_ok=True)
    (items_dir / "index.html").write_text(
        render_items_index(all_items_by_metric, generated_at), encoding="utf-8"
    )
    print(f"wrote items/index.html ({len(all_items_by_metric['protein'])} protein-ranked items)")

    # ---- /items/<brand> ----
    brands_with_items = 0
    for db_slug, url_slug in BRAND_SLUGS.items():
        cur.execute("SELECT name FROM brands WHERE slug = %s", (db_slug,))
        row = cur.fetchone()
        if not row:
            continue
        brand_name = row["name"]

        by_metric: dict[str, list[dict]] = {}
        for db_metric, key, _, _ in METRICS:
            raw = fetch_items(cur, metric=db_metric, brand_slugs=[db_slug], top_n=50)
            by_metric[key] = [format_item(i, key) for i in raw]

        if not any(by_metric.values()):
            print(f"skip {db_slug}: zero rankable items")
            continue

        brand_dir = items_dir / url_slug
        brand_dir.mkdir(exist_ok=True)
        (brand_dir / "index.html").write_text(
            render_item_brand_page(brand_name, by_metric, generated_at), encoding="utf-8"
        )
        print(f"wrote items/{url_slug}/index.html ({len(by_metric['protein'])} items)")
        brands_with_items += 1
    print(f"{brands_with_items} brands with an items page")

    (ROOT / "deals.js").write_text(DEALS_JS, encoding="utf-8")
    print("wrote deals.js")

    # ---- / (homepage) ----
    (ROOT / "index.html").write_text(
        render_homepage(
            all_by_metric,
            total_deals=len(seen_deals),
            brand_count=brands_with_deals,
            generated_at=generated_at,
        ),
        encoding="utf-8",
    )
    print(f"wrote index.html ({len(seen_deals)} deals, {brands_with_deals} brands)")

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
        print(f"wrote {dirname}/index.html")

    conn.close()


if __name__ == "__main__":
    main()
