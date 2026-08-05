import '../services/api_service.dart';
import '../theme/lean_score.dart';

/// How the deal list is ranked.
///
/// Holds the label, the unit shown under a metric value, and the string the
/// API expects, so adding or renaming a mode is a change in one place. The
/// backend supports all three; the pre-redesign UI only exposed two.
enum RankMode {
  leanProtein(label: 'Lean Protein', unit: 'score', apiMetric: 'lean_protein'),
  proteinPerDollar(label: r'Protein/$', unit: r'g/$', apiMetric: 'protein'),
  caloriesPerDollar(
    label: r'Calories/$',
    unit: r'kcal/$',
    apiMetric: 'calories',
  );

  const RankMode({
    required this.label,
    required this.unit,
    required this.apiMetric,
  });

  final String label;

  /// Shown beneath the metric value on a card.
  final String unit;

  /// Value passed to `get_top_deals` / `get_deal_detail`.
  final String apiMetric;

  static RankMode fromApiMetric(String metric) => values.firstWhere(
    (m) => m.apiMetric == metric,
    orElse: () => RankMode.proteinPerDollar,
  );

  /// The raw metric for [deal] under this mode, or null when unavailable.
  double? valueOf(DealSummary deal) => switch (this) {
    RankMode.leanProtein => leanScore(deal.proteinPerCalorie)?.toDouble(),
    RankMode.proteinPerDollar => deal.proteinPerDollar,
    RankMode.caloriesPerDollar => deal.caloriesPerDollar,
  };

  /// [valueOf] formatted for display. Em dash when there is nothing to show,
  /// so a card never renders a bare "0" that reads as a real score.
  String format(DealSummary deal) {
    final value = valueOf(deal);
    if (value == null) return '—';
    return switch (this) {
      RankMode.leanProtein => value.round().toString(),
      RankMode.proteinPerDollar => value.toStringAsFixed(1),
      RankMode.caloriesPerDollar => value.round().toString(),
    };
  }

  /// [valueOf], for an [ItemSummary] instead of a [DealSummary] (Phase 2.2).
  double? valueOfItem(ItemSummary item) => switch (this) {
    RankMode.leanProtein => leanScore(item.proteinPerCalorie)?.toDouble(),
    RankMode.proteinPerDollar => item.proteinPerDollar,
    RankMode.caloriesPerDollar => item.caloriesPerDollar,
  };

  /// [format], for an [ItemSummary] instead of a [DealSummary] (Phase 2.2).
  String formatItem(ItemSummary item) {
    final value = valueOfItem(item);
    if (value == null) return '—';
    return switch (this) {
      RankMode.leanProtein => value.round().toString(),
      RankMode.proteinPerDollar => value.toStringAsFixed(1),
      RankMode.caloriesPerDollar => value.round().toString(),
    };
  }

  /// [valueOf], for a [DealOptionResult] — the option's own metric, deal
  /// price already applied (Phase 2.5).
  double? valueOfOption(DealOptionResult option) => switch (this) {
    RankMode.leanProtein => leanScore(option.proteinPerCalorie)?.toDouble(),
    RankMode.proteinPerDollar => option.proteinPerDollar,
    RankMode.caloriesPerDollar => option.caloriesPerDollar,
  };

  /// [format], for a [DealOptionResult] (Phase 2.5).
  String formatOption(DealOptionResult option) {
    final value = valueOfOption(option);
    if (value == null) return '—';
    return switch (this) {
      RankMode.leanProtein => value.round().toString(),
      RankMode.proteinPerDollar => value.toStringAsFixed(1),
      RankMode.caloriesPerDollar => value.round().toString(),
    };
  }

  /// [valueOf], for a [DiscountedItemRef] — that item's own standalone
  /// number at its regular, non-deal price (Phase 2.5).
  double? valueOfDiscountedItem(DiscountedItemRef item) => switch (this) {
    RankMode.leanProtein => leanScore(item.proteinPerCalorie)?.toDouble(),
    RankMode.proteinPerDollar => item.proteinPerDollar,
    RankMode.caloriesPerDollar => item.caloriesPerDollar,
  };

  /// [format], for a [DiscountedItemRef] (Phase 2.5).
  String formatDiscountedItem(DiscountedItemRef item) {
    final value = valueOfDiscountedItem(item);
    if (value == null) return '—';
    return switch (this) {
      RankMode.leanProtein => value.round().toString(),
      RankMode.proteinPerDollar => value.toStringAsFixed(1),
      RankMode.caloriesPerDollar => value.round().toString(),
    };
  }
}
