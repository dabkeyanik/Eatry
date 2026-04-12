"""
init_db.py — creates tables and seeds sample data in Supabase/PostgreSQL
Run once:  python init_db.py
"""

import os
import db

SCHEMA_PATH = os.path.join(os.path.dirname(__file__), "schema.sql")


def init_db():
    with open(SCHEMA_PATH, "r") as f:
        schema = f.read()

    con = db.get_connection()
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

    # ── Seed sample data ──────────────────────────────────────────────────────

    # Apps
    cur.executemany(
        """INSERT INTO apps (name, website) VALUES (%s, %s)
           ON CONFLICT (name) DO NOTHING""",
        [
            ("DoorDash",  "https://www.doordash.com"),
            ("Uber Eats", "https://www.ubereats.com"),
            ("Grubhub",   "https://www.grubhub.com"),
        ],
    )

    # Restaurants
    cur.executemany(
        """INSERT INTO restaurants (name, cuisine_type) VALUES (%s, %s)
           ON CONFLICT DO NOTHING""",
        [
            ("Chipotle",   "Mexican"),
            ("McDonald's", "Fast Food"),
            ("Subway",     "Sandwiches"),
        ],
    )

    con.commit()

    # Menu items + nutrition + prices
    items = [
        # (restaurant_name, item_name, description, category,
        #  calories, protein_g, carbs_g, fat_g,
        #  doordash_price, ubereats_price)
        (
            "Chipotle", "Chicken Burrito Bowl", "Rice, black beans, chicken, salsa, cheese", "Bowls",
            860, 55, 84, 23,
            11.50, 12.25,
        ),
        (
            "McDonald's", "Double Quarter Pounder", "Two beef patties, cheese, onions, pickles", "Burgers",
            740, 48, 43, 42,
            8.99, 9.49,
        ),
        (
            "Subway", "Footlong Chicken Teriyaki", '12" chicken teriyaki with veggies', "Subs",
            740, 42, 98, 9,
            10.99, 11.49,
        ),
    ]

    for (rest_name, item_name, desc, cat,
         cal, prot, carbs, fat,
         dd_price, ue_price) in items:

        cur.execute("SELECT id FROM restaurants WHERE name = %s", (rest_name,))
        restaurant_id = cur.fetchone()["id"]

        cur.execute(
            """INSERT INTO menu_items (restaurant_id, name, description, category)
               VALUES (%s, %s, %s, %s)
               ON CONFLICT (restaurant_id, name) DO NOTHING""",
            (restaurant_id, item_name, desc, cat),
        )
        cur.execute(
            "SELECT id FROM menu_items WHERE restaurant_id = %s AND name = %s",
            (restaurant_id, item_name),
        )
        item_id = cur.fetchone()["id"]

        cur.execute(
            """INSERT INTO nutrition (menu_item_id, calories, protein_g, carbs_g, fat_g)
               VALUES (%s, %s, %s, %s, %s)
               ON CONFLICT (menu_item_id) DO NOTHING""",
            (item_id, cal, prot, carbs, fat),
        )

        cur.execute("SELECT id FROM apps WHERE name = 'DoorDash'")
        dd_id = cur.fetchone()["id"]
        cur.execute("SELECT id FROM apps WHERE name = 'Uber Eats'")
        ue_id = cur.fetchone()["id"]

        cur.executemany(
            """INSERT INTO item_prices (menu_item_id, app_id, price)
               VALUES (%s, %s, %s)
               ON CONFLICT (menu_item_id, app_id) DO NOTHING""",
            [(item_id, dd_id, dd_price), (item_id, ue_id, ue_price)],
        )

    con.commit()
    con.close()
    print("Database initialised and seeded successfully.")


if __name__ == "__main__":
    init_db()
