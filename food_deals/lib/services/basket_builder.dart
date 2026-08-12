import 'api_service.dart';

/// What [buildBasket] maximizes per dollar. Mirrors two of [RankMode]'s
/// three metrics (protein-per-dollar, calories-per-dollar) — lean-protein
/// isn't offered here since "maximize calories per gram of protein" is a
/// less legible basket goal than the two direct totals.
enum BasketGoal {
  protein('Protein'),
  calories('Calories');

  const BasketGoal(this.label);

  final String label;
}

/// A combination of distinct items chosen to fit a budget.
///
/// [items] is never a list of duplicates — see [buildBasket]'s doc comment
/// for why quantities aren't a v1 concept.
class BasketResult {
  BasketResult({required this.items});

  final List<ItemSummary> items;

  bool get isEmpty => items.isEmpty;

  double get totalPrice =>
      items.fold(0, (sum, item) => sum + item.price);

  double get totalProteinG =>
      items.fold(0, (sum, item) => sum + (item.proteinG ?? 0));

  double get totalCalories =>
      items.fold(0, (sum, item) => sum + (item.calories ?? 0));

  /// The basket's own protein-per-dollar, for comparison against any single
  /// item's — the reason to build a basket instead of just buying the #1
  /// ranked item is that a combination can beat it.
  double? get proteinPerDollar =>
      totalPrice > 0 ? totalProteinG / totalPrice : null;

  double? get caloriesPerDollar =>
      totalPrice > 0 ? totalCalories / totalPrice : null;
}

double? _perDollarValue(ItemSummary item, BasketGoal goal) => switch (goal) {
  BasketGoal.protein => item.proteinPerDollar,
  BasketGoal.calories => item.caloriesPerDollar,
};

/// Picks up to [maxItems] distinct items from [candidates] that fit within
/// [budget], greedily maximizing total protein or total calories (see
/// [goal]). A null [budget] means no price ceiling at all — [maxItems]
/// alone bounds the result.
///
/// Greedy, not an exact knapsack: sorted by the goal's per-dollar metric
/// descending, each item is taken if it still fits in what's left of the
/// budget and the basket, skipping (not stopping at) ones that don't — a
/// cheaper item further down the list can still fit after a pricier one is
/// skipped. This is not provably optimal, but it is explainable ("your
/// best picks that fit") and correct enough for a handful of candidates; an
/// exact DP is the natural upgrade if greedy is ever shown to leave real
/// value on the table.
///
/// No repeats: an unbounded knapsack over a per-dollar metric degenerates
/// into "buy N of the single cheapest item," which is a solver artifact,
/// not a real order. Distinct items produces a basket that reads as one.
///
/// Candidates missing `proteinG`, priced at 0 or below, or (when a budget
/// is given) priced above it on their own are excluded rather than guessed
/// around. Every candidate still needs a protein figure even when maximizing
/// calories — this app never ranks anything without one — but calories is
/// only required to be present when it's the goal being maximized, since
/// `get_top_items` already guarantees both are non-null on anything it
/// returns; the check here is defensive, not load-bearing.
BasketResult buildBasket(
  List<ItemSummary> candidates, {
  double? budget,
  BasketGoal goal = BasketGoal.protein,
  int maxItems = 4,
}) {
  final eligible =
      candidates
          .where(
            (item) =>
                item.proteinG != null &&
                item.proteinG! > 0 &&
                item.price > 0 &&
                (budget == null || item.price <= budget) &&
                (goal != BasketGoal.calories || item.calories != null),
          )
          .toList()
        ..sort(
          (a, b) => (_perDollarValue(b, goal) ?? 0).compareTo(
            _perDollarValue(a, goal) ?? 0,
          ),
        );

  final picked = <ItemSummary>[];
  var remaining = budget;

  for (final item in eligible) {
    if (picked.length >= maxItems) {
      break;
    }
    if (remaining != null && item.price > remaining) {
      continue;
    }
    picked.add(item);
    if (remaining != null) {
      remaining -= item.price;
    }
  }

  return BasketResult(items: picked);
}
