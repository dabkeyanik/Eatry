# Foodeals Backend

A REST API that returns the best food deals ranked by protein per dollar, calories per dollar, or lean protein score, powered by FastAPI and Supabase.

---

## New Machine Setup

Follow these steps exactly in order.

### 1. Prerequisites

- Python 3.11 or higher
- A Supabase account and project ([supabase.com](https://supabase.com))

### 2. Clone the repo and navigate to the backend

```bash
git clone https://github.com/dabkeyanik/foodeals.git
cd foodeals/backend
```

### 3. Create a virtual environment and install dependencies

```bash
python -m venv venv

# Mac/Linux
source venv/bin/activate

# Windows
venv\Scripts\activate

pip install -r requirements.txt
```

### 4. Set up your environment variables

Create a file called `.env` in the `backend/` folder. Never commit this file.

```
# Required
DATABASE_URL=postgresql://postgres:[YOUR-PASSWORD]@aws-1-us-east-2.pooler.supabase.com:5432/postgres
SUPABASE_URL=https://[YOUR-PROJECT-REF].supabase.co
SUPABASE_ANON_KEY=[YOUR-ANON-KEY]

# Optional
ALLOWED_ORIGINS=http://localhost:3000,http://localhost:8081
DB_POOL_MIN=2
DB_POOL_MAX=10
LOG_FORMAT=json
```

Find the required values in your Supabase dashboard:
- `DATABASE_URL` → **Project Settings → Database → Connection string → Session pooler**
- `SUPABASE_URL` → **Project Settings → API → Project URL**
- `SUPABASE_ANON_KEY` → **Project Settings → API → anon public key**

### 5. Initialize the database

This creates the current merged schema in Supabase. Only needs to be run once on a fresh database.

Default initializer:

```bash
python init_db.py
```

This now executes [schema.sql](/Users/aadit/Downloads/foodeals/backend/schema.sql) by default.

If you prefer Supabase SQL Editor, run the contents of:

- [schema.sql](/Users/aadit/Downloads/foodeals/backend/schema.sql)

You should see: `Database schema created successfully from schema.sql.`

Verify by going to **Supabase dashboard → Table Editor**. You should see tables like:

- `brands`
- `platforms`
- `source_definitions`
- `brand_locations`
- `raw_source_documents`
- `menu_items`
- `menu_item_nutrition`
- `menu_item_price_observations`
- `deals`
- `deal_menu_items`
- `deal_conditions`
- `deal_tags`

### 6. Start the server

```bash
bash run.sh
```

The API is now running at `http://localhost:8000`.
Open `http://localhost:8000/docs` to explore and test all endpoints.

---

## API Overview

| Method | Endpoint | Auth required | Description |
|--------|----------|:-------------:|-------------|
| `POST` | `/auth/signup` | No | Create a new account |
| `POST` | `/auth/login` | No | Login, returns access + refresh token |
| `POST` | `/auth/refresh` | No | Exchange refresh token for new access token |
| `POST` | `/auth/logout` | Yes | Invalidate current session |
| `GET` | `/health` | No | Server health check |
| `GET` | `/deals` | Yes | Top deals ranked by chosen metric |
| `GET` | `/apps` | Yes | List all tracked food delivery apps |
| `GET` | `/restaurants` | Yes | List all restaurants |

### `/deals` query parameters

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `food` | string | required | Food to search for (e.g. `chicken`, `burger`) |
| `metric` | string | `protein` | `protein`, `calories`, or `lean_protein` |
| `top_n` | integer | `3` | Number of results (1–20) |
| `offset` | integer | `0` | Pagination offset |

### Metrics explained

| Metric | Formula | Best for |
|--------|---------|----------|
| `protein` | `protein_g / price` | Maximizing protein per dollar |
| `calories` | `calories / price` | Maximizing calories per dollar (bulking) |
| `lean_protein` | `protein_g × 100 / (price × calories)` | High protein, low calories, low price |

### Example request

```bash
curl "http://localhost:8000/deals?food=chicken&metric=lean_protein&top_n=3" \
  -H "Authorization: Bearer YOUR_ACCESS_TOKEN"
```

---

## For Frontend Developers

You are building the UI that users interact with. The backend API is already running — you just need to call it.

### How authentication works

1. User enters email and password → call `POST /auth/login`
2. Store the `access_token` and `refresh_token` from the response
3. Include the `access_token` in every API request as a header:
   ```
   Authorization: Bearer <access_token>
   ```
4. When the access token expires (~1 hour), call `POST /auth/refresh` with the `refresh_token` to get a new one automatically

### Allowed origins (CORS)

The API currently allows requests from:
- `http://localhost:3000` (React / Next.js)
- `http://localhost:8081` (React Native / Expo)

If your dev server runs on a different port, ask the backend team to add it to `ALLOWED_ORIGINS` in the `.env`.

### Typical app flow

```
1. Show login screen
2. POST /auth/login → store access_token and refresh_token
3. User types food (e.g. "chicken")
4. User selects metric (protein, calories, or lean_protein)
5. GET /deals?food=chicken&metric=protein → display top 3 results
6. Each result shows: item name, restaurant, app, price, value score, cost per gram of protein
7. On token expiry → POST /auth/refresh → swap tokens silently
8. On logout → POST /auth/logout → clear stored tokens
```

### Response shape for `/deals`

```json
{
  "food_query": "chicken",
  "metric": "protein_per_dollar",
  "offset": 0,
  "results": [
    {
      "rank": 1,
      "item": "Grilled Chicken Sandwich",
      "restaurant": "Wendy's",
      "app": "DoorDash",
      "price": 6.49,
      "calories": 380.0,
      "protein_g": 34.0,
      "carbs_g": 37.0,
      "fat_g": 8.0,
      "value_score": 5.24,
      "metric": "protein_per_dollar",
      "cost_per_protein_g": 0.191
    }
  ]
}
```

`cost_per_protein_g` is the dollar cost per gram of protein — display it as e.g. **$0.19 / g protein**.

---

## For Scraper Developers

You are responsible for populating the database with real menu items, prices, and nutrition data. The schema is already set up — you just need to insert data.

### What tables you write to

| Table | What to insert |
|-------|---------------|
| `restaurants` | Restaurant name and cuisine type |
| `menu_items` | Item name, description, category, linked to a restaurant |
| `nutrition` | Calories, protein, carbs, fat per item |
| `item_prices` | Price per item per app (DoorDash, Uber Eats, Grubhub) |
| `deals` | Active promotions and discounts |

### How to connect to the database

Use the same `.env` setup as the backend. Then connect with:

```python
import psycopg2
import psycopg2.extras
from dotenv import load_dotenv
import os

load_dotenv()
con = psycopg2.connect(os.environ["DATABASE_URL"], cursor_factory=psycopg2.extras.RealDictCursor)
```

### Insert pattern (use ON CONFLICT to avoid duplicates)

```python
# 1. Upsert the restaurant
cur.execute("""
    INSERT INTO restaurants (name, cuisine_type)
    VALUES (%s, %s)
    ON CONFLICT DO NOTHING
""", ("McDonald's", "Fast Food"))

# 2. Get the restaurant ID
cur.execute("SELECT id FROM restaurants WHERE name = %s", ("McDonald's",))
restaurant_id = cur.fetchone()["id"]

# 3. Upsert the menu item
cur.execute("""
    INSERT INTO menu_items (restaurant_id, name, description, category)
    VALUES (%s, %s, %s, %s)
    ON CONFLICT (restaurant_id, name) DO NOTHING
""", (restaurant_id, "Big Mac", "Two beef patties, special sauce", "Burgers"))

cur.execute("SELECT id FROM menu_items WHERE restaurant_id = %s AND name = %s",
            (restaurant_id, "Big Mac"))
item_id = cur.fetchone()["id"]

# 4. Upsert nutrition
cur.execute("""
    INSERT INTO nutrition (menu_item_id, calories, protein_g, carbs_g, fat_g)
    VALUES (%s, %s, %s, %s, %s)
    ON CONFLICT (menu_item_id) DO NOTHING
""", (item_id, 550, 25, 46, 30))

# 5. Upsert price per app (updates price if it already exists)
cur.execute("SELECT id FROM apps WHERE name = %s", ("DoorDash",))
app_id = cur.fetchone()["id"]

cur.execute("""
    INSERT INTO item_prices (menu_item_id, app_id, price)
    VALUES (%s, %s, %s)
    ON CONFLICT (menu_item_id, app_id) DO UPDATE SET price = EXCLUDED.price, last_updated = NOW()
""", (item_id, app_id, 5.99))

con.commit()
```

### Nutrition data source

Recommended: [Nutritionix API](https://www.nutritionix.com/business/api) — free tier available, returns calories, protein, carbs, fat by item name.

### Scheduling

Run the scraper on a schedule (nightly recommended) to keep prices fresh. Prices can change daily.

---

## Testing

Tests run entirely offline — no real database or Supabase project needed. The DB and auth dependencies are mocked.

### Run the test suite

```bash
python -m pytest tests/ -v
```

### What is tested

| File | What it covers |
|------|---------------|
| `tests/test_health.py` | `/health` status code and response body |
| `tests/test_sanitize.py` | `sanitize_food()` — normal input, special chars stripped, truncation, empty/injection raises 400 |
| `tests/test_deals.py` | Auth guard, all invalid query params (metric, top_n, offset), response shape, ranking, pagination, SQL injection |
| `tests/test_auth.py` | Signup, login, refresh, logout — success paths and failure cases |

### Adding new tests

- Put test files in `backend/tests/`
- Use the `authed_client` fixture (from `conftest.py`) for any endpoint that requires a token
- Use `unittest.mock.patch("api.query_deals", return_value=[...])` to mock DB results
- Use `unittest.mock.patch("httpx.post", return_value=...)` to mock Supabase Auth calls

---

## Project Structure

```
backend/
├── api.py          # FastAPI routes and endpoints
├── auth.py         # Supabase auth (signup, login, logout, JWT verification)
├── config.py       # Environment variable loading and validation
├── db.py           # PostgreSQL connection pool (ThreadedConnectionPool)
├── find_deals.py   # CLI tool to query deals directly (dev/testing)
├── init_db.py      # Creates tables and views in Supabase (run once)
├── logger.py       # Logging setup (human-readable dev, JSON production)
├── schema.sql      # PostgreSQL table and view definitions
├── run.sh          # Starts the uvicorn server
├── requirements.txt
├── .env.example    # Template for environment variables
├── tests/
│   ├── conftest.py       # Shared fixtures (client, authed_client, FAKE_ROW)
│   ├── test_health.py
│   ├── test_sanitize.py
│   ├── test_deals.py
│   └── test_auth.py
└── README.md       # This file
```
