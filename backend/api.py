"""
api.py — Foodeals REST API
Run with: uvicorn api:app --reload
"""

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


def sanitize_food(food: str) -> str:
    """Strip non-alphanumeric characters and cap length."""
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

_nearby_cache: dict[tuple[float, float, int, int], tuple[float, list[dict]]] = {}


def _normalize_name(value: str) -> str:
    return re.sub(r"[^a-z0-9\s]", "", value.lower()).strip()


def _known_brand_names() -> list[str]:
    with get_db() as con:
        with con.cursor() as cur:
            cur.execute("SELECT name FROM brands ORDER BY LENGTH(name) DESC")
            rows = cur.fetchall()
    return [r["name"] for r in rows if r.get("name")]


def _match_brand(place_name: str, brands: list[str]) -> str | None:
    normalized_place = _normalize_name(place_name)
    for brand in brands:
        normalized_brand = _normalize_name(brand)
        if not normalized_brand:
            continue
        if normalized_brand in normalized_place or normalized_place in normalized_brand:
            return brand
    return None


def _fetch_nearby_restaurants_from_overpass(
    latitude: float,
    longitude: float,
    radius_m: int,
    limit: int,
) -> list[dict]:
    cache_key = (round(latitude, 3), round(longitude, 3), radius_m, limit)
    cached = _nearby_cache.get(cache_key)
    now = time.time()
    if cached and cached[0] > now:
        return cached[1]

    query = f"""
[out:json][timeout:25];
(
  node["amenity"~"restaurant|fast_food"]["name"](around:{radius_m},{latitude},{longitude});
  way["amenity"~"restaurant|fast_food"]["name"](around:{radius_m},{latitude},{longitude});
  relation["amenity"~"restaurant|fast_food"]["name"](around:{radius_m},{latitude},{longitude});
);
out center {max(limit * 2, 30)};
"""

    resp = httpx.post(
        config.OVERPASS_API_URL,
        headers={"Content-Type": "text/plain; charset=utf-8"},
        content=query,
        timeout=20.0,
    )
    if resp.status_code != 200:
        raise HTTPException(
            status_code=502,
            detail=f"Nearby lookup provider error ({resp.status_code})",
        )

    payload = resp.json()
    elements = payload.get("elements", [])
    brands = _known_brand_names()
    out: list[dict] = []
    matched_deals_count = 0
    seen: set[tuple[str, int, int]] = set()

    for element in elements:
        tags = element.get("tags") or {}
        name = str(tags.get("name") or "").strip()
        if not name:
            continue

        lat = element.get("lat")
        lon = element.get("lon")
        center = element.get("center") or {}
        if lat is None:
            lat = center.get("lat")
        if lon is None:
            lon = center.get("lon")
        if lat is None or lon is None:
            continue

        brand = _match_brand(name, brands)
        display_brand = brand if brand is not None else name
        has_deals = brand is not None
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
                "has_deals": has_deals,
                "latitude": float(lat),
                "longitude": float(lon),
            }
        )
        if len(out) >= limit:
            break

    log.info(
        "Nearby lookup complete lat=%s lon=%s radius_m=%s total=%s with_tracked_deals=%s",
        latitude,
        longitude,
        radius_m,
        len(out),
        matched_deals_count,
    )

    _nearby_cache[cache_key] = (now + config.NEARBY_CACHE_TTL_SECONDS, out)
    return out


def query_deals(food: str, metric: str, top_n: int, offset: int) -> list[dict]:
    value_col = METRICS[metric]

    sql = f"""
        SELECT item, brand, price, calories, protein_g, carbs_g, fat_g,
               value_score, cost_per_protein_g
        FROM (
            SELECT DISTINCT ON (mi.id)
                mi.name             AS item,
                b.name              AS brand,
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
            WHERE po.price_amount > 0
              AND (
                mi.name        ILIKE %(q)s
                OR b.name      ILIKE %(q)s
                OR mi.category ILIKE %(q)s
                OR mi.description ILIKE %(q)s
              )
            ORDER BY mi.id, po.observed_at DESC
        ) deduped
        ORDER BY value_score DESC
        LIMIT %(top_n)s OFFSET %(offset)s
    """

    with get_db() as con:
        with con.cursor() as cur:
            cur.execute(sql, {"q": f"%{food}%", "top_n": top_n, "offset": offset})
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
    has_deals: bool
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
    food: str = Query(..., description="Food to search for (e.g. 'chicken', 'burger')"),
    metric: str = Query("protein", description="Ranking metric: 'protein', 'calories', or 'lean_protein'"),
    top_n: int = Query(3, ge=1, le=20, description="Number of results to return"),
    offset: int = Query(0, ge=0, description="Number of results to skip"),
    user: dict = Depends(auth.get_current_user),
):
    """Return the top N deals for a food query, ranked by protein/$ or calories/$."""
    if metric not in METRICS:
        raise HTTPException(status_code=400, detail=f"metric must be one of: {', '.join(METRICS)}")

    food = sanitize_food(food)
    log.info(f"Deal search: food={food!r} metric={metric} top_n={top_n} offset={offset} user={user.get('sub')}")
    rows = query_deals(food, metric, top_n, offset)

    if not rows:
        log.info(f"No results for: {food!r}")
        raise HTTPException(status_code=404, detail=f"No items found matching '{food}'")

    metric_label = METRIC_LABELS[metric]

    results = [
        Deal(rank=offset + i + 1, metric=metric_label, **row)
        for i, row in enumerate(rows)
    ]

    return DealsResponse(food_query=food, metric=metric_label, offset=offset, results=results)


@app.get("/brands")
def list_brands(user: dict = Depends(auth.get_current_user)):
    """List all tracked fast-food brands."""
    with get_db() as con:
        with con.cursor() as cur:
            cur.execute("SELECT id, slug, name, category FROM brands ORDER BY name")
            rows = cur.fetchall()
    return [dict(r) for r in rows]


@app.get("/nearby-restaurants", response_model=NearbyRestaurantsResponse)
@limiter.limit("30/minute")
def nearby_restaurants(
    request: Request,
    latitude: float = Query(..., ge=-90, le=90),
    longitude: float = Query(..., ge=-180, le=180),
    radius_m: int = Query(config.NEARBY_DEFAULT_RADIUS_METERS, ge=250, le=20000),
    limit: int = Query(config.NEARBY_RESULT_LIMIT, ge=1, le=100),
    user: dict = Depends(auth.get_current_user),
):
    restaurants = _fetch_nearby_restaurants_from_overpass(
        latitude=latitude,
        longitude=longitude,
        radius_m=radius_m,
        limit=limit,
    )

    return NearbyRestaurantsResponse(
        latitude=latitude,
        longitude=longitude,
        radius_m=radius_m,
        count=len(restaurants),
        restaurants=[NearbyRestaurant(**r) for r in restaurants],
    )
