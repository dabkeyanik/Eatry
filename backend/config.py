"""
config.py — centralized configuration and secrets management

Loads from environment variables (production) or .env file (local dev).
The app will refuse to start if any required variable is missing.
"""

import os
import sys
from dotenv import load_dotenv

# .env is only used locally — in production, set these as environment variables
# in your deployment platform (Railway, Render, Fly.io, etc.)
load_dotenv(override=False)  # never override vars already set in the environment


def _require(name: str) -> str:
    """Return the value of a required environment variable or exit with a clear error."""
    value = os.environ.get(name, "").strip()
    if not value:
        print(f"ERROR: Required environment variable '{name}' is not set.", file=sys.stderr)
        sys.exit(1)
    return value


def _optional(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


# ── Required ──────────────────────────────────────────────────────────────────
DATABASE_URL       = _require("DATABASE_URL")
SUPABASE_URL       = _require("SUPABASE_URL")
SUPABASE_ANON_KEY  = _require("SUPABASE_ANON_KEY")

# ── Optional ──────────────────────────────────────────────────────────────────
# Comma-separated list of allowed frontend origins, e.g.:
#   ALLOWED_ORIGINS=https://myapp.com,https://www.myapp.com
ALLOWED_ORIGINS = [
    o.strip()
    for o in _optional("ALLOWED_ORIGINS", "http://localhost:3000,http://localhost:8081").split(",")
    if o.strip()
]

# Connection pool size — keep max low on Supabase free tier (limit is 60 total)
DB_POOL_MIN = int(_optional("DB_POOL_MIN", "2"))
DB_POOL_MAX = int(_optional("DB_POOL_MAX", "10"))

# Nearby restaurants (free OSM/Overpass lookup)
OVERPASS_API_URL = _optional("OVERPASS_API_URL", "https://overpass-api.de/api/interpreter")
OVERPASS_API_FALLBACK_URLS = [
    u.strip()
    for u in _optional(
        "OVERPASS_API_FALLBACK_URLS",
        "https://overpass.kumi.systems/api/interpreter,https://lz4.overpass-api.de/api/interpreter",
    ).split(",")
    if u.strip()
]
NEARBY_CACHE_TTL_SECONDS = int(_optional("NEARBY_CACHE_TTL_SECONDS", "600"))
NEARBY_DEFAULT_RADIUS_METERS = int(_optional("NEARBY_DEFAULT_RADIUS_METERS", "4000"))
NEARBY_RESULT_LIMIT = int(_optional("NEARBY_RESULT_LIMIT", "25"))
