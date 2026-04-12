"""
db.py — Supabase/PostgreSQL connection helper
"""

import psycopg2
import psycopg2.extras
import config


def get_connection():
    """Return a psycopg2 connection with RealDictCursor as the default cursor."""
    return psycopg2.connect(config.DATABASE_URL, cursor_factory=psycopg2.extras.RealDictCursor)
