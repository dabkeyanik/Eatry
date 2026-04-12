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

    # ── Apps ──────────────────────────────────────────────────────────────────
    cur.executemany(
        """INSERT INTO apps (name, website) VALUES (%s, %s)
           ON CONFLICT (name) DO NOTHING""",
        [
            ("DoorDash",  "https://www.doordash.com"),
            ("Uber Eats", "https://www.ubereats.com"),
            ("Grubhub",   "https://www.grubhub.com"),
        ],
    )

    # ── Restaurants ───────────────────────────────────────────────────────────
    cur.executemany(
        """INSERT INTO restaurants (name, cuisine_type) VALUES (%s, %s)
           ON CONFLICT DO NOTHING""",
        [
            ("Chipotle",       "Mexican"),
            ("McDonald's",     "Fast Food"),
            ("Subway",         "Sandwiches"),
            ("Chick-fil-A",    "Fast Food"),
            ("Panda Express",  "Chinese"),
            ("Taco Bell",      "Mexican"),
            ("Wendy's",        "Fast Food"),
            ("Shake Shack",    "Burgers"),
            ("Panera Bread",   "Sandwiches"),
            ("Domino's",       "Pizza"),
        ],
    )

    con.commit()

    # ── Menu items ────────────────────────────────────────────────────────────
    # (restaurant, name, description, category,
    #  calories, protein_g, carbs_g, fat_g,
    #  doordash_price, ubereats_price, grubhub_price)
    items = [
        # Chipotle
        ("Chipotle", "Chicken Burrito Bowl",   "Rice, black beans, chicken, salsa, cheese",     "Bowls",       860, 55, 84, 23,  11.50, 12.25, 11.75),
        ("Chipotle", "Steak Burrito Bowl",     "Rice, pinto beans, steak, guac, sour cream",    "Bowls",       910, 57, 81, 28,  12.50, 13.25, 12.75),
        ("Chipotle", "Barbacoa Burrito",       "Flour tortilla, barbacoa, rice, beans, cheese", "Burritos",    900, 51, 93, 30,  11.75, 12.50, 12.00),
        ("Chipotle", "Sofritas Bowl",          "Rice, black beans, tofu sofritas, salsa",       "Bowls",       770, 32, 93, 23,  10.75, 11.50, 11.00),
        ("Chipotle", "Chicken Tacos",          "3 tacos with chicken, salsa, cheese",           "Tacos",       500, 34, 52, 13,   9.75, 10.50, 10.00),

        # McDonald's
        ("McDonald's", "Double Quarter Pounder", "Two beef patties, cheese, onions, pickles",   "Burgers",     740, 48, 43, 42,   8.99,  9.49,  9.25),
        ("McDonald's", "McDouble",               "Two beef patties, cheese, ketchup, mustard",  "Burgers",     400, 22, 33, 19,   3.19,  3.69,  3.49),
        ("McDonald's", "10pc McNuggets",         "10 crispy chicken nuggets",                   "Chicken",     420, 23, 26, 24,   5.49,  5.99,  5.75),
        ("McDonald's", "Big Mac",                "Two beef patties, special sauce, lettuce",    "Burgers",     550, 25, 46, 30,   5.99,  6.49,  6.25),
        ("McDonald's", "McChicken",              "Crispy chicken patty, lettuce, mayo",         "Chicken",     400, 14, 42, 17,   2.99,  3.49,  3.25),

        # Subway
        ("Subway", "Footlong Chicken Teriyaki", '12" chicken teriyaki with veggies',            "Subs",        740, 42, 98,  9,  10.99, 11.49, 11.25),
        ("Subway", "Footlong Tuna",             '12" tuna with mayo and veggies',               "Subs",        870, 42, 84, 39,  10.49, 10.99, 10.75),
        ("Subway", "Footlong Turkey Breast",    '12" turkey breast with veggies',               "Subs",        560, 38, 90,  9,  10.49, 10.99, 10.75),
        ("Subway", "6in Steak & Cheese",        '6" steak and cheese with veggies',             "Subs",        380, 26, 42, 11,   7.49,  7.99,  7.75),

        # Chick-fil-A
        ("Chick-fil-A", "Chicken Sandwich",    "Crispy chicken, pickle, butter toasted bun",   "Sandwiches",  440, 28, 40, 19,   5.49,  5.99,  5.75),
        ("Chick-fil-A", "Spicy Deluxe",        "Spicy chicken, pepper jack, lettuce, tomato",  "Sandwiches",  570, 37, 47, 25,   7.09,  7.59,  7.35),
        ("Chick-fil-A", "Grilled Nuggets 8pc", "8 grilled chicken nuggets",                    "Chicken",     140, 25,  3,  3,   5.85,  6.35,  6.10),
        ("Chick-fil-A", "Cobb Salad",          "Grilled chicken, bacon, egg, cheese, veggies", "Salads",      510, 42, 22, 29,   9.99, 10.49, 10.25),

        # Panda Express
        ("Panda Express", "Orange Chicken",    "Crispy chicken in sweet orange sauce, rice",   "Plates",      490, 26, 51, 20,  10.99, 11.49, 11.25),
        ("Panda Express", "Broccoli Beef",     "Tender beef with broccoli, rice",              "Plates",      150,  9, 13,  7,  10.49, 10.99, 10.75),
        ("Panda Express", "Kung Pao Chicken",  "Spicy chicken with peanuts, rice",             "Plates",      290, 19, 22, 13,  10.49, 10.99, 10.75),
        ("Panda Express", "Teriyaki Chicken",  "Grilled chicken with teriyaki sauce, rice",    "Plates",      300, 36, 13,  8,  10.49, 10.99, 10.75),

        # Taco Bell
        ("Taco Bell", "Crunchwrap Supreme",    "Seasoned beef, nacho cheese, lettuce, tomato", "Wraps",       530, 17, 72, 20,   5.49,  5.99,  5.75),
        ("Taco Bell", "Beefy 5-Layer Burrito", "Beef, beans, nacho cheese, sour cream",        "Burritos",    490, 18, 67, 16,   3.49,  3.99,  3.75),
        ("Taco Bell", "Chicken Quesadilla",    "Grilled chicken, three-cheese blend",          "Quesadillas", 520, 28, 40, 27,   5.49,  5.99,  5.75),
        ("Taco Bell", "Bean Burrito",          "Seasoned beans, cheese, onions, red sauce",    "Burritos",    380, 14, 55, 10,   2.49,  2.99,  2.75),

        # Wendy's
        ("Wendy's", "Dave's Double",           "Two beef patties, cheese, lettuce, tomato",    "Burgers",     840, 51, 42, 49,   8.49,  8.99,  8.75),
        ("Wendy's", "Grilled Chicken Sandwich","Grilled chicken, lettuce, tomato, honey mustard","Sandwiches", 380, 34, 37,  8,   6.49,  6.99,  6.75),
        ("Wendy's", "Spicy Chicken Sandwich",  "Spicy crispy chicken, lettuce, tomato",        "Sandwiches",  470, 27, 44, 19,   5.99,  6.49,  6.25),
        ("Wendy's", "4pc Chicken Nuggets",     "4 crispy chicken nuggets",                     "Chicken",     170, 10, 11,  9,   2.49,  2.99,  2.75),

        # Shake Shack
        ("Shake Shack", "ShackBurger",         "Beef patty, cheese, ShackSauce, lettuce",      "Burgers",     500, 26, 34, 30,   8.99,  9.49,  9.25),
        ("Shake Shack", "SmokeShack",          "Beef, bacon, cheese, cherry peppers",          "Burgers",     620, 33, 35, 38,  10.49, 10.99, 10.75),
        ("Shake Shack", "Chicken Shack",       "Crispy chicken, pickles, buttermilk herb mayo","Sandwiches",  670, 30, 55, 36,   9.49,  9.99,  9.75),

        # Panera Bread
        ("Panera Bread", "Chicken Noodle Soup","Classic chicken noodle soup",                  "Soups",       110, 10, 10,  2,   7.99,  8.49,  8.25),
        ("Panera Bread", "Turkey Sandwich",    "Smoked turkey, swiss, lettuce, tomato",        "Sandwiches",  680, 43, 77, 18,  12.99, 13.49, 13.25),
        ("Panera Bread", "Mac & Cheese",       "Creamy Vermont white cheddar mac",             "Pasta",       810, 28, 99, 32,  10.99, 11.49, 11.25),

        # Domino's
        ("Domino's", "Pepperoni Pizza (2 slices)", "Two slices pepperoni hand tossed pizza",   "Pizza",       480, 20, 58, 17,   9.99, 10.49, 10.25),
        ("Domino's", "Chicken Wings 8pc",      "8pc traditional wings with choice of sauce",   "Chicken",     560, 48, 10, 36,  10.99, 11.49, 11.25),
        ("Domino's", "Pasta Primavera",        "Penne pasta with fresh veggies in marinara",   "Pasta",       560, 18, 98,  8,   9.99, 10.49, 10.25),
    ]

    cur.execute("SELECT id FROM apps WHERE name = 'DoorDash'")
    dd_id = cur.fetchone()["id"]
    cur.execute("SELECT id FROM apps WHERE name = 'Uber Eats'")
    ue_id = cur.fetchone()["id"]
    cur.execute("SELECT id FROM apps WHERE name = 'Grubhub'")
    gh_id = cur.fetchone()["id"]

    for (rest_name, item_name, desc, cat,
         cal, prot, carbs, fat,
         dd_price, ue_price, gh_price) in items:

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

        cur.executemany(
            """INSERT INTO item_prices (menu_item_id, app_id, price)
               VALUES (%s, %s, %s)
               ON CONFLICT (menu_item_id, app_id) DO NOTHING""",
            [(item_id, dd_id, dd_price), (item_id, ue_id, ue_price), (item_id, gh_id, gh_price)],
        )

    con.commit()
    con.close()
    print("Database initialised and seeded successfully.")


if __name__ == "__main__":
    init_db()
