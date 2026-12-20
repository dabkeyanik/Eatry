"""
find_deals.py — find the top N food deals by protein/$, calories/$, or lean protein score
Usage:
  python find_deals.py                                    (interactive)
  python find_deals.py --food chicken                     (defaults to protein/$, top 3)
  python find_deals.py --food burger --metric calories --top 5
  python find_deals.py --food chicken --metric lean_protein
"""

import argparse
import db

METRICS = {
    "protein":      ("ROUND(n.protein_g / po.price_amount, 2)",                        "protein_per_dollar",  "g protein/$"),
    "calories":     ("ROUND(n.calories / po.price_amount, 2)",                         "calories_per_dollar", "kcal/$"),
    "lean_protein": ("ROUND(n.protein_g * 100.0 / (po.price_amount * n.calories), 3)", "lean_protein_score",  "g protein/$·100kcal"),
}


def search_deals(food_query: str, metric: str, top_n: int = 3) -> list[dict]:
    value_col, value_label, unit = METRICS[metric]

    sql = f"""
        SELECT DISTINCT ON (mi.id)
            mi.name             AS item,
            b.name              AS brand,
            po.price_amount     AS price,
            n.calories          AS calories,
            n.protein_g         AS protein_g,
            {value_col}         AS value_score
        FROM menu_items mi
        JOIN brands b ON b.id = mi.brand_id
        JOIN menu_item_price_observations po ON po.menu_item_id = mi.id
        JOIN menu_item_nutrition n ON n.menu_item_id = mi.id
        WHERE po.price_amount > 0
          AND n.calories > 0
          AND (
            mi.name        ILIKE %(q)s
            OR b.name      ILIKE %(q)s
            OR mi.category ILIKE %(q)s
            OR mi.description ILIKE %(q)s
          )
        ORDER BY mi.id, po.observed_at DESC, value_score DESC
        LIMIT %(top_n)s
    """

    con = db.get_connection()
    with con.cursor() as cur:
        cur.execute(sql, {"q": f"%{food_query}%", "top_n": top_n})
        rows = cur.fetchall()
    con.close()

    return [dict(r) | {"value_label": value_label, "unit": unit} for r in rows]


def print_results(results: list[dict], metric: str, food_query: str):
    _, _, unit = METRICS[metric]
    metric_labels = {
        "protein":      "Protein / $",
        "calories":     "Calories / $",
        "lean_protein": "Lean Protein Score",
    }
    metric_label = metric_labels[metric]

    print(f"\nTop {len(results)} deals for \"{food_query}\" — ranked by {metric_label}\n")

    if not results:
        print("  No matches found. Try a broader search term.")
        return

    print(f"{'#':<3} {'Item':<30} {'Brand':<20} {'Price':>7}  {'Calories':>9}  {'Protein':>8}  {metric_label:>22}")
    print("-" * 105)

    for i, r in enumerate(results, 1):
        score = f"{r['value_score']} {unit}"
        print(
            f"{i:<3} {r['item']:<30} {r['brand']:<20}"
            f"  ${r['price']:>6.2f}  {r['calories']:>7.0f} kcal  {r['protein_g']:>5.1f} g  {score:>22}"
        )


def main():
    parser = argparse.ArgumentParser(description="Foodeals — find the best food deals")
    parser.add_argument("--food",   type=str, help="Food to search for (e.g. chicken, burger)")
    parser.add_argument("--metric", type=str, choices=list(METRICS), default="protein",
                        help="protein | calories | lean_protein")
    parser.add_argument("--top",    type=int, default=3, help="Number of results (default: 3)")
    args = parser.parse_args()

    print("=== Foodeals — Best Deals Finder ===")

    food_query = args.food
    if not food_query:
        food_query = input("\nWhat food are you looking for? (e.g. chicken, burger, burrito): ").strip()
        if not food_query:
            print("No input provided.")
            return

    metric = args.metric
    if not args.food:
        print("\nRank by:")
        print("  1. Protein per dollar")
        print("  2. Calories per dollar")
        print("  3. Lean protein (max protein/$, min calories)")
        choice = input("Choose [1/2/3]: ").strip()
        metric = {"1": "protein", "2": "calories", "3": "lean_protein"}.get(choice, "protein")

    results = search_deals(food_query, metric, args.top)
    print_results(results, metric, food_query)


if __name__ == "__main__":
    main()
