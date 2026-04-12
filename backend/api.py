"""
api.py — Foodeals REST API
Run with: uvicorn api:app --reload
"""

from fastapi import FastAPI, Query, HTTPException
from pydantic import BaseModel
import db

app = FastAPI(title="Foodeals API", version="1.0.0")


# ── helpers ───────────────────────────────────────────────────────────────────

def query_deals(food: str, metric: str, top_n: int) -> list[dict]:
    if metric == "protein":
        value_col = "ROUND(n.protein_g / ip.price, 2)"
    else:
        value_col = "ROUND(n.calories / ip.price, 2)"

    sql = f"""
        SELECT
            mi.name       AS item,
            r.name        AS restaurant,
            a.name        AS app,
            ip.price      AS price,
            n.calories    AS calories,
            n.protein_g   AS protein_g,
            n.carbs_g     AS carbs_g,
            n.fat_g       AS fat_g,
            {value_col}   AS value_score
        FROM menu_items    mi
        JOIN restaurants   r  ON r.id = mi.restaurant_id
        JOIN item_prices   ip ON ip.menu_item_id = mi.id
        JOIN apps          a  ON a.id = ip.app_id
        JOIN nutrition     n  ON n.menu_item_id = mi.id
        WHERE ip.price > 0
          AND (
            mi.name          ILIKE %(q)s
            OR r.name        ILIKE %(q)s
            OR mi.category   ILIKE %(q)s
            OR mi.description ILIKE %(q)s
          )
        ORDER BY value_score DESC
        LIMIT %(top_n)s
    """

    con = db.get_connection()
    with con.cursor() as cur:
        cur.execute(sql, {"q": f"%{food}%", "top_n": top_n})
        rows = cur.fetchall()
    con.close()
    return [dict(r) for r in rows]


# ── response models ───────────────────────────────────────────────────────────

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
    metric: str          # "protein_per_dollar" | "calories_per_dollar"


class DealsResponse(BaseModel):
    food_query: str
    metric: str
    results: list[Deal]


# ── endpoints ─────────────────────────────────────────────────────────────────

@app.get("/deals", response_model=DealsResponse)
def get_deals(
    food: str = Query(..., description="Food to search for (e.g. 'chicken', 'burger')"),
    metric: str = Query("protein", description="Ranking metric: 'protein' or 'calories'"),
    top_n: int = Query(3, ge=1, le=20, description="Number of results to return"),
):
    """Return the top N deals for a food query, ranked by protein/$ or calories/$."""
    if metric not in ("protein", "calories"):
        raise HTTPException(status_code=400, detail="metric must be 'protein' or 'calories'")

    rows = query_deals(food, metric, top_n)

    if not rows:
        raise HTTPException(status_code=404, detail=f"No items found matching '{food}'")

    metric_label = "protein_per_dollar" if metric == "protein" else "calories_per_dollar"

    results = [
        Deal(rank=i + 1, metric=metric_label, **row)
        for i, row in enumerate(rows)
    ]

    return DealsResponse(food_query=food, metric=metric_label, results=results)


@app.get("/apps")
def list_apps():
    """List all tracked food delivery apps."""
    con = db.get_connection()
    with con.cursor() as cur:
        cur.execute("SELECT id, name, website FROM apps ORDER BY name")
        rows = cur.fetchall()
    con.close()
    return [dict(r) for r in rows]


@app.get("/restaurants")
def list_restaurants(app_name: str | None = Query(None, description="Filter by app name")):
    """List all restaurants, optionally filtered by which app they're on."""
    con = db.get_connection()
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
    con.close()
    return [dict(r) for r in rows]
