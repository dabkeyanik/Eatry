"""
init_db.py — creates tables and views in Supabase/PostgreSQL from schema.sql
Run once on a new database:  python init_db.py
"""

import os
import psycopg2
import config

SCHEMA_PATH = os.path.join(os.path.dirname(__file__), "schema.sql")


def init_db():
    with open(SCHEMA_PATH, "r") as f:
        schema = f.read()

    con = psycopg2.connect(config.DATABASE_URL)
    cur = con.cursor()

    # Strip comment lines first, then split on semicolons
    stripped = "\n".join(
        line for line in schema.splitlines()
        if not line.strip().startswith("--")
    )
    for statement in stripped.split(";"):
        statement = statement.strip()
        if statement:
            cur.execute(statement)

    con.commit()
    con.close()
    print("Database schema created successfully.")


if __name__ == "__main__":
    init_db()
