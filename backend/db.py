"""
db.py — Supabase/PostgreSQL connection helper
Reads DATABASE_URL from the environment (or .env file).
"""

import os
import psycopg2
import psycopg2.extras
from dotenv import load_dotenv

load_dotenv()


def get_connection():
    """Return a psycopg2 connection with RealDictCursor as the default cursor."""
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL environment variable is not set. Check your .env file.")
    return psycopg2.connect(url, cursor_factory=psycopg2.extras.RealDictCursor)
