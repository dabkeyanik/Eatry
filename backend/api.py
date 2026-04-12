"""
api.py — Foodeals REST API
Run with: uvicorn api:app --reload
"""

import re
from contextlib import contextmanager, asynccontextmanager
from fastapi import FastAPI, Query, HTTPException, Depends, Request, Security
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from pydantic import BaseModel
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
    "protein":      "ROUND(n.protein_g / ip.price, 2)",
    "calories":     "ROUND(n.calories / ip.price, 2)",
    "lean_protein": "ROUND(n.protein_g * 100.0 / (ip.price * n.calories), 3)",
}

METRIC_LABELS = {
    "protein":      "protein_per_dollar",
    "calories":     "calories_per_dollar",
    "lean_protein": "lean_protein_score",
}


def query_deals(food: str, metric: str, top_n: int, offset: int) -> list[dict]:
    value_col = METRICS[metric]

    sql = f"""
        SELECT item, restaurant, app, price, calories, protein_g, carbs_g, fat_g,
               value_score, cost_per_protein_g
        FROM (
            SELECT DISTINCT ON (mi.id)
                mi.name       AS item,
                r.name        AS restaurant,
                a.name        AS app,
                ip.price      AS price,
                n.calories    AS calories,
                n.protein_g   AS protein_g,
                n.carbs_g     AS carbs_g,
                n.fat_g       AS fat_g,
                {value_col}   AS value_score,
                ROUND(ip.price / NULLIF(n.protein_g, 0), 3) AS cost_per_protein_g
            FROM menu_items    mi
            JOIN restaurants   r  ON r.id = mi.restaurant_id
            JOIN item_prices   ip ON ip.menu_item_id = mi.id
            JOIN apps          a  ON a.id = ip.app_id
            JOIN nutrition     n  ON n.menu_item_id = mi.id
            WHERE ip.price > 0
              AND (
                mi.name           ILIKE %(q)s
                OR r.name         ILIKE %(q)s
                OR mi.category    ILIKE %(q)s
                OR mi.description ILIKE %(q)s
              )
            ORDER BY mi.id, value_score DESC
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
    restaurant: str
    app: str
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


@app.get("/apps")
def list_apps(user: dict = Depends(auth.get_current_user)):
    """List all tracked food delivery apps."""
    with get_db() as con:
        with con.cursor() as cur:
            cur.execute("SELECT id, name, website FROM apps ORDER BY name")
            rows = cur.fetchall()
    return [dict(r) for r in rows]


@app.get("/restaurants")
def list_restaurants(
    app_name: str | None = Query(None, description="Filter by app name"),
    user: dict = Depends(auth.get_current_user),
):
    """List all restaurants, optionally filtered by which app they're on."""
    with get_db() as con:
        with con.cursor() as cur:
            if app_name:
                cur.execute("""
                    SELECT DISTINCT r.id, r.name, r.cuisine_type
                    FROM restaurants r
                    JOIN restaurant_app_listings ral ON ral.restaurant_id = r.id
                    JOIN apps a ON a.id = ral.app_id
                    WHERE a.name ILIKE %(app_name)s
                    ORDER BY r.name
                """, {"app_name": f"%{app_name}%"})
            else:
                cur.execute("SELECT id, name, cuisine_type FROM restaurants ORDER BY name")
            rows = cur.fetchall()
    return [dict(r) for r in rows]
