"""
db.py — PostgreSQL connection pool

Uses a ThreadedConnectionPool so connections are reused across requests
instead of opened and closed on every call. The pool is initialized on
server startup and closed on shutdown via api.py lifecycle events.
"""

import psycopg2
import psycopg2.pool
import psycopg2.extras
from typing import Optional
import config
from logger import get_logger

log = get_logger("foodeals.db")

_pool: Optional[psycopg2.pool.ThreadedConnectionPool] = None


def init_pool():
    """Create the connection pool. Called once on server startup."""
    global _pool
    _pool = psycopg2.pool.ThreadedConnectionPool(
        minconn=config.DB_POOL_MIN,
        maxconn=config.DB_POOL_MAX,
        dsn=config.DATABASE_URL,
        cursor_factory=psycopg2.extras.RealDictCursor,
    )
    log.info(f"DB pool created (min={config.DB_POOL_MIN}, max={config.DB_POOL_MAX})")


def close_pool():
    """Close all connections in the pool. Called on server shutdown."""
    global _pool
    if _pool:
        _pool.closeall()
        log.info("DB pool closed")


def get_connection():
    """Borrow a connection from the pool, replacing it if the server closed it."""
    if _pool is None:
        raise RuntimeError("DB pool is not initialized. Was init_pool() called?")
    con = _pool.getconn()
    try:
        con.cursor().execute("SELECT 1")
    except Exception:
        # Connection is dead — discard it and open a fresh one.
        _pool.putconn(con, close=True)
        con = _pool.getconn()
    return con


def release_connection(con):
    """Return a connection back to the pool."""
    if _pool and con:
        _pool.putconn(con)
