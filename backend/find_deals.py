"""
find_deals.py — find the top N food deals by protein/$ or calories/$
Usage:
  python find_deals.py                        (interactive)
  python find_deals.py --food chicken         (defaults to protein/$, top 3)
  python find_deals.py --food burger --metric calories --top 5
"""

import argparse
import db


def search_deals(food_query: str, metric: str, top_n: int = 3) -> list[dict]:
    if metric == "protein":
        value_col = "ROUND(n.protein_g / ip.price, 2)"
        value_label = "protein_per_dollar"
        unit = "g protein"
    else:
        value_col = "ROUND(n.calories / ip.price, 2)"
        value_label = "calories_per_dollar"
        unit = "kcal"

    sql = f"""
        SELECT
            mi.name      AS item,
            r.name       AS restaurant,
            a.name       AS app,
            ip.price     AS price,
            n.calories   AS calories,
            n.protein_g  AS protein_g,
            {value_col}  AS value_score
        FROM menu_items    mi
        JOIN restaurants   r  ON r.id = mi.restaurant_id
        JOIN item_prices   ip ON ip.menu_item_id = mi.id
        JOIN apps          a  ON a.id = ip.app_id
        JOIN nutrition     n  ON n.menu_item_id = mi.id
        WHERE ip.price > 0
          AND (
            mi.name          ILIKE %(q)s
            OR r.name        ILIKE %(q)s
            OR mi.category   ILIKE %(q)s
            OR mi.description ILIKE %(q)s
          )
        ORDER BY value_score DESC
        LIMIT %(top_n)s
    """

    con = db.get_connection()
    with con.cursor() as cur:
        cur.execute(sql, {"q": f"%{food_query}%", "top_n": top_n})
        rows = cur.fetchall()
    con.close()

    return [dict(r) | {"value_label": value_label, "unit": unit} for r in rows]


def print_results(results: list[dict], metric: str, food_query: str):
    metric_label = "Protein / $" if metric == "protein" else "Calories / $"
    print(f"\nTop {len(results)} deals for \"{food_query}\" — ranked by {metric_label}\n")

    if not results:
        print("  No matches found. Try a broader search term.")
        return

    print(f"{'#':<3} {'Item':<30} {'Restaurant':<16} {'App':<12} {'Price':>7}  {'Calories':>9}  {'Protein':>8}  {metric_label:>14}")
    print("-" * 105)

    for i, r in enumerate(results, 1):
        score = f"{r['value_score']} {r['unit']}/$"
        print(
            f"{i:<3} {r['item']:<30} {r['restaurant']:<16} {r['app']:<12}"
            f"  ${r['price']:>6.2f}  {r['calories']:>7.0f} kcal  {r['protein_g']:>5.1f} g  {score:>14}"
        )


def main():
    parser = argparse.ArgumentParser(description="Foodeals — find the best food deals")
    parser.add_argument("--food",   type=str, help="Food to search for (e.g. chicken, burger)")
    parser.add_argument("--metric", type=str, choices=["protein", "calories"], default="protein")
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
        choice = input("Choose [1/2]: ").strip()
        metric = "protein" if choice != "2" else "calories"

    results = search_deals(food_query, metric, args.top)
    print_results(results, metric, food_query)


if __name__ == "__main__":
    main()
