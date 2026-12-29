import '../services/api_service.dart';

/// Calories needed for 1 g of protein — the reciprocal of protein-per-calorie
/// (`protein_g / calories`), which is what every RPC actually sorts on.
///
/// Lower is leaner: a McDouble at 0.0564 g/kcal is 1 / 0.0564 ≈ 17.7 calories
/// per gram of protein, so it takes fewer calories than a dessert or fries
/// (both well above 80) to get the same gram of protein. Ranking by highest
/// protein-per-calorie DESC and ranking by lowest calories-per-gram ASC are
/// the same order — reciprocal of a positive number is monotonically
/// decreasing — so no server-side change is needed, only the displayed unit.
///
/// Returns null when there is nothing to divide, so a card never renders a
/// misleading number.
double? _caloriesPerGramProtein(double? proteinPerCalorie) {
  if (proteinPerCalorie == null || proteinPerCalorie <= 0) {
    return null;
  }
  return 1 / proteinPerCalorie;
}

/// Calories per gram of protein times dollars per gram of protein — the
/// site's "Lean/\$" score (website/generate.py `lean_value`). Lower is
/// better: lean protein that is also cheap. Dividing the lean score by price
/// instead would rank the pricier of two equally lean items first.
///
/// Equal to 1 / (protein-per-calorie × protein-per-dollar), so it needs no
/// new server metric. Null when either factor is missing.
double? leanValueOf(double? proteinPerCalorie, double? proteinPerDollar) {
  if (proteinPerCalorie == null ||
      proteinPerCalorie <= 0 ||
      proteinPerDollar == null ||
      proteinPerDollar <= 0) {
    return null;
  }
  return 1 / (proteinPerCalorie * proteinPerDollar);
}

/// How the deal list is ranked.
///
/// Holds the label, the unit shown under a metric value, and the string the
/// API expects, so adding or renaming a mode is a change in one place. The
/// backend sorts the first three; [leanValue] is sorted in the app (see
/// `ApiService.getTopItems`), as the site does.
enum RankMode {
  leanProtein(label: 'Lean Protein', unit: 'cal/g', apiMetric: 'lean_protein'),
  proteinPerDollar(label: r'Protein/$', unit: r'g/$', apiMetric: 'protein'),
  caloriesPerDollar(
    label: r'Calories/$',
    unit: r'kcal/$',
    apiMetric: 'calories',
  ),
  // No unit: cal/g × $/g has no unit a reader would recognise. The site
  // shows it bare too.
  leanValue(label: r'Lean/$', unit: '', apiMetric: 'lean_value');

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
    RankMode.leanProtein => _caloriesPerGramProtein(deal.proteinPerCalorie),
    RankMode.proteinPerDollar => deal.proteinPerDollar,
    RankMode.caloriesPerDollar => deal.caloriesPerDollar,
    RankMode.leanValue => leanValueOf(
      deal.proteinPerCalorie,
      deal.proteinPerDollar,
    ),
  };

  /// [valueOf] formatted for display. Em dash when there is nothing to show,
  /// so a card never renders a bare "0" that reads as a real value.
  String format(DealSummary deal) {
    final value = valueOf(deal);
    if (value == null) return '—';
    return switch (this) {
      RankMode.leanProtein => value.toStringAsFixed(1),
      RankMode.proteinPerDollar => value.toStringAsFixed(1),
      RankMode.caloriesPerDollar => value.round().toString(),
      RankMode.leanValue => value.toStringAsFixed(2),
    };
  }

  /// [valueOf], for an [ItemSummary] instead of a [DealSummary] (Phase 2.2).
  double? valueOfItem(ItemSummary item) => switch (this) {
    RankMode.leanProtein => _caloriesPerGramProtein(item.proteinPerCalorie),
    RankMode.proteinPerDollar => item.proteinPerDollar,
    RankMode.caloriesPerDollar => item.caloriesPerDollar,
    RankMode.leanValue => leanValueOf(
      item.proteinPerCalorie,
      item.proteinPerDollar,
    ),
  };

  /// [format], for an [ItemSummary] instead of a [DealSummary] (Phase 2.2).
  String formatItem(ItemSummary item) {
    final value = valueOfItem(item);
    if (value == null) return '—';
    return switch (this) {
      RankMode.leanProtein => value.toStringAsFixed(1),
      RankMode.proteinPerDollar => value.toStringAsFixed(1),
      RankMode.caloriesPerDollar => value.round().toString(),
      RankMode.leanValue => value.toStringAsFixed(2),
    };
  }

  /// [valueOf], for a [DealOptionResult] — the option's own metric, deal
  /// price already applied (Phase 2.5).
  double? valueOfOption(DealOptionResult option) => switch (this) {
    RankMode.leanProtein => _caloriesPerGramProtein(option.proteinPerCalorie),
    RankMode.proteinPerDollar => option.proteinPerDollar,
    RankMode.caloriesPerDollar => option.caloriesPerDollar,
    RankMode.leanValue => leanValueOf(
      option.proteinPerCalorie,
      option.proteinPerDollar,
    ),
  };

  /// [format], for a [DealOptionResult] (Phase 2.5).
  String formatOption(DealOptionResult option) {
    final value = valueOfOption(option);
    if (value == null) return '—';
    return switch (this) {
      RankMode.leanProtein => value.toStringAsFixed(1),
      RankMode.proteinPerDollar => value.toStringAsFixed(1),
      RankMode.caloriesPerDollar => value.round().toString(),
      RankMode.leanValue => value.toStringAsFixed(2),
    };
  }

  /// [valueOf], for a [DiscountedItemRef] — that item's own standalone
  /// number at its regular, non-deal price (Phase 2.5).
  double? valueOfDiscountedItem(DiscountedItemRef item) => switch (this) {
    RankMode.leanProtein => _caloriesPerGramProtein(item.proteinPerCalorie),
    RankMode.proteinPerDollar => item.proteinPerDollar,
    RankMode.caloriesPerDollar => item.caloriesPerDollar,
    RankMode.leanValue => leanValueOf(
      item.proteinPerCalorie,
      item.proteinPerDollar,
    ),
  };

  /// [format], for a [DiscountedItemRef] (Phase 2.5).
  String formatDiscountedItem(DiscountedItemRef item) {
    final value = valueOfDiscountedItem(item);
    if (value == null) return '—';
    return switch (this) {
      RankMode.leanProtein => value.toStringAsFixed(1),
      RankMode.proteinPerDollar => value.toStringAsFixed(1),
      RankMode.caloriesPerDollar => value.round().toString(),
      RankMode.leanValue => value.toStringAsFixed(2),
    };
  }
}
