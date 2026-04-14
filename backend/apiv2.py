"""
apiv2.py — Foodeals REST API v2

New deal-evaluation endpoints backed by deal_evaluated_options.
Existing api.py is untouched; this file can run independently:

    uvicorn apiv2:app --reload --port 8001
"""

from __future__ import annotations

import re
from contextlib import contextmanager, asynccontextmanager

from fastapi import FastAPI, Query, HTTPException, Depends, Request, Security
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address
from starlette.middleware.base import BaseHTTPMiddleware

import auth
import config
import db
from logger import get_logger, log_requests

log = get_logger("foodeals.apiv2")

# ── rate limiter ──────────────────────────────────────────────────────────────

limiter = Limiter(key_func=get_remote_address)


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_pool()
    log.info(f"Foodeals API v2 started — CORS origins: {config.ALLOWED_ORIGINS}")
    yield
    db.close_pool()


app = FastAPI(title="Foodeals API v2", version="2.0.0", lifespan=lifespan)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(BaseHTTPMiddleware, dispatch=log_requests)
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── db helper ─────────────────────────────────────────────────────────────────

@contextmanager
def get_db():
    con = db.get_connection()
    try:
        yield con
    finally:
        db.release_connection(con)


# ── metric mapping ────────────────────────────────────────────────────────────
# Values are column references used verbatim in SQL — never taken from user input.

METRIC_COLS: dict[str, str] = {
    "protein_per_dollar":  "deo.protein_per_dollar",
    "calories_per_dollar": "deo.calories_per_dollar",
    "protein_per_calorie": "deo.protein_per_calorie",
}

DEFAULT_METRIC = "protein_per_dollar"


# ── deal title normalizer ─────────────────────────────────────────────────────

_PRICE_PREFIX_RE = re.compile(r"^\$(\d+(?:\.\d{1,2})?)\s+")
_AMP_RE          = re.compile(r"\s+&\s+")


def normalize_deal_title(title: str, deal_type: str) -> str:
    """Return a human-readable deal title normalised by deal type.

    Raw titles from scrapers are inconsistently formatted:
      "$3.99 2 Whopper Jr. & 2 Small Fries"  →  "2 Whopper Jr. + 2 Small Fries — $3.99"
      "BOGO Whopper Jr."                      →  "Buy 1 Get 1: Whopper Jr."
    All other types get whitespace/separator cleanup only.
    """
    title = re.sub(r"\s+", " ", title).strip()

    if deal_type in ("fixed_price", "bundle_price"):
        m = _PRICE_PREFIX_RE.match(title)
        if m:
            price = m.group(1)
            body  = _AMP_RE.sub(" + ", title[m.end():]).strip()
            return f"{body} — ${price}"

    if deal_type == "bogo":
        body = re.sub(r"(?i)^bogo\s+", "", title).strip()
        return f"Buy 1 Get 1: {body}"

    # free_item, add_on_price, basket_optimization, loyalty_*, other
    return _AMP_RE.sub(" + ", title)


# ── pydantic models ───────────────────────────────────────────────────────────

class BrandInfo(BaseModel):
    slug: str
    name: str


class DealMetrics(BaseModel):
    protein_per_dollar:  float | None
    calories_per_dollar: float | None
    protein_per_calorie: float | None


class DealRanks(BaseModel):
    overall: int  # rank across all active evaluated deals by chosen metric
    brand:   int  # rank within the same brand by chosen metric


class DealSummary(BaseModel):
    """One row in a ranked deals list — best evaluated option per deal."""
    deal_id:            str
    option_id:          str
    title:              str         # normalised
    raw_title:          str         # original from DB
    option_label:       str | None  # e.g. "21x 4 Pc. Nuggets @ $0.99"
    brand:              BrandInfo
    deal_type:          str
    requires_app:       bool
    requires_loyalty:   bool
    out_of_pocket:      float | None
    regular_price:      float | None
    savings:            float | None
    total_calories:     float | None
    total_protein_g:    float | None
    metrics:            DealMetrics
    ranks:              DealRanks
    confidence_score:   float | None
    completeness_score: float | None


class DealItem(BaseModel):
    name:       str
    role:       str
    quantity:   int
    unit_price: float | None
    calories:   float | None
    protein_g:  float | None


class DealOption(BaseModel):
    """A single evaluated option within a deal (deals can have many options)."""
    option_id:          str
    option_label:       str | None
    out_of_pocket:      float | None
    regular_price:      float | None
    savings:            float | None
    total_calories:     float | None
    total_protein_g:    float | None
    metrics:            DealMetrics
    ranks:              DealRanks   # global rank of this specific option
    items:              list[DealItem]


class DealDetail(BaseModel):
    deal_id:              str
    title:                str
    raw_title:            str
    brand:                BrandInfo
    deal_type:            str
    requires_app:         bool
    requires_loyalty:     bool
    min_purchase_amount:  float | None
    summary:              str | None
    options:              list[DealOption]


class TopDealsResponse(BaseModel):
    metric:      str
    total_shown: int
    offset:      int
    results:     list[DealSummary]


# ── SQL builders ──────────────────────────────────────────────────────────────

def _top_deals_sql(metric_col: str) -> str:
    """Build the ranked top-deals query.

    Strategy:
      1. best_options CTE — picks the single best evaluated option per deal
         (DISTINCT ON deal_id ordered by metric DESC).
      2. ranked CTE — adds rank_overall and rank_brand via window functions
         over the full best_options set (before any user filters), so ranks
         are always globally consistent regardless of filter params.
      3. Outer SELECT — applies brand / deal_type / requires_app filters and
         paginates.

    metric_col comes from METRIC_COLS — it is never user-supplied.
    All user values are passed as %(name)s parameters.
    """
    return f"""
        WITH best_options AS (
            SELECT DISTINCT ON (d.id)
                d.id                                AS deal_id,
                d.title                             AS raw_title,
                d.deal_type,
                d.requires_app,
                d.requires_loyalty,
                b.slug                              AS brand_slug,
                b.name                              AS brand_name,
                deo.id                              AS option_id,
                deo.option_label,
                deo.estimated_out_of_pocket_amount  AS out_of_pocket,
                deo.regular_menu_total_amount       AS regular_price,
                deo.estimated_savings_amount        AS savings,
                deo.total_calories,
                deo.total_protein_g,
                deo.protein_per_dollar,
                deo.calories_per_dollar,
                deo.protein_per_calorie,
                deo.confidence_score,
                deo.completeness_score,
                {metric_col}                        AS metric_value
            FROM deal_evaluated_options deo
            JOIN deals  d ON d.id = deo.deal_id
            JOIN brands b ON b.id = d.brand_id
            WHERE d.status = 'active'
              AND {metric_col} IS NOT NULL
            ORDER BY d.id, {metric_col} DESC NULLS LAST
        ),
        ranked AS (
            SELECT *,
                RANK() OVER (
                    ORDER BY metric_value DESC NULLS LAST
                )                                               AS rank_overall,
                RANK() OVER (
                    PARTITION BY brand_slug
                    ORDER BY metric_value DESC NULLS LAST
                )                                               AS rank_brand
            FROM best_options
        )
        SELECT * FROM ranked
        WHERE (%(brand_slugs)s IS NULL OR brand_slug  = ANY(%(brand_slugs)s))
          AND (%(deal_types)s  IS NULL OR deal_type   = ANY(%(deal_types)s))
          AND (%(requires_app)s IS NULL OR requires_app = %(requires_app)s)
        ORDER BY rank_overall
        LIMIT %(top_n)s OFFSET %(offset)s
    """


def _detail_options_sql(metric_col: str) -> str:
    """Return all evaluated options for a deal with globally-computed ranks.

    global_ranks CTE computes rank_overall and rank_brand over every active
    evaluated option in the DB — so each option's rank reflects its true
    position against all options, not just siblings within the same deal.
    """
    return f"""
        WITH global_ranks AS (
            SELECT
                deo.id       AS option_id,
                deo.deal_id,
                RANK() OVER (
                    ORDER BY {metric_col} DESC NULLS LAST
                )            AS rank_overall,
                RANK() OVER (
                    PARTITION BY d.brand_id
                    ORDER BY {metric_col} DESC NULLS LAST
                )            AS rank_brand
            FROM deal_evaluated_options deo
            JOIN deals d ON d.id = deo.deal_id
            WHERE d.status = 'active'
              AND {metric_col} IS NOT NULL
        )
        SELECT
            gr.option_id,
            gr.rank_overall,
            gr.rank_brand,
            deo.option_label,
            deo.estimated_out_of_pocket_amount  AS out_of_pocket,
            deo.regular_menu_total_amount       AS regular_price,
            deo.estimated_savings_amount        AS savings,
            deo.total_calories,
            deo.total_protein_g,
            deo.protein_per_dollar,
            deo.calories_per_dollar,
            deo.protein_per_calorie
        FROM global_ranks gr
        JOIN deal_evaluated_options deo ON deo.id = gr.option_id
        WHERE gr.deal_id = %(deal_id)s
        ORDER BY gr.rank_overall
    """


# ── row → model helpers ───────────────────────────────────────────────────────

def _to_deal_summary(row: dict) -> DealSummary:
    return DealSummary(
        deal_id=str(row["deal_id"]),
        option_id=str(row["option_id"]),
        title=normalize_deal_title(row["raw_title"], row["deal_type"]),
        raw_title=row["raw_title"],
        option_label=row.get("option_label"),
        brand=BrandInfo(slug=row["brand_slug"], name=row["brand_name"]),
        deal_type=row["deal_type"],
        requires_app=bool(row["requires_app"]),
        requires_loyalty=bool(row.get("requires_loyalty", False)),
        out_of_pocket=row.get("out_of_pocket"),
        regular_price=row.get("regular_price"),
        savings=row.get("savings"),
        total_calories=row.get("total_calories"),
        total_protein_g=row.get("total_protein_g"),
        metrics=DealMetrics(
            protein_per_dollar=row.get("protein_per_dollar"),
            calories_per_dollar=row.get("calories_per_dollar"),
            protein_per_calorie=row.get("protein_per_calorie"),
        ),
        ranks=DealRanks(
            overall=int(row["rank_overall"]),
            brand=int(row["rank_brand"]),
        ),
        confidence_score=row.get("confidence_score"),
        completeness_score=row.get("completeness_score"),
    )


def _to_deal_option(row: dict, items: list[DealItem]) -> DealOption:
    return DealOption(
        option_id=str(row["option_id"]),
        option_label=row.get("option_label"),
        out_of_pocket=row.get("out_of_pocket"),
        regular_price=row.get("regular_price"),
        savings=row.get("savings"),
        total_calories=row.get("total_calories"),
        total_protein_g=row.get("total_protein_g"),
        metrics=DealMetrics(
            protein_per_dollar=row.get("protein_per_dollar"),
            calories_per_dollar=row.get("calories_per_dollar"),
            protein_per_calorie=row.get("protein_per_calorie"),
        ),
        ranks=DealRanks(
            overall=int(row["rank_overall"]),
            brand=int(row["rank_brand"]),
        ),
        items=items,
    )


# ── endpoints ─────────────────────────────────────────────────────────────────

@app.get("/v2/health")
def health():
    return {"status": "ok", "version": "2"}


@app.get("/v2/brands")
def list_brands(user: dict = Depends(auth.get_current_user)):
    """List all tracked brands."""
    with get_db() as con:
        with con.cursor() as cur:
            cur.execute("SELECT id, slug, name, category FROM brands ORDER BY name")
            rows = cur.fetchall()
    return [dict(r) for r in rows]


@app.get("/v2/deals/top", response_model=TopDealsResponse)
@limiter.limit("30/minute")
def get_top_deals(
    request: Request,
    metric: str = Query(
        DEFAULT_METRIC,
        description="Ranking metric: protein_per_dollar | calories_per_dollar | protein_per_calorie",
    ),
    brand_slugs: str | None = Query(
        None,
        description="Comma-separated brand slugs to filter, e.g. burger_king,wendys",
    ),
    deal_types: str | None = Query(
        None,
        description="Comma-separated deal types, e.g. fixed_price,free_item,bogo",
    ),
    requires_app: bool | None = Query(
        None,
        description="true = app-only deals, false = no-app deals, omit = all",
    ),
    location_id: str | None = Query(
        None,
        description="Reserved — location proximity filter (not yet active)",
    ),
    top_n: int = Query(10, ge=1, le=50, description="Results per page"),
    offset: int = Query(0, ge=0, description="Pagination offset"),
    user: dict = Depends(auth.get_current_user),
):
    """Return the top N evaluated deals ranked by a nutrition/price metric.

    Ranks are computed across ALL active deals before filters are applied,
    so rank_overall and rank_brand are globally consistent.
    Each deal is represented by its single best evaluated option.
    """
    if metric not in METRIC_COLS:
        raise HTTPException(400, detail=f"metric must be one of: {', '.join(METRIC_COLS)}")

    brand_list = [s.strip() for s in brand_slugs.split(",")] if brand_slugs else None
    type_list  = [s.strip() for s in deal_types.split(",")]  if deal_types  else None

    with get_db() as con:
        with con.cursor() as cur:
            cur.execute(
                _top_deals_sql(METRIC_COLS[metric]),
                {
                    "brand_slugs":  brand_list,
                    "deal_types":   type_list,
                    "requires_app": requires_app,
                    "top_n":        top_n,
                    "offset":       offset,
                },
            )
            rows = [dict(r) for r in cur.fetchall()]

    return TopDealsResponse(
        metric=metric,
        total_shown=len(rows),
        offset=offset,
        results=[_to_deal_summary(r) for r in rows],
    )


@app.get("/v2/deals/{deal_id}", response_model=DealDetail)
@limiter.limit("60/minute")
def get_deal_detail(
    request: Request,
    deal_id: str,
    metric: str = Query(
        DEFAULT_METRIC,
        description="Metric used to rank options and compute global ranks",
    ),
    user: dict = Depends(auth.get_current_user),
):
    """Return full detail for a deal including all evaluated options and their items.

    Each option's rank_overall and rank_brand reflect its position among ALL
    evaluated options in the DB (not just siblings within this deal).
    """
    if metric not in METRIC_COLS:
        raise HTTPException(400, detail=f"metric must be one of: {', '.join(METRIC_COLS)}")

    deal_sql = """
        SELECT d.id, d.title, d.deal_type, d.requires_app, d.requires_loyalty,
               d.min_purchase_amount, d.summary,
               b.slug AS brand_slug, b.name AS brand_name
        FROM deals d
        JOIN brands b ON b.id = d.brand_id
        WHERE d.id = %(deal_id)s AND d.status = 'active'
    """

    items_sql = """
        SELECT
            deoi.deal_evaluated_option_id,
            COALESCE(mi.name, deoi.item_name_text) AS name,
            deoi.item_role                          AS role,
            deoi.quantity,
            deoi.unit_price_amount                  AS unit_price,
            deoi.calories,
            deoi.protein_g
        FROM deal_evaluated_option_items deoi
        LEFT JOIN menu_items mi ON mi.id = deoi.menu_item_id
        WHERE deoi.deal_evaluated_option_id = ANY(%(option_ids)s)
        ORDER BY deoi.deal_evaluated_option_id, deoi.id
    """

    with get_db() as con:
        with con.cursor() as cur:
            cur.execute(deal_sql, {"deal_id": deal_id})
            deal_row = cur.fetchone()
            if not deal_row:
                raise HTTPException(404, detail="Deal not found")
            deal_row = dict(deal_row)

            cur.execute(_detail_options_sql(METRIC_COLS[metric]), {"deal_id": deal_id})
            option_rows = [dict(r) for r in cur.fetchall()]

            if not option_rows:
                raise HTTPException(404, detail="No evaluated options for this deal")

            option_ids = [str(r["option_id"]) for r in option_rows]
            cur.execute(items_sql, {"option_ids": option_ids})
            item_rows = [dict(r) for r in cur.fetchall()]

    # Group items by option_id
    items_by_option: dict[str, list[DealItem]] = {}
    for item in item_rows:
        key = str(item["deal_evaluated_option_id"])
        items_by_option.setdefault(key, []).append(
            DealItem(
                name=item["name"] or "",
                role=item["role"] or "",
                quantity=int(item.get("quantity") or 1),
                unit_price=item.get("unit_price"),
                calories=item.get("calories"),
                protein_g=item.get("protein_g"),
            )
        )

    options = [
        _to_deal_option(r, items_by_option.get(str(r["option_id"]), []))
        for r in option_rows
    ]

    return DealDetail(
        deal_id=str(deal_row["id"]),
        title=normalize_deal_title(deal_row["title"], deal_row["deal_type"]),
        raw_title=deal_row["title"],
        brand=BrandInfo(slug=deal_row["brand_slug"], name=deal_row["brand_name"]),
        deal_type=deal_row["deal_type"],
        requires_app=bool(deal_row["requires_app"]),
        requires_loyalty=bool(deal_row.get("requires_loyalty", False)),
        min_purchase_amount=deal_row.get("min_purchase_amount"),
        summary=deal_row.get("summary"),
        options=options,
    )


@app.get("/v2/brands/{slug}/deals", response_model=TopDealsResponse)
@limiter.limit("30/minute")
def get_brand_deals(
    request: Request,
    slug: str,
    metric: str = Query(DEFAULT_METRIC, description="Ranking metric"),
    deal_types: str | None = Query(None, description="Comma-separated deal types"),
    requires_app: bool | None = Query(None),
    location_id: str | None = Query(None, description="Reserved — not yet active"),
    top_n: int = Query(10, ge=1, le=50),
    offset: int = Query(0, ge=0),
    user: dict = Depends(auth.get_current_user),
):
    """Return top evaluated deals for a single brand.

    rank_overall and rank_brand are still computed globally across all brands,
    so you can compare a brand's deals against the full market.
    """
    if metric not in METRIC_COLS:
        raise HTTPException(400, detail=f"metric must be one of: {', '.join(METRIC_COLS)}")

    type_list = [s.strip() for s in deal_types.split(",")] if deal_types else None

    with get_db() as con:
        with con.cursor() as cur:
            cur.execute(
                _top_deals_sql(METRIC_COLS[metric]),
                {
                    "brand_slugs":  [slug],
                    "deal_types":   type_list,
                    "requires_app": requires_app,
                    "top_n":        top_n,
                    "offset":       offset,
                },
            )
            rows = [dict(r) for r in cur.fetchall()]

    if not rows:
        raise HTTPException(404, detail=f"No evaluated deals found for brand '{slug}'")

    return TopDealsResponse(
        metric=metric,
        total_shown=len(rows),
        offset=offset,
        results=[_to_deal_summary(r) for r in rows],
    )

#-- auth --

# ── request / response models ─────────────────────────────────────────────────

class AuthRequest(BaseModel):
    email: str
    password: str


class RefreshRequest(BaseModel):
    refresh_token: str

# ── auth endpoints (public) ───────────────────────────────────────────────────

@app.post("/auth/signup", status_code=201)
@limiter.limit("5/minute")
def signup(request: Request, body: AuthRequest):
    """Create a new user account."""
    return auth.supabase_signup(body.email, body.password)


@app.post("/auth/login")
@limiter.limit("10/minute")
def login(request: Request, body: AuthRequest):
    """Login and receive a JWT access token and refresh token."""
    data = auth.supabase_login(body.email, body.password)
    return {
        "access_token":  data["access_token"],
        "refresh_token": data["refresh_token"],
        "token_type":    "bearer",
        "expires_in":    data.get("expires_in"),
    }


@app.post("/auth/refresh")
@limiter.limit("20/minute")
def refresh(request: Request, body: RefreshRequest):
    """Exchange a refresh token for a new access token."""
    data = auth.supabase_refresh(body.refresh_token)
    return {
        "access_token":  data["access_token"],
        "refresh_token": data["refresh_token"],
        "token_type":    "bearer",
        "expires_in":    data.get("expires_in"),
    }


@app.post("/auth/logout", status_code=204)
def logout(credentials: auth.HTTPAuthorizationCredentials = Security(auth.security)):
    """Invalidate the current session."""
    auth.supabase_logout(credentials.credentials)
    return None


# ── health check (public) ─────────────────────────────────────────────────────

@app.get("/health")
def health():
    """Returns 200 if the server is running."""
    return {"status": "ok"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("apiv2:app", host="0.0.0.0", port=8001, reload=True)
