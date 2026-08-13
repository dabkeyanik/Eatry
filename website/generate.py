"""
website/generate.py — regenerates the live-data pages under website/deals/
from the production database.

Run manually (see website/README.md):

    cd website && python generate.py

Not wired into CI yet. Re-run and commit whenever you want the site's
numbers to catch up to the live database.

Only brands with at least one real (non-basket, auto_approved) evaluated
deal option get a page — a brand with zero gets nothing to show and would
just be a thin/empty page, worse for SEO than not existing.
"""
from __future__ import annotations

import html
import json
from pathlib import Path

import psycopg2
import psycopg2.extras

ROOT = Path(__file__).resolve().parent
BACKEND_ENV = ROOT.parent / "backend" / ".env"

METRICS = [
    ("protein_per_dollar", "protein", "Protein/$", "g/$"),
    ("calories_per_dollar", "calories", "Cals/$", "cal/$"),
    ("protein_per_calorie", "lean", "Lean", "cal/g"),
]

# db brand_slug -> (clean URL slug, display name). Only brands worth a page
# (see module docstring) need to be listed here; anything else is skipped.
BRAND_SLUGS = {
    "mcdonald_s": "mcdonalds",
    "wendy_s": "wendys",
    "taco_bell": "taco-bell",
    "sonic_drive_in": "sonic",
    "jack_in_the_box": "jack-in-the-box",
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
    return f"""
      <tr>
        <td class="col-rank mono">{deal["brand_rank"] if not show_brand else deal["rank"]}</td>
        <td class="col-deal">
          <p class="row-title">{esc(deal["title"])}</p>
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


def render_toggle() -> str:
    buttons = "\n".join(
        f'<button type="button" data-metric="{key}" class="{"active" if key == "protein" else ""}">{label}</button>'
        for _, key, label, _ in METRICS
    )
    return f'<div class="metric-toggle" role="group" aria-label="Rank by metric">{buttons}</div>'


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
      <li><a href="/deals">Deals</a></li>
      <li><a href="/deals/mcdonalds">McDonald's</a></li>
      <li><a href="/about">About</a></li>
    </ul>
    <a class="btn btn-ink" href="https://eatry-web.onrender.com">Open app ↗</a>
  </div>
</header>
"""

PAGE_FOOT = """
<footer class="site-footer">
  <div class="footer-inner">
    <a class="wordmark" href="/">eat<span>ry</span></a>
    <ul class="footer-links">
      <li><a href="/deals">Deals</a></li>
      <li><a href="/about">How it works</a></li>
      <li><a href="/privacy">Privacy</a></li>
      <li><a href="/terms">Terms</a></li>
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
      <p class="hero-sub">Sorted by what you actually get for your money &mdash; not what's advertised as a "deal."</p>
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
    title = f"{brand_name} Deals Ranked by Value | Eatry"
    description = f"Every active {brand_name} deal we can evaluate, ranked by protein-per-dollar, calories-per-dollar, and lean score."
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

      <p>Want the full experience &mdash; location-aware search, saved deals, nearby restaurants? <a href="https://eatry-web.onrender.com">Open the app</a>.</p>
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

    # ---- /deals ----
    all_by_metric: dict[str, list[dict]] = {}
    for db_metric, key, _, _ in METRICS:
        raw = fetch_deals(cur, metric=db_metric, brand_slugs=None, top_n=50)
        all_by_metric[key] = [format_deal(d, key) for d in raw]

    deals_dir = ROOT / "deals"
    deals_dir.mkdir(exist_ok=True)
    (deals_dir / "index.html").write_text(
        render_deals_index(all_by_metric, generated_at), encoding="utf-8"
    )
    print(f"wrote deals/index.html ({len(all_by_metric['protein'])} protein-ranked deals)")

    # ---- /deals/<brand> ----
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

        if not any(by_metric.values()):
            print(f"skip {db_slug}: zero evaluated deals")
            continue

        brand_dir = deals_dir / url_slug
        brand_dir.mkdir(exist_ok=True)
        (brand_dir / "index.html").write_text(
            render_brand_page(brand_name, by_metric, generated_at), encoding="utf-8"
        )
        print(f"wrote deals/{url_slug}/index.html ({len(by_metric['protein'])} deals)")

    (ROOT / "deals.js").write_text(DEALS_JS, encoding="utf-8")
    print("wrote deals.js")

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
