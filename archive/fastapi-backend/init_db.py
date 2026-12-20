"""
init_db.py - creates tables and views in Supabase/PostgreSQL from a schema file.

Default:
    python init_db.py

Legacy schema:
    python init_db.py --schema schema.sql
"""

from __future__ import annotations

import argparse
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parent
DEFAULT_SCHEMA_PATH = BACKEND_ROOT / "schema.sql"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Initialize the FoodDeals database schema.")
    parser.add_argument(
        "--schema",
        default=str(DEFAULT_SCHEMA_PATH),
        help=(
            "Path to the SQL schema file to execute. "
            f"Defaults to {DEFAULT_SCHEMA_PATH.name}."
        ),
    )
    return parser.parse_args()


def init_db(schema_path: str | Path = DEFAULT_SCHEMA_PATH) -> None:
    import psycopg2
    import config

    target = Path(schema_path).expanduser().resolve()
    schema = target.read_text(encoding="utf-8")

    con = psycopg2.connect(config.DATABASE_URL)
    cur = con.cursor()
    try:
        # Execute the full schema file as one SQL script so PostgreSQL can
        # correctly parse dollar-quoted functions, triggers, and views.
        cur.execute(schema)
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        cur.close()
        con.close()

    print(f"Database schema created successfully from {target.name}.")


if __name__ == "__main__":
    args = parse_args()
    init_db(args.schema)
