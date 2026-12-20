"""
api.py — Foodeals REST API
Run with: uvicorn api:app --reload
"""

import math
import re
import time
from contextlib import contextmanager, asynccontextmanager
from fastapi import FastAPI, Query, HTTPException, Depends, Request, Security
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from pydantic import BaseModel
import httpx
import config
import db
import auth
from logger import get_logger, log_requests
from apiv2 import (
    DEFAULT_METRIC as EVALUATED_DEALS_DEFAULT_METRIC,
    METRIC_COLS as EVALUATED_DEALS_METRIC_COLS,
    BrandInfo as EvaluatedBrandInfo,
    DealItem as EvaluatedDealItem,
    TopDealsResponse,
    DealDetail as EvaluatedDealDetail,
    _coupon_links_from_raw_attributes as evaluated_coupon_links_from_raw_attributes,
    _top_deals_sql as evaluated_deals_top_sql,
    _detail_options_sql as evaluated_deal_options_sql,
    _to_deal_summary as to_evaluated_deal_summary,
    _to_deal_option as to_evaluated_deal_option,
)
from social import router as social_router

log = get_logger("foodeals.api")

# ── rate limiter ──────────────────────────────────────────────────────────────
limiter = Limiter(key_func=get_remote_address)


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_pool()
    log.info(f"Foodeals API started — CORS origins: {config.ALLOWED_ORIGINS}")
    yield
    db.close_pool()


app = FastAPI(title="Foodeals API", version="1.0.0", lifespan=lifespan)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# ── social routes ─────────────────────────────────────────────────────────────
app.include_router(social_router)


# ── middleware ────────────────────────────────────────────────────────────────
app.add_middleware(BaseHTTPMiddleware, dispatch=log_requests)
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── helpers ───────────────────────────────────────────────────────────────────

@contextmanager
def get_db():
    """Borrow a connection from the pool and return it when done."""
    con = db.get_connection()
    try:
        yield con
    finally:
        db.release_connection(con)


def sanitize_food(food: str | None) -> str | None:
    """Strip non-alphanumeric characters and cap length. Returns None if no query provided."""
    if food is None:
        return None
    food = re.sub(r"[^\w\s]", "", food).strip()
    if not food:
        raise HTTPException(status_code=400, detail="Invalid food search term")
    return food[:100]


METRICS = {
    "protein":      "ROUND(n.protein_g / po.price_amount, 2)",
    "calories":     "ROUND(n.calories / po.price_amount, 2)",
    "lean_protein": "ROUND(n.protein_g * 100.0 / (po.price_amount * n.calories), 3)",
}

METRIC_LABELS = {
    "protein":      "protein_per_dollar",
    "calories":     "calories_per_dollar",
    "lean_protein": "lean_protein_score",
}

_nearby_cache: dict[tuple[float, float, int, int, str, str], tuple[float, list[dict]]] = {}


def _normalize_name(value: str) -> str:
    return re.sub(r"[^a-z0-9\s]", "", value.lower()).strip()


def _known_brand_rows() -> list[dict]:
    with get_db() as con:
        with con.cursor() as cur:
            cur.execute("SELECT slug, name FROM brands ORDER BY LENGTH(name) DESC")
            rows = cur.fetchall()
    return [
        {"slug": r["slug"], "name": r["name"]}
        for r in rows
        if r.get("name") and r.get("slug")
    ]


def _match_brand(place_name: str, brands: list[dict]) -> dict | None:
    normalized_place = _normalize_name(place_name)
    for brand in brands:
        normalized_brand = _normalize_name(brand["name"])
        if not normalized_brand:
            continue
        if normalized_brand in normalized_place:
            return brand
        if len(normalized_place) >= 5 and normalized_place in normalized_brand:
            return brand
    return None


def _build_address(tags: dict) -> str | None:
    addr_full = str(tags.get("addr:full") or "").strip()
    if addr_full:
        return addr_full

    street_number = str(tags.get("addr:housenumber") or "").strip()
    street_name = str(tags.get("addr:street") or "").strip()
    city = str(tags.get("addr:city") or "").strip()
    state = str(tags.get("addr:state") or "").strip()
    postcode = str(tags.get("addr:postcode") or "").strip()

    line1 = " ".join(part for part in [street_number, street_name] if part).strip()
    line2 = ", ".join(part for part in [city, state, postcode] if part).strip()

    parts = [part for part in [line1, line2] if part]
    if not parts:
        return None
    return ", ".join(parts)


def _keyword_score(keyword: str | None, place_name: str, brand_name: str) -> int:
    normalized_keyword = _normalize_name(keyword or "")
    if not normalized_keyword:
        return 0

    normalized_place = _normalize_name(place_name)
    normalized_brand = _normalize_name(brand_name)

    if normalized_keyword == normalized_brand:
        return 3
    if normalized_keyword in normalized_brand:
        return 2
    if normalized_keyword in normalized_place:
        return 1
    return 0


def _bbox_from_radius(latitude: float, longitude: float, radius_m: int) -> tuple[float, float, float, float]:
    lat_delta = radius_m / 111320.0
    lon_divisor = max(111320.0 * math.cos(math.radians(latitude)), 1e-6)
    lon_delta = radius_m / lon_divisor
    return (
        longitude - lon_delta,
        latitude - lat_delta,
        longitude + lon_delta,
        latitude + lat_delta,
    )


def _postpass_query(min_lon: float, min_lat: float, max_lon: float, max_lat: float) -> str:
    return f"""
SELECT osm_id, osm_type, tags, st_centroid(geom)
FROM postpass_pointpolygon
WHERE tags->>'amenity' IN ('restaurant', 'fast_food')
  AND geom && st_makeenvelope({min_lon}, {min_lat}, {max_lon}, {max_lat}, 4326)
""".strip()


def _post_postpass(sql: str) -> dict:
    try:
        resp = httpx.get(
            config.POSTPASS_API_URL,
            params={"data": sql, "options[pretty]": "false"},
            timeout=20.0,
        )
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Nearby lookup provider error ({exc.__class__.__name__})",
        ) from exc

    if resp.status_code != 200:
        raise HTTPException(
            status_code=502,
            detail=f"Nearby lookup provider error (HTTP {resp.status_code})",
        )
    return resp.json()


def _fetch_nearby_restaurants_from_postpass(
    latitude: float,
    longitude: float,
    radius_m: int,
    limit: int,
    keyword: str | None = None,
    target_brands: list[str] | None = None,
) -> list[dict]:
    known_brands = _known_brand_rows()
    if target_brands:
        normalized_targets = {_normalize_name(b) for b in target_brands if b.strip()}
        match_brands = [
            brand for brand in known_brands
            if _normalize_name(brand["name"]) in normalized_targets
        ]
    else:
        match_brands = known_brands

    brand_cache_key = ",".join(sorted(brand["slug"] for brand in match_brands))
    keyword_key = _normalize_name(keyword or "")
    cache_key = (
        round(latitude, 3),
        round(longitude, 3),
        radius_m,
        limit,
        brand_cache_key,
        keyword_key,
    )
    cached = _nearby_cache.get(cache_key)
    now = time.time()
    if cached and cached[0] > now:
        return cached[1]

    min_lon, min_lat, max_lon, max_lat = _bbox_from_radius(latitude, longitude, radius_m)
    payload = _post_postpass(_postpass_query(min_lon, min_lat, max_lon, max_lat))
    features = payload.get("features", [])
    out: list[dict] = []
    matched_deals_count = 0
    seen: set[tuple[str, int, int]] = set()

    for feature in features:
        props = feature.get("properties") or {}
        tags = props.get("tags") or {}
        name = str(tags.get("name") or "").strip()
        if not name:
            continue

        geometry = feature.get("geometry") or {}
        coords = geometry.get("coordinates") or []
        lon = coords[0] if len(coords) >= 2 else None
        lat = coords[1] if len(coords) >= 2 else None
        if lat is None or lon is None:
            continue

        brand_row = _match_brand(name, match_brands)
        if brand_row is None:
            continue

        display_brand = brand_row["name"]
        brand_slug = brand_row["slug"]
        has_deals = True
        if has_deals:
            matched_deals_count += 1

        key = (
            _normalize_name(display_brand),
            int(float(lat) * 10000),
            int(float(lon) * 10000),
        )
        if key in seen:
            continue
        seen.add(key)

        out.append(
            {
                "name": name,
                "brand": display_brand,
                "brand_slug": brand_slug,
                "has_deals": has_deals,
                "address": _build_address(tags),
                "latitude": float(lat),
                "longitude": float(lon),
                "_keyword_score": _keyword_score(keyword_key, name, display_brand),
            }
        )

    if keyword_key:
        out.sort(key=lambda r: r.get("_keyword_score", 0), reverse=True)

    for row in out:
        row.pop("_keyword_score", None)

    out = out[:limit]

    log.info(
        "Nearby lookup complete lat=%s lon=%s radius_m=%s keyword=%r total=%s with_tracked_deals=%s",
        latitude,
        longitude,
        radius_m,
        keyword,
        len(out),
        matched_deals_count,
    )

    _nearby_cache[cache_key] = (now + config.NEARBY_CACHE_TTL_SECONDS, out)
    return out


def query_deals(
    food: str | None,
    metric: str,
    top_n: int,
    offset: int,
    brand: str | None = None,
) -> list[dict]:
    value_col = METRICS[metric]
    params: dict[str, str | int] = {
        "top_n": top_n,
        "offset": offset,
    }

    food_clause = ""
    if food:
        food_clause = """
              AND (
                mi.name        ILIKE %(q)s
                OR b.name      ILIKE %(q)s
                OR mi.category ILIKE %(q)s
                OR mi.description ILIKE %(q)s
              )"""
        params["q"] = f"%{food}%"

    brand_clause = ""
    if brand:
        brand_clause = " AND b.name ILIKE %(brand_q)s"
        params["brand_q"] = f"%{brand}%"

    sql = f"""
        SELECT item, brand, app, platform_slug, store_external_id, listing_url,
               price, calories, protein_g, carbs_g, fat_g,
               value_score, cost_per_protein_g
        FROM (
            SELECT DISTINCT ON (mi.id)
                mi.name             AS item,
                b.name              AS brand,
                p.name              AS app,
                p.slug              AS platform_slug,
                lpl.external_id     AS store_external_id,
                lpl.listing_url     AS listing_url,
                po.price_amount     AS price,
                n.calories          AS calories,
                n.protein_g         AS protein_g,
                n.carbs_g           AS carbs_g,
                n.fat_g             AS fat_g,
                {value_col}         AS value_score,
                ROUND(po.price_amount / NULLIF(n.protein_g, 0), 3) AS cost_per_protein_g
            FROM menu_items mi
            JOIN brands b ON b.id = mi.brand_id
            JOIN menu_item_price_observations po ON po.menu_item_id = mi.id
            JOIN menu_item_nutrition n ON n.menu_item_id = mi.id
            LEFT JOIN platforms p ON p.id = po.platform_id
            LEFT JOIN location_platform_listings lpl
                ON lpl.location_id = po.location_id
               AND lpl.platform_id = po.platform_id
            WHERE po.price_amount > 0
              AND n.calories > 0
              AND mi.is_food = TRUE
              AND mi.item_kind NOT IN ('sauce', 'beverage', 'shake')
              {food_clause}
              {brand_clause}
            ORDER BY mi.id, po.observed_at DESC
        ) deduped
        ORDER BY value_score DESC
        LIMIT %(top_n)s OFFSET %(offset)s
    """

    with get_db() as con:
        with con.cursor() as cur:
            cur.execute(sql, params)
            rows = cur.fetchall()
    return [dict(r) for r in rows]


# ── request / response models ─────────────────────────────────────────────────

class AuthRequest(BaseModel):
    email: str
    password: str


class RefreshRequest(BaseModel):
    refresh_token: str


class Deal(BaseModel):
    rank: int
    item: str
    brand: str
    app: str | None = None
    platform_slug: str | None = None
    store_external_id: str | None = None
    listing_url: str | None = None
    price: float
    calories: float | None
    protein_g: float | None
    carbs_g: float | None
    fat_g: float | None
    value_score: float
    metric: str
    cost_per_protein_g: float | None


class DealsResponse(BaseModel):
    food_query: str
    metric: str
    offset: int
    results: list[Deal]


class NearbyRestaurant(BaseModel):
    name: str
    brand: str
    brand_slug: str | None = None
    has_deals: bool
    address: str | None = None
    latitude: float
    longitude: float


class NearbyRestaurantsResponse(BaseModel):
    latitude: float
    longitude: float
    radius_m: int
    count: int
    restaurants: list[NearbyRestaurant]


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


# ── protected endpoints ───────────────────────────────────────────────────────

@app.get("/deals", response_model=DealsResponse)
@limiter.limit("30/minute")
def get_deals(
    request: Request,
    food: str | None = Query(None, description="Food to search for (e.g. 'chicken', 'burger'). Omit to browse all deals."),
    metric: str = Query("protein", description="Ranking metric: 'protein', 'calories', or 'lean_protein'"),
    top_n: int = Query(3, ge=1, le=20, description="Number of results to return"),
    offset: int = Query(0, ge=0, description="Number of results to skip"),
    brand: str | None = Query(None, description="Optional brand filter"),
    user: dict = Depends(auth.get_current_user),
):
    """Return the top N deals for a food query, ranked by protein/$ or calories/$."""
    if metric not in METRICS:
        raise HTTPException(status_code=400, detail=f"metric must be one of: {', '.join(METRICS)}")

    food = sanitize_food(food)
    log.info(
        "Deal search: food=%r brand=%r metric=%s top_n=%s offset=%s user=%s",
        food,
        brand,
        metric,
        top_n,
        offset,
        user.get("sub"),
    )
    rows = query_deals(food, metric, top_n, offset, brand=brand)

    if not rows:
        detail = f"No items found matching '{food}'" if food else "No deals found"
        log.info("No results for: food=%r brand=%r", food, brand)
        raise HTTPException(status_code=404, detail=detail)

    metric_label = METRIC_LABELS[metric]

    results = [
        Deal(rank=offset + i + 1, metric=metric_label, **row)
        for i, row in enumerate(rows)
    ]

    return DealsResponse(food_query=food or "", metric=metric_label, offset=offset, results=results)


@app.get("/brands")
def list_brands(user: dict = Depends(auth.get_current_user)):
    """List all tracked fast-food brands."""
    with get_db() as con:
        with con.cursor() as cur:
            cur.execute("SELECT id, slug, name, category FROM brands ORDER BY name")
            rows = cur.fetchall()
    return [dict(r) for r in rows]


@app.get("/v2/health")
def health_v2():
    return {"status": "ok", "version": "2"}


@app.get("/v2/brands")
def list_brands_v2(user: dict = Depends(auth.get_current_user)):
    return list_brands(user)


@app.get("/v2/deals/top", response_model=TopDealsResponse)
@limiter.limit("30/minute")
def get_top_deals_v2(
    request: Request,
    metric: str = Query(
        EVALUATED_DEALS_DEFAULT_METRIC,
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
    if metric not in EVALUATED_DEALS_METRIC_COLS:
        raise HTTPException(
            400,
            detail=f"metric must be one of: {', '.join(EVALUATED_DEALS_METRIC_COLS)}",
        )

    brand_list = [s.strip() for s in brand_slugs.split(",")] if brand_slugs else None
    type_list = [s.strip() for s in deal_types.split(",")] if deal_types else None

    with get_db() as con:
        with con.cursor() as cur:
            cur.execute(
                evaluated_deals_top_sql(EVALUATED_DEALS_METRIC_COLS[metric]),
                {
                    "brand_slugs": brand_list,
                    "deal_types": type_list,
                    "requires_app": requires_app,
                    "top_n": top_n,
                    "offset": offset,
                },
            )
            rows = [dict(r) for r in cur.fetchall()]

    return TopDealsResponse(
        metric=metric,
        total_shown=len(rows),
        offset=offset,
        results=[to_evaluated_deal_summary(r) for r in rows],
    )


@app.get("/v2/deals/{deal_id}", response_model=EvaluatedDealDetail)
@limiter.limit("60/minute")
def get_deal_detail_v2(
    request: Request,
    deal_id: str,
    metric: str = Query(
        EVALUATED_DEALS_DEFAULT_METRIC,
        description="Metric used to rank options and compute global ranks",
    ),
    user: dict = Depends(auth.get_current_user),
):
    if metric not in EVALUATED_DEALS_METRIC_COLS:
        raise HTTPException(
            400,
            detail=f"metric must be one of: {', '.join(EVALUATED_DEALS_METRIC_COLS)}",
        )

    deal_sql = """
        SELECT d.id, d.title, d.deal_type, d.requires_app, d.requires_loyalty,
               d.min_purchase_amount, d.summary, d.raw_attributes,
               b.slug AS brand_slug, b.name AS brand_name
        FROM deals d
        JOIN brands b ON b.id = d.brand_id
        WHERE d.id = %(deal_id)s AND d.status = 'active'
    """

    items_sql = """
        SELECT
            deoi.deal_evaluated_option_id,
            COALESCE(mi.name, deoi.item_name_text) AS name,
            deoi.item_role AS role,
            deoi.quantity,
            deoi.unit_price_amount AS unit_price,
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

            cur.execute(
                evaluated_deal_options_sql(EVALUATED_DEALS_METRIC_COLS[metric]),
                {"deal_id": deal_id},
            )
            option_rows = [dict(r) for r in cur.fetchall()]
            if not option_rows:
                raise HTTPException(404, detail="No evaluated options for this deal")

            option_ids = [r["option_id"] for r in option_rows]  # keep as int — bigint column
            cur.execute(items_sql, {"option_ids": option_ids})
            item_rows = [dict(r) for r in cur.fetchall()]

    items_by_option: dict[str, list] = {}
    for item in item_rows:
        key = str(item["deal_evaluated_option_id"])
        items_by_option.setdefault(key, []).append(
            {
                "name": item["name"] or "",
                "role": item["role"] or "",
                "quantity": int(item.get("quantity") or 1),
                "unit_price": item.get("unit_price"),
                "calories": item.get("calories"),
                "protein_g": item.get("protein_g"),
            }
        )

    options = [
        to_evaluated_deal_option(
            row,
            [
                EvaluatedDealItem(
                    name=item["name"],
                    role=item["role"],
                    quantity=item["quantity"],
                    unit_price=item["unit_price"],
                    calories=item["calories"],
                    protein_g=item["protein_g"],
                )
                for item in items_by_option.get(str(row["option_id"]), [])
            ],
        )
        for row in option_rows
    ]

    return EvaluatedDealDetail(
        deal_id=str(deal_row["id"]),
        title=deal_row["title"],
        raw_title=deal_row["title"],
        brand=EvaluatedBrandInfo(
            slug=deal_row["brand_slug"],
            name=deal_row["brand_name"],
        ),
        deal_type=deal_row["deal_type"],
        requires_app=bool(deal_row["requires_app"]),
        requires_loyalty=bool(deal_row.get("requires_loyalty", False)),
        min_purchase_amount=deal_row.get("min_purchase_amount"),
        summary=deal_row.get("summary"),
        coupon_links=evaluated_coupon_links_from_raw_attributes(
            deal_row.get("raw_attributes"),
        ),
        options=options,
    )


@app.get("/v2/brands/{slug}/deals", response_model=TopDealsResponse)
@limiter.limit("30/minute")
def get_brand_deals_v2(
    request: Request,
    slug: str,
    metric: str = Query(EVALUATED_DEALS_DEFAULT_METRIC, description="Ranking metric"),
    deal_types: str | None = Query(None, description="Comma-separated deal types"),
    requires_app: bool | None = Query(None),
    location_id: str | None = Query(None, description="Reserved — not yet active"),
    top_n: int = Query(10, ge=1, le=50),
    offset: int = Query(0, ge=0),
    user: dict = Depends(auth.get_current_user),
):
    if metric not in EVALUATED_DEALS_METRIC_COLS:
        raise HTTPException(
            400,
            detail=f"metric must be one of: {', '.join(EVALUATED_DEALS_METRIC_COLS)}",
        )

    type_list = [s.strip() for s in deal_types.split(",")] if deal_types else None

    with get_db() as con:
        with con.cursor() as cur:
            cur.execute(
                evaluated_deals_top_sql(EVALUATED_DEALS_METRIC_COLS[metric]),
                {
                    "brand_slugs": [slug],
                    "deal_types": type_list,
                    "requires_app": requires_app,
                    "top_n": top_n,
                    "offset": offset,
                },
            )
            rows = [dict(r) for r in cur.fetchall()]

    if not rows:
        raise HTTPException(404, detail=f"No evaluated deals found for brand '{slug}'")

    return TopDealsResponse(
        metric=metric,
        total_shown=len(rows),
        offset=offset,
        results=[to_evaluated_deal_summary(r) for r in rows],
    )


@app.get("/nearby-restaurants", response_model=NearbyRestaurantsResponse)
@limiter.limit("30/minute")
def nearby_restaurants(
    request: Request,
    latitude: float = Query(..., ge=-90, le=90),
    longitude: float = Query(..., ge=-180, le=180),
    radius_m: int = Query(config.NEARBY_DEFAULT_RADIUS_METERS, ge=250, le=20000),
    limit: int = Query(config.NEARBY_RESULT_LIMIT, ge=1, le=100),
    keyword: str | None = Query(None, description="Optional keyword used to bias nearby restaurant search"),
    brands_csv: str | None = Query(None, description="Optional comma-separated brand names"),
    user: dict = Depends(auth.get_current_user),
):
    target_brands = None
    if brands_csv:
        parsed = [v.strip() for v in brands_csv.split(",") if v.strip()]
        if not parsed:
            raise HTTPException(status_code=400, detail="brands_csv was provided but empty")
        target_brands = parsed

    restaurants = _fetch_nearby_restaurants_from_postpass(
        latitude=latitude,
        longitude=longitude,
        radius_m=radius_m,
        limit=limit,
        keyword=keyword,
        target_brands=target_brands,
    )

    return NearbyRestaurantsResponse(
        latitude=latitude,
        longitude=longitude,
        radius_m=radius_m,
        count=len(restaurants),
        restaurants=[NearbyRestaurant(**r) for r in restaurants],
    )
