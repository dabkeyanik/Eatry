import 'api_service.dart';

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
}

/// Picks up to [maxItems] distinct items from [candidates] that fit within
/// [budget], greedily maximizing total protein.
///
/// Greedy, not an exact knapsack: sorted by protein-per-dollar descending,
/// each item is taken if it still fits in what's left of the budget and the
/// basket, skipping (not stopping at) ones that don't — a cheaper item
/// further down the list can still fit after a pricier one is skipped. This
/// is not provably optimal, but it is explainable ("your best protein-per-
/// dollar picks that fit") and correct enough for a handful of candidates;
/// an exact DP is the natural upgrade if greedy is ever shown to leave real
/// protein on the table.
///
/// No repeats: an unbounded knapsack over protein-per-dollar degenerates
/// into "buy N of the single cheapest high-protein item," which is a
/// solver artifact, not a real order. Distinct items produces a basket that
/// reads as one.
///
/// Candidates missing `proteinG`, priced at 0 or below, or priced above the
/// whole budget on their own are excluded rather than guessed around.
BasketResult buildBasket(
  List<ItemSummary> candidates, {
  required double budget,
  int maxItems = 4,
}) {
  final eligible =
      candidates
          .where(
            (item) =>
                item.proteinG != null &&
                item.proteinG! > 0 &&
                item.price > 0 &&
                item.price <= budget,
          )
          .toList()
        ..sort((a, b) => (b.proteinPerDollar ?? 0).compareTo(
              a.proteinPerDollar ?? 0,
            ));

  final picked = <ItemSummary>[];
  var remaining = budget;

  for (final item in eligible) {
    if (picked.length >= maxItems) {
      break;
    }
    if (item.price > remaining) {
      continue;
    }
    picked.add(item);
    remaining -= item.price;
  }

  return BasketResult(items: picked);
}
