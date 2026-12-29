import 'dart:async';
import 'dart:convert';
import 'dart:math' as math;

import 'package:flutter/foundation.dart';
import 'package:supabase_flutter/supabase_flutter.dart';
import 'package:url_launcher/url_launcher.dart';

Map<String, dynamic> normalizeRpcJsonRow(
  Map<String, dynamic> row, {
  String? expectedKey,
}) {
  if (expectedKey != null) {
    final nested = row[expectedKey];
    if (nested is Map<String, dynamic>) {
      return nested;
    }
  }

  if (row.length == 1) {
    final nested = row.values.first;
    if (nested is Map<String, dynamic>) {
      return nested;
    }
  }

  return row;
}

const Set<String> _searchStopWords = {
  'a',
  'an',
  'and',
  'best',
  'deal',
  'deals',
  'find',
  'for',
  'food',
  'get',
  'i',
  'in',
  'me',
  'my',
  'near',
  'nearby',
  'please',
  'show',
  'the',
  'to',
  'want',
  'with',
};

const Map<String, List<String>> _searchConceptAliases = {
  'burger': [
    'burger',
    'burgers',
    'whopper',
    'whoppers',
    'cheeseburger',
    'cheeseburgers',
    'hamburger',
    'hamburgers',
    'big mac',
    'mcdouble',
    'double stack',
  ],
  'chicken': [
    'chicken',
    'nugget',
    'nuggets',
    'tender',
    'tenders',
    'crispy',
    'wrap',
    'wraps',
    'snack wrap',
    'royal crispy',
    'original chicken',
    'mcchicken',
  ],
  'fries': ['fries', 'fry', 'hash brown', 'hash browns'],
  'breakfast': [
    'breakfast',
    'biscuit',
    'biscuits',
    'mcgriddle',
    'mcgriddles',
    'croissant',
    'croissants',
    'breakfast burrito',
  ],
  'dessert': ['dessert', 'shake', 'shakes', 'frosty', 'soft serve', 'cone'],
  'drink': ['drink', 'drinks', 'coffee', 'soda', 'soft drink', 'float', 'tea'],
  'value': ['cheap', 'budget', 'value', 'savings', 'deal', 'deals'],
  'protein': ['protein', 'high protein'],
  'lean_protein': ['lean', 'lean protein', 'low calorie', 'low cal'],
};

const Map<String, List<String>> _brandSearchAliases = {
  'mcdonald_s': [
    'mcdonalds',
    'mcdonald',
    'big mac',
    'mcdouble',
    'mcchicken',
    'mcgriddle',
    'snack wrap',
  ],
  'burger_king': [
    'burger king',
    'bk',
    'whopper',
    'impossible whopper',
    'royal crispy',
  ],
  'wendy_s': ['wendys', 'wendy', 'frosty', 'double stack', 'asiago'],
};

String normalizeSearchText(String value) {
  return value
      .toLowerCase()
      .replaceAll("'", '')
      .replaceAll('&', ' and ')
      .replaceAll(RegExp(r'[^a-z0-9]+'), ' ')
      .replaceAll(RegExp(r'\s+'), ' ')
      .trim();
}

List<String> extractSearchTokens(String query) {
  final normalized = normalizeSearchText(query);
  if (normalized.isEmpty) {
    return const [];
  }
  return normalized
      .split(' ')
      .where((token) => token.isNotEmpty && !_searchStopWords.contains(token))
      .toSet()
      .toList();
}

Set<String> inferBrandSlugsFromQuery(String query) {
  final normalized = normalizeSearchText(query);
  if (normalized.isEmpty) {
    return const {};
  }

  final matches = <String>{};
  _brandSearchAliases.forEach((brandSlug, aliases) {
    if (aliases.any(normalized.contains)) {
      matches.add(brandSlug);
    }
  });
  return matches;
}

Set<String> extractSearchConcepts(String query) {
  final normalized = normalizeSearchText(query);
  if (normalized.isEmpty) {
    return const {};
  }

  final concepts = <String>{};
  _searchConceptAliases.forEach((concept, aliases) {
    if (aliases.any(normalized.contains)) {
      concepts.add(concept);
    }
  });
  return concepts;
}

/// Expands [query] with any `search_aliases.canonical_phrase` whose `phrase`
/// appears in it (Phase 2.3), so a query like "dlt" also matches an item
/// titled "Doritos Locos Tacos" even though the two share no substring.
///
/// A no-op when [aliases] is empty (e.g. the fetch failed) or nothing in the
/// query matches — callers can pass this straight into the existing
/// substring-based scoring below unchanged.
String expandQueryWithAliases(String query, Map<String, String> aliases) {
  final normalizedQuery = normalizeSearchText(query);
  if (normalizedQuery.isEmpty || aliases.isEmpty) {
    return query;
  }

  final additions = <String>[];
  for (final entry in aliases.entries) {
    final normalizedPhrase = normalizeSearchText(entry.key);
    final normalizedCanonical = normalizeSearchText(entry.value);
    if (normalizedPhrase.isEmpty) {
      continue;
    }
    if (normalizedQuery.contains(normalizedPhrase) &&
        !normalizedQuery.contains(normalizedCanonical)) {
      additions.add(entry.value);
    }
  }

  if (additions.isEmpty) {
    return query;
  }
  return '$query ${additions.join(' ')}';
}

double metricValueForDeal(DealSummary deal, String metric) {
  switch (metric) {
    case 'lean_value':
      // Higher-is-better form of RankMode.leanValue (its reciprocal).
      return _leanValueScore(deal.proteinPerCalorie, deal.proteinPerDollar);
    case 'lean_protein':
      return deal.proteinPerCalorie ?? -1;
    case 'calories':
      return deal.caloriesPerDollar ?? -1;
    case 'protein':
    default:
      return deal.proteinPerDollar ?? -1;
  }
}

double scoreDealForSearch(DealSummary deal, String query) {
  final normalizedQuery = normalizeSearchText(query);
  if (normalizedQuery.isEmpty) {
    return 0;
  }

  final haystack = normalizeSearchText(
    [
      deal.title,
      deal.subtitle,
      deal.restaurant,
      deal.dealType,
      deal.optionLabel ?? '',
      deal.app,
    ].join(' '),
  );
  if (haystack.isEmpty) {
    return 0;
  }

  final tokens = extractSearchTokens(query);
  final concepts = extractSearchConcepts(query);
  var score = 0.0;

  if (haystack.contains(normalizedQuery)) {
    score += 18;
  }

  for (final token in tokens) {
    if (haystack.contains(token)) {
      score += 4;
    }
  }

  for (final concept in concepts) {
    final aliases = _searchConceptAliases[concept] ?? const [];
    if (aliases.any(haystack.contains)) {
      score += 7;
    }
  }

  if (concepts.contains('protein')) {
    score += (deal.proteinPerDollar ?? 0) * 0.4;
  }
  if (concepts.contains('lean_protein')) {
    score += (deal.proteinPerCalorie ?? 0) * 140;
  }
  if (concepts.contains('value')) {
    score += (deal.valueScore ?? 0) * 2;
    score += (deal.savings ?? 0) * 0.25;
  }
  if (tokens.contains('app') && deal.requiresApp) {
    score += 2;
  }
  if ((tokens.contains('reward') || tokens.contains('rewards')) &&
      deal.requiresLoyalty) {
    score += 2;
  }

  final inferredBrands = inferBrandSlugsFromQuery(query);
  if (inferredBrands.contains(deal.brandSlug)) {
    score += 10;
  }

  return score;
}

class _ScoredSearchDeal {
  const _ScoredSearchDeal({required this.deal, required this.score});

  final DealSummary deal;
  final double score;
}

List<DealSummary> rerankDealsForSearch(
  List<DealSummary> deals,
  String query, {
  String metric = 'protein',
}) {
  final normalizedQuery = normalizeSearchText(query);
  if (normalizedQuery.isEmpty) {
    return deals;
  }

  final scoredDeals = deals
      .map(
        (deal) => _ScoredSearchDeal(
          deal: deal,
          score: scoreDealForSearch(deal, normalizedQuery),
        ),
      )
      .where((scored) => scored.score > 0)
      .toList();

  scoredDeals.sort((a, b) {
    final scoreCompare = b.score.compareTo(a.score);
    if (scoreCompare != 0) {
      return scoreCompare;
    }

    final metricCompare = metricValueForDeal(
      b.deal,
      metric,
    ).compareTo(metricValueForDeal(a.deal, metric));
    if (metricCompare != 0) {
      return metricCompare;
    }

    return a.deal.overallRank.compareTo(b.deal.overallRank);
  });

  return scoredDeals.map((scored) => scored.deal).toList();
}

// ── Item search (Phase 2.2) ─────────────────────────────────────────────────
// Mirrors the deal scoring above field-for-field. Kept as a parallel set of
// functions rather than a shared generic: the two types diverge in exactly
// the fields a generic would need to abstract over (requiresApp/requiresLoyalty
// exist on a deal unconditionally, only on an item's optional [ItemSummary.deal]).

/// protein-per-calorie × protein-per-dollar: the reciprocal of the Lean/\$
/// score, so higher is better like every other sort key here. -1 when
/// either is missing, which sorts last.
double _leanValueScore(double? proteinPerCalorie, double? proteinPerDollar) {
  if (proteinPerCalorie == null ||
      proteinPerCalorie <= 0 ||
      proteinPerDollar == null ||
      proteinPerDollar <= 0) {
    return -1;
  }
  return proteinPerCalorie * proteinPerDollar;
}

/// [items] best-first by Lean/\$; ties keep their order. Items missing
/// protein or calories go last.
List<ItemSummary> sortItemsByLeanValue(List<ItemSummary> items) {
  final indexed = items.asMap().entries.toList()
    ..sort((a, b) {
      final byScore = metricValueForItem(
        b.value,
        'lean_value',
      ).compareTo(metricValueForItem(a.value, 'lean_value'));
      return byScore != 0 ? byScore : a.key.compareTo(b.key);
    });
  return [for (final e in indexed) e.value];
}

double metricValueForItem(ItemSummary item, String metric) {
  switch (metric) {
    case 'lean_value':
      return _leanValueScore(item.proteinPerCalorie, item.proteinPerDollar);
    case 'lean_protein':
      return item.proteinPerCalorie ?? -1;
    case 'calories':
      return item.caloriesPerDollar ?? -1;
    case 'protein':
    default:
      return item.proteinPerDollar ?? -1;
  }
}

double scoreItemForSearch(ItemSummary item, String query) {
  final normalizedQuery = normalizeSearchText(query);
  if (normalizedQuery.isEmpty) {
    return 0;
  }

  final haystack = normalizeSearchText(
    [item.title, item.brandName, item.category ?? '', item.itemKind ?? '']
        .join(' '),
  );
  if (haystack.isEmpty) {
    return 0;
  }

  final tokens = extractSearchTokens(query);
  final concepts = extractSearchConcepts(query);
  var score = 0.0;

  if (haystack.contains(normalizedQuery)) {
    score += 18;
  }

  for (final token in tokens) {
    if (haystack.contains(token)) {
      score += 4;
    }
  }

  for (final concept in concepts) {
    final aliases = _searchConceptAliases[concept] ?? const [];
    if (aliases.any(haystack.contains)) {
      score += 7;
    }
  }

  if (concepts.contains('protein')) {
    score += (item.proteinPerDollar ?? 0) * 0.4;
  }
  if (concepts.contains('lean_protein')) {
    score += (item.proteinPerCalorie ?? 0) * 140;
  }

  final inferredBrands = inferBrandSlugsFromQuery(query);
  if (inferredBrands.contains(item.brandSlug)) {
    score += 10;
  }

  return score;
}

class _ScoredSearchItem {
  const _ScoredSearchItem({required this.item, required this.score});

  final ItemSummary item;
  final double score;
}

List<ItemSummary> rerankItemsForSearch(
  List<ItemSummary> items,
  String query, {
  String metric = 'protein',
}) {
  final normalizedQuery = normalizeSearchText(query);
  if (normalizedQuery.isEmpty) {
    return items;
  }

  final scoredItems = items
      .map(
        (item) => _ScoredSearchItem(
          item: item,
          score: scoreItemForSearch(item, normalizedQuery),
        ),
      )
      .where((scored) => scored.score > 0)
      .toList();

  scoredItems.sort((a, b) {
    final scoreCompare = b.score.compareTo(a.score);
    if (scoreCompare != 0) {
      return scoreCompare;
    }

    final metricCompare = metricValueForItem(
      b.item,
      metric,
    ).compareTo(metricValueForItem(a.item, metric));
    if (metricCompare != 0) {
      return metricCompare;
    }

    return a.item.overallRank.compareTo(b.item.overallRank);
  });

  return scoredItems.map((scored) => scored.item).toList();
}

String _titleCaseWords(String raw) {
  return raw
      .split(RegExp(r'\s+'))
      .where((part) => part.isNotEmpty)
      .map((part) => '${part[0].toUpperCase()}${part.substring(1)}')
      .join(' ');
}

String _fallbackBrandName(String brandSlug) {
  const overrides = {
    'mcdonald_s': "McDonald's",
    'wendy_s': "Wendy's",
    'burger_king': 'Burger King',
    'jack_in_the_box': 'Jack in the Box',
    'whataburger': 'Whataburger',
    'sonic_drive_in': 'Sonic Drive-In',
  };
  final compact = brandSlug.trim();
  if (compact.isEmpty) {
    return '';
  }
  final override = overrides[compact];
  if (override != null) {
    return override;
  }
  if (compact.endsWith('_s') && compact.length > 2) {
    return "${_titleCaseWords(compact.substring(0, compact.length - 2).replaceAll('_', ' '))}'s";
  }
  return _titleCaseWords(compact.replaceAll('_', ' '));
}

String _rowString(Map<String, dynamic> row, List<String> keys) {
  for (final key in keys) {
    final value = row[key]?.toString().trim();
    if (value != null && value.isNotEmpty) {
      return value;
    }
  }
  return '';
}

class CouponLinks {
  CouponLinks({
    required this.code,
    required this.imageUrl,
    required this.pdfUrl,
    required this.galleryUrl,
    required this.claimUrl,
    required this.detailUrlCandidate,
  });

  final String? code;
  final String? imageUrl;
  final String? pdfUrl;
  final String? galleryUrl;
  final String? claimUrl;
  final String? detailUrlCandidate;

  factory CouponLinks.fromJson(Map<String, dynamic> json) {
    return CouponLinks(
      code: json['code']?.toString().trim(),
      imageUrl: json['image_url']?.toString().trim(),
      pdfUrl: json['pdf_url']?.toString().trim(),
      galleryUrl: json['gallery_url']?.toString().trim(),
      claimUrl: json['claim_url']?.toString().trim(),
      detailUrlCandidate: json['detail_url_candidate']?.toString().trim(),
    );
  }
}

class DealSummary {
  DealSummary({
    required this.dealId,
    required this.optionId,
    required this.title,
    required this.brandSlug,
    required this.restaurant,
    required this.dealType,
    required this.requiresApp,
    required this.requiresLoyalty,
    required this.app,
    required this.platformSlug,
    required this.storeExternalId,
    required this.listingUrl,
    required this.price,
    required this.regularPrice,
    required this.savings,
    required this.calories,
    required this.proteinG,
    required this.valueScore,
    required this.proteinPerDollar,
    required this.proteinPerCalorie,
    required this.caloriesPerDollar,
    required this.overallRank,
    required this.brandRank,
    required this.optionLabel,
    required this.couponLinks,
  });

  final String dealId;
  final String optionId;
  final String title;
  final String brandSlug;
  final String restaurant;
  final String dealType;
  final bool requiresApp;
  final bool requiresLoyalty;
  final String app;
  final String? platformSlug;
  final String? storeExternalId;
  final String? listingUrl;
  final double price;
  final double? regularPrice;
  final double? savings;
  final double? calories;
  final double? proteinG;
  final double? valueScore;
  final double? proteinPerDollar;
  final double? proteinPerCalorie;
  final double? caloriesPerDollar;
  final int overallRank;
  final int brandRank;
  final String? optionLabel;
  final CouponLinks? couponLinks;

  String get subtitle =>
      optionLabel?.trim().isNotEmpty == true ? optionLabel! : title;

  double? get costPerProteinG {
    if (proteinPerDollar == null || proteinG == null || proteinG == 0) {
      return null;
    }
    return price / proteinG!;
  }

  factory DealSummary.fromJson(Map<String, dynamic> json) {
    final brand = (json['brand'] as Map<String, dynamic>? ?? const {});
    final metrics = (json['metrics'] as Map<String, dynamic>? ?? const {});
    final ranks = (json['ranks'] as Map<String, dynamic>? ?? const {});
    final dealId = (json['deal_id'] ?? json['id'] ?? json['rank'] ?? '')
        .toString();
    final optionId = (json['option_id'] ?? json['optionId'] ?? dealId)
        .toString();
    final title = (json['title'] ?? json['raw_title'] ?? json['item'] ?? '')
        .toString();
    final brandSlug = (brand['slug'] ?? json['brand_slug'] ?? '').toString();
    // Handles both nested brand.name (old HTTP API) and flat brand_name (RPC)
    final restaurant =
        (brand['name'] ??
                json['brand_name'] ??
                json['restaurant'] ??
                json['brand'] ??
                '')
            .toString();
    final dealType = (json['deal_type'] ?? '').toString();
    final app = (json['app'] ?? '').toString();
    final platformSlug = (json['platform_slug'] ?? json['platformSlug'])
        ?.toString()
        .trim();
    final storeExternalId =
        (json['store_external_id'] ?? json['storeExternalId'])
            ?.toString()
            .trim();
    final listingUrl = (json['listing_url'] ?? json['listingUrl'])
        ?.toString()
        .trim();
    final couponLinks = json['coupon_links'] is Map<String, dynamic>
        ? CouponLinks.fromJson(json['coupon_links'] as Map<String, dynamic>)
        : null;

    final price =
        (json['price'] as num?)?.toDouble() ??
        (json['out_of_pocket'] as num?)?.toDouble() ??
        0;
    final regularPrice = (json['regular_price'] as num?)?.toDouble();
    final savings = (json['savings'] as num?)?.toDouble();
    final calories =
        (json['calories'] as num?)?.toDouble() ??
        (json['total_calories'] as num?)?.toDouble();
    final proteinG =
        (json['protein_g'] as num?)?.toDouble() ??
        (json['total_protein_g'] as num?)?.toDouble();

    double? valueScore = (json['value_score'] as num?)?.toDouble();
    if (valueScore == null && savings != null && price > 0) {
      valueScore = savings / price;
    }

    return DealSummary(
      dealId: dealId,
      optionId: optionId,
      title: title,
      brandSlug: brandSlug,
      restaurant: restaurant,
      dealType: dealType,
      requiresApp: json['requires_app'] == true,
      requiresLoyalty: json['requires_loyalty'] == true,
      app: app,
      platformSlug: platformSlug?.isNotEmpty == true ? platformSlug : null,
      storeExternalId: storeExternalId?.isNotEmpty == true
          ? storeExternalId
          : null,
      listingUrl: listingUrl?.isNotEmpty == true ? listingUrl : null,
      price: price,
      regularPrice: regularPrice,
      savings: savings,
      calories: calories,
      proteinG: proteinG,
      valueScore: valueScore,
      proteinPerDollar:
          (metrics['protein_per_dollar'] as num?)?.toDouble() ??
          (json['protein_per_dollar'] as num?)?.toDouble(),
      proteinPerCalorie:
          (metrics['protein_per_calorie'] as num?)?.toDouble() ??
          (json['protein_per_calorie'] as num?)?.toDouble(),
      caloriesPerDollar:
          (metrics['calories_per_dollar'] as num?)?.toDouble() ??
          (json['calories_per_dollar'] as num?)?.toDouble(),
      // Handles both nested ranks.overall (old) and flat rank_overall (RPC)
      overallRank:
          (ranks['overall'] as num?)?.toInt() ??
          (json['overall_rank'] as num?)?.toInt() ??
          (json['rank_overall'] as num?)?.toInt() ??
          (json['rank'] as num?)?.toInt() ??
          0,
      brandRank:
          (ranks['brand'] as num?)?.toInt() ??
          (json['brand_rank'] as num?)?.toInt() ??
          (json['rank_brand'] as num?)?.toInt() ??
          0,
      optionLabel: (json['option_label'] as String?)?.trim(),
      couponLinks: couponLinks,
    );
  }

  /// Rebuilds a summary from a detail payload, for deals opened by direct link
  /// (`/deals/<id>`) rather than by tapping a card in a ranked list.
  ///
  /// `get_deal_detail` does not select `listing_url`, `store_external_id` or
  /// `platform_slug`, so those stay null here. DoorDash links still resolve via
  /// the brand-name slug; Uber Eats needs the store UUID and will fall back to
  /// its "couldn't open" message.
  factory DealSummary.fromDetail(
    DealDetailResult detail, {
    DealOptionResult? option,
  }) {
    final best =
        option ??
        (detail.options.isEmpty
            ? null
            : detail.options.reduce(
                (a, b) =>
                    b.overallRank > 0 && b.overallRank < a.overallRank ? b : a,
              ));

    final price = best?.price ?? 0;
    final savings = best?.savings;
    return DealSummary(
      dealId: detail.dealId,
      optionId: best?.optionId ?? detail.dealId,
      title: detail.title,
      brandSlug: detail.brandSlug,
      restaurant: detail.brandName,
      dealType: detail.dealType,
      requiresApp: detail.requiresApp,
      requiresLoyalty: detail.requiresLoyalty,
      app: '',
      platformSlug: null,
      storeExternalId: null,
      listingUrl: null,
      price: price,
      regularPrice: best?.regularPrice,
      savings: savings,
      calories: best?.calories,
      proteinG: best?.proteinG,
      valueScore: (savings != null && price > 0) ? savings / price : null,
      proteinPerDollar: best?.proteinPerDollar,
      proteinPerCalorie: best?.proteinPerCalorie,
      caloriesPerDollar: best?.caloriesPerDollar,
      overallRank: best?.overallRank ?? 0,
      brandRank: best?.brandRank ?? 0,
      optionLabel: best?.optionLabel,
      couponLinks: detail.couponLinks,
    );
  }
}

/// The deal an [ItemSummary] currently carries, if any.
///
/// A subset of [DealSummary]'s fields: `get_top_items` doesn't select
/// `listing_url` or `store_external_id` for the attached deal, because doing
/// so would mean re-deriving them per item on every ranking query rather than
/// once when a deal is actually opened. [ItemSummary.toDealSummary] fills
/// those in as null, the same way [DealSummary.fromDetail] already does for
/// deals opened by direct link — an already-exercised path, not a new one.
class ItemDealBadge {
  ItemDealBadge({
    required this.dealId,
    required this.title,
    required this.dealType,
    required this.requiresApp,
    required this.requiresLoyalty,
  });

  final String dealId;
  final String title;
  final String dealType;
  final bool requiresApp;
  final bool requiresLoyalty;

  factory ItemDealBadge.fromJson(Map<String, dynamic> json) {
    return ItemDealBadge(
      dealId: (json['deal_id'] ?? '').toString(),
      title: (json['title'] ?? '').toString(),
      dealType: (json['deal_type'] ?? '').toString(),
      requiresApp: json['requires_app'] == true,
      requiresLoyalty: json['requires_loyalty'] == true,
    );
  }
}

/// The nearest active physical location of an item's brand, when a search
/// was made with a location. Availability, not a checked-nearby price — see
/// the `get_top_items_location` migration's header comment: every price is
/// still a national-average estimate regardless of this field.
class ItemNearestLocation {
  ItemNearestLocation({required this.distanceM, required this.name, this.address});

  final double distanceM;
  final String name;
  final String? address;

  factory ItemNearestLocation.fromJson(Map<String, dynamic> json) {
    return ItemNearestLocation(
      distanceM: (json['distance_m'] as num?)?.toDouble() ?? 0,
      name: (json['name'] ?? '').toString(),
      address: (json['address'] as String?)?.trim(),
    );
  }

  /// Matches the km/m convention already used for map distances in this app.
  String get label => distanceM >= 1000
      ? '${(distanceM / 1000).toStringAsFixed(1)} km away'
      : '${distanceM.round()} m away';
}

/// A ranked menu item from `get_top_items` (Phase 2.2).
///
/// This, not [DealSummary], is what the home screen ranks by default now.
/// A deal is something an item can carry ([deal]), shown as a badge — it is
/// no longer the unit the ranking is built around.
class ItemSummary {
  ItemSummary({
    required this.itemId,
    required this.canonicalKey,
    required this.title,
    required this.itemKind,
    required this.category,
    required this.brandSlug,
    required this.brandName,
    required this.price,
    required this.priceIsEstimated,
    required this.priceObservedAt,
    required this.calories,
    required this.proteinG,
    required this.carbsG,
    required this.fatG,
    required this.servingSizeG,
    required this.nutritionSourceName,
    required this.nutritionSourceUrl,
    required this.nutritionIsEstimated,
    required this.nutritionLastVerifiedAt,
    required this.proteinPerDollar,
    required this.proteinPerCalorie,
    required this.caloriesPerDollar,
    required this.overallRank,
    required this.brandRank,
    required this.deal,
    this.nearestLocation,
  });

  final String itemId;
  final String canonicalKey;
  final String title;
  final String? itemKind;
  final String? category;
  final String brandSlug;
  final String brandName;
  final double price;
  final bool priceIsEstimated;
  final DateTime? priceObservedAt;
  final double? calories;
  final double? proteinG;
  final double? carbsG;
  final double? fatG;
  final double? servingSizeG;
  final String? nutritionSourceName;
  final String? nutritionSourceUrl;
  final bool nutritionIsEstimated;
  final DateTime? nutritionLastVerifiedAt;
  final double? proteinPerDollar;
  final double? proteinPerCalorie;
  final double? caloriesPerDollar;
  final int overallRank;
  final int brandRank;
  final ItemDealBadge? deal;
  final ItemNearestLocation? nearestLocation;

  factory ItemSummary.fromJson(Map<String, dynamic> json) {
    final brand = (json['brand'] as Map<String, dynamic>? ?? const {});
    final metrics = (json['metrics'] as Map<String, dynamic>? ?? const {});
    final ranks = (json['ranks'] as Map<String, dynamic>? ?? const {});
    final nutrition =
        (json['nutrition'] as Map<String, dynamic>? ?? const {});
    final dealJson = json['deal'] as Map<String, dynamic>?;
    final nearestLocationJson =
        json['nearest_location'] as Map<String, dynamic>?;

    return ItemSummary(
      itemId: (json['item_id'] ?? '').toString(),
      canonicalKey: (json['canonical_key'] ?? '').toString(),
      title: (json['title'] ?? '').toString(),
      itemKind: (json['item_kind'] as String?)?.trim(),
      category: (json['category'] as String?)?.trim(),
      brandSlug: (brand['slug'] ?? json['brand_slug'] ?? '').toString(),
      brandName: (brand['name'] ?? json['brand_name'] ?? '').toString(),
      price: (json['price'] as num?)?.toDouble() ?? 0,
      priceIsEstimated: json['price_is_estimated'] == true,
      priceObservedAt: DateTime.tryParse(
        (json['price_observed_at'] ?? '').toString(),
      ),
      calories: (json['calories'] as num?)?.toDouble(),
      proteinG: (json['protein_g'] as num?)?.toDouble(),
      carbsG: (json['carbs_g'] as num?)?.toDouble(),
      fatG: (json['fat_g'] as num?)?.toDouble(),
      servingSizeG: (json['serving_size_g'] as num?)?.toDouble(),
      nutritionSourceName: (nutrition['source_name'] as String?)?.trim(),
      nutritionSourceUrl: (nutrition['source_url'] as String?)?.trim(),
      // Anything that isn't the chain's own disclosure — 'estimated' from
      // wendys.py today, and defensively true for any future non-'confirmed'
      // value too, so a labeling gap never reads as chain-published by
      // default.
      nutritionIsEstimated: nutrition['confidence'] != 'confirmed',
      nutritionLastVerifiedAt: DateTime.tryParse(
        (nutrition['last_verified_at'] ?? '').toString(),
      ),
      proteinPerDollar: (metrics['protein_per_dollar'] as num?)?.toDouble(),
      proteinPerCalorie: (metrics['protein_per_calorie'] as num?)?.toDouble(),
      caloriesPerDollar: (metrics['calories_per_dollar'] as num?)?.toDouble(),
      overallRank: (ranks['overall'] as num?)?.toInt() ?? 0,
      brandRank: (ranks['brand'] as num?)?.toInt() ?? 0,
      deal: dealJson != null ? ItemDealBadge.fromJson(dealJson) : null,
      nearestLocation: nearestLocationJson != null
          ? ItemNearestLocation.fromJson(nearestLocationJson)
          : null,
    );
  }

  /// Rebuilds a [DealSummary] from this item's attached [deal], so opening it
  /// can reuse [DealDetailScreen] rather than a second detail screen. Returns
  /// null when the item has no deal right now.
  DealSummary? toDealSummary() {
    final badge = deal;
    if (badge == null) {
      return null;
    }
    return DealSummary(
      dealId: badge.dealId,
      optionId: badge.dealId,
      title: badge.title.isNotEmpty ? badge.title : title,
      brandSlug: brandSlug,
      restaurant: brandName,
      dealType: badge.dealType,
      requiresApp: badge.requiresApp,
      requiresLoyalty: badge.requiresLoyalty,
      app: '',
      platformSlug: null,
      storeExternalId: null,
      listingUrl: null,
      price: price,
      regularPrice: null,
      savings: null,
      calories: calories,
      proteinG: proteinG,
      valueScore: null,
      proteinPerDollar: proteinPerDollar,
      proteinPerCalorie: proteinPerCalorie,
      caloriesPerDollar: caloriesPerDollar,
      overallRank: overallRank,
      brandRank: brandRank,
      optionLabel: null,
      couponLinks: null,
    );
  }
}

class DealOptionResult {
  DealOptionResult({
    required this.optionId,
    required this.optionLabel,
    required this.price,
    required this.regularPrice,
    required this.savings,
    required this.calories,
    required this.proteinG,
    required this.proteinPerDollar,
    required this.proteinPerCalorie,
    required this.caloriesPerDollar,
    required this.overallRank,
    required this.brandRank,
    required this.items,
    required this.discountedItem,
  });

  final String optionId;
  final String? optionLabel;
  final double? price;
  final double? regularPrice;
  final double? savings;
  final double? calories;
  final double? proteinG;
  final double? proteinPerDollar;
  final double? proteinPerCalorie;
  final double? caloriesPerDollar;
  final int overallRank;
  final int brandRank;
  final List<DealOptionItem> items;
  final DiscountedItemRef? discountedItem;

  factory DealOptionResult.fromJson(Map<String, dynamic> json) {
    final metrics = (json['metrics'] as Map<String, dynamic>? ?? const {});
    final ranks = (json['ranks'] as Map<String, dynamic>? ?? const {});
    return DealOptionResult(
      optionId: (json['option_id'] ?? '').toString(),
      optionLabel: (json['option_label'] as String?)?.trim(),
      price: (json['out_of_pocket'] as num?)?.toDouble(),
      regularPrice: (json['regular_price'] as num?)?.toDouble(),
      savings: (json['savings'] as num?)?.toDouble(),
      calories: (json['total_calories'] as num?)?.toDouble(),
      proteinG: (json['total_protein_g'] as num?)?.toDouble(),
      // Flat fallbacks for when metrics are not nested
      proteinPerDollar:
          (metrics['protein_per_dollar'] as num?)?.toDouble() ??
          (json['protein_per_dollar'] as num?)?.toDouble(),
      proteinPerCalorie:
          (metrics['protein_per_calorie'] as num?)?.toDouble() ??
          (json['protein_per_calorie'] as num?)?.toDouble(),
      caloriesPerDollar:
          (metrics['calories_per_dollar'] as num?)?.toDouble() ??
          (json['calories_per_dollar'] as num?)?.toDouble(),
      overallRank:
          (ranks['overall'] as num?)?.toInt() ??
          (json['overall_rank'] as num?)?.toInt() ??
          (json['rank_overall'] as num?)?.toInt() ??
          0,
      brandRank:
          (ranks['brand'] as num?)?.toInt() ??
          (json['brand_rank'] as num?)?.toInt() ??
          (json['rank_brand'] as num?)?.toInt() ??
          0,
      items: (json['items'] as List<dynamic>? ?? [])
          .whereType<Map<String, dynamic>>()
          .map(DealOptionItem.fromJson)
          .toList(),
      discountedItem: json['discounted_item'] is Map<String, dynamic>
          ? DiscountedItemRef.fromJson(
              json['discounted_item'] as Map<String, dynamic>,
            )
          : null,
    );
  }
}

/// The one menu item a deal option's discount actually targets (Phase 2.5),
/// when the evaluator resolved a single `discounted_item` row to a real
/// `menu_items` row. Bundle-shaped options — several `basket_item` rows, no
/// one thing being discounted — carry no [DiscountedItemRef] at all.
///
/// [proteinPerDollar]/[caloriesPerDollar]/[proteinPerCalorie] are this item's
/// own standalone numbers at its regular base-menu price, computed with the
/// same `confirmed`/`per_serving` gate `get_top_items` uses — not every
/// resolved item clears that gate yet, so all three are frequently null. The
/// name and [regularPrice] are independent of that gate and show whenever
/// the item resolved at all.
class DiscountedItemRef {
  DiscountedItemRef({
    required this.itemId,
    required this.canonicalKey,
    required this.title,
    required this.brandSlug,
    required this.brandName,
    required this.regularPrice,
    required this.regularPriceIsEstimated,
    required this.proteinPerDollar,
    required this.caloriesPerDollar,
    required this.proteinPerCalorie,
  });

  final String itemId;
  final String canonicalKey;
  final String title;
  final String brandSlug;
  final String brandName;
  final double? regularPrice;
  final bool regularPriceIsEstimated;
  final double? proteinPerDollar;
  final double? caloriesPerDollar;
  final double? proteinPerCalorie;

  factory DiscountedItemRef.fromJson(Map<String, dynamic> json) {
    final metrics = (json['metrics'] as Map<String, dynamic>? ?? const {});
    return DiscountedItemRef(
      itemId: (json['item_id'] ?? '').toString(),
      canonicalKey: (json['canonical_key'] ?? '').toString(),
      title: (json['title'] ?? '').toString(),
      brandSlug: (json['brand_slug'] ?? '').toString(),
      brandName: (json['brand_name'] ?? '').toString(),
      regularPrice: (json['regular_price'] as num?)?.toDouble(),
      regularPriceIsEstimated: json['regular_price_is_estimated'] == true,
      proteinPerDollar: (metrics['protein_per_dollar'] as num?)?.toDouble(),
      caloriesPerDollar: (metrics['calories_per_dollar'] as num?)?.toDouble(),
      proteinPerCalorie: (metrics['protein_per_calorie'] as num?)?.toDouble(),
    );
  }
}

class DealOptionItem {
  DealOptionItem({
    required this.name,
    required this.role,
    required this.quantity,
    required this.unitPrice,
    required this.calories,
    required this.proteinG,
  });

  final String name;
  final String role;
  final int quantity;
  final double? unitPrice;
  final double? calories;
  final double? proteinG;

  factory DealOptionItem.fromJson(Map<String, dynamic> json) {
    return DealOptionItem(
      name: (json['name'] ?? '').toString(),
      role: (json['role'] ?? '').toString(),
      quantity: (json['quantity'] as num?)?.toInt() ?? 1,
      unitPrice: (json['unit_price'] as num?)?.toDouble(),
      calories: (json['calories'] as num?)?.toDouble(),
      proteinG: (json['protein_g'] as num?)?.toDouble(),
    );
  }
}

class DealDetailResult {
  DealDetailResult({
    required this.dealId,
    required this.title,
    required this.rawTitle,
    required this.brandName,
    required this.brandSlug,
    required this.dealType,
    required this.requiresApp,
    required this.requiresLoyalty,
    required this.minPurchaseAmount,
    required this.summary,
    required this.couponLinks,
    required this.options,
  });

  final String dealId;
  final String title;
  final String rawTitle;
  final String brandName;
  final String brandSlug;
  final String dealType;
  final bool requiresApp;
  final bool requiresLoyalty;
  final double? minPurchaseAmount;
  final String? summary;
  final CouponLinks? couponLinks;
  final List<DealOptionResult> options;

  factory DealDetailResult.fromJson(Map<String, dynamic> json) {
    final brand = (json['brand'] as Map<String, dynamic>? ?? const {});
    return DealDetailResult(
      dealId: (json['deal_id'] ?? '').toString(),
      title: (json['title'] ?? json['raw_title'] ?? '').toString(),
      rawTitle: (json['raw_title'] ?? '').toString(),
      // Handles both nested brand.name and flat brand_name
      brandName: (brand['name'] ?? json['brand_name'] ?? '').toString(),
      brandSlug: (brand['slug'] ?? json['brand_slug'] ?? '').toString(),
      dealType: (json['deal_type'] ?? '').toString(),
      requiresApp: json['requires_app'] == true,
      requiresLoyalty: json['requires_loyalty'] == true,
      minPurchaseAmount: (json['min_purchase_amount'] as num?)?.toDouble(),
      summary: json['summary']?.toString(),
      couponLinks: json['coupon_links'] is Map<String, dynamic>
          ? CouponLinks.fromJson(json['coupon_links'] as Map<String, dynamic>)
          : null,
      options: (json['options'] as List<dynamic>? ?? [])
          .whereType<Map<String, dynamic>>()
          .map(DealOptionResult.fromJson)
          .toList(),
    );
  }
}

class BrandReference {
  BrandReference({required this.slug, required this.name});

  final String slug;
  final String name;

  factory BrandReference.fromJson(Map<String, dynamic> json) {
    return BrandReference(
      slug: (json['slug'] ?? '').toString().trim(),
      name: (json['name'] ?? '').toString().trim(),
    );
  }
}

class NearbyPlace {
  NearbyPlace({
    required this.name,
    required this.brand,
    required this.brandSlug,
    required this.hasDeals,
    required this.isPlaceholder,
    required this.latitude,
    required this.longitude,
    required this.address,
  });

  final String name;
  final String brand;
  final String? brandSlug;
  final bool hasDeals;
  final bool isPlaceholder;
  final String? address;
  final double latitude;
  final double longitude;
}

class UserProfile {
  UserProfile({
    required this.userId,
    required this.username,
    required this.displayName,
    this.avatarUrl,
    this.bio,
    this.foodPreferences = const [],
    this.goal,
    this.shareClaimedMeals = true,
  });

  final String userId;
  final String username;
  final String displayName;
  final String? avatarUrl;
  final String? bio;

  /// Food tag IDs selected during onboarding (e.g. ['burger', 'chicken']).
  final List<String> foodPreferences;

  /// Goal ID selected during onboarding (e.g. 'high_protein').
  final String? goal;
  final bool shareClaimedMeals;

  factory UserProfile.fromJson(Map<String, dynamic> json) {
    return UserProfile(
      userId: (json['user_id'] ?? '').toString(),
      username: (json['username'] ?? '').toString(),
      displayName: (json['display_name'] ?? '').toString(),
      avatarUrl: json['avatar_url'] as String?,
      bio: json['bio'] as String?,
      foodPreferences: (json['food_preferences'] as List<dynamic>? ?? [])
          .map((e) => e.toString())
          .toList(),
      goal: json['goal'] as String?,
      shareClaimedMeals: json['share_claimed_meals'] != false,
    );
  }
}

class ClaimedDeal {
  ClaimedDeal({
    required this.id,
    required this.dealId,
    required this.dealTitle,
    required this.brandName,
    required this.brandSlug,
    required this.rating,
    required this.sharedWithFriends,
    required this.claimedAt,
    required this.archivedAt,
  });

  final String id;
  final int dealId;
  final String dealTitle;
  final String brandName;
  final String brandSlug;
  final int? rating;
  final bool sharedWithFriends;
  final DateTime? claimedAt;
  final DateTime? archivedAt;

  factory ClaimedDeal.fromJson(Map<String, dynamic> json) {
    return ClaimedDeal(
      id: (json['id'] ?? '').toString(),
      dealId: (json['deal_id'] as num?)?.toInt() ?? 0,
      dealTitle: (json['deal_title'] ?? '').toString(),
      brandName: (json['brand_name'] ?? '').toString(),
      brandSlug: (json['brand_slug'] ?? '').toString(),
      rating: (json['rating'] as num?)?.toInt(),
      sharedWithFriends: json['shared_with_friends'] != false,
      claimedAt: DateTime.tryParse((json['claimed_at'] ?? '').toString()),
      archivedAt: DateTime.tryParse((json['archived_at'] ?? '').toString()),
    );
  }
}

class ArchivedDeal {
  ArchivedDeal({
    required this.id,
    required this.dealId,
    required this.dealTitle,
    required this.brandName,
    required this.brandSlug,
    required this.reason,
    required this.archivedAt,
  });

  final String id;
  final int dealId;
  final String dealTitle;
  final String brandName;
  final String brandSlug;
  final String reason;
  final DateTime? archivedAt;

  factory ArchivedDeal.fromJson(Map<String, dynamic> json) {
    return ArchivedDeal(
      id: (json['id'] ?? '').toString(),
      dealId: (json['deal_id'] as num?)?.toInt() ?? 0,
      dealTitle: (json['deal_title'] ?? '').toString(),
      brandName: (json['brand_name'] ?? '').toString(),
      brandSlug: (json['brand_slug'] ?? '').toString(),
      reason: (json['reason'] ?? '').toString(),
      // DB column is created_at; archived_at used for display compat
      archivedAt: DateTime.tryParse(
        (json['archived_at'] ?? json['created_at'] ?? '').toString(),
      ),
    );
  }
}

class Friendship {
  Friendship({
    required this.id,
    required this.otherUserId,
    required this.otherUsername,
    required this.otherDisplayName,
    required this.otherAvatarUrl,
    required this.status,
    required this.createdAt,
  });

  final String id;
  final String otherUserId;
  final String otherUsername;
  final String otherDisplayName;
  final String? otherAvatarUrl;
  final String status;
  final DateTime? createdAt;

  factory Friendship.fromJson(Map<String, dynamic> json) {
    return Friendship(
      id: (json['id'] ?? '').toString(),
      otherUserId: (json['other_user_id'] ?? '').toString(),
      otherUsername: (json['other_username'] ?? '').toString(),
      otherDisplayName: (json['other_display_name'] ?? '').toString(),
      otherAvatarUrl: json['other_avatar_url'] as String?,
      status: (json['status'] ?? '').toString(),
      createdAt: DateTime.tryParse((json['created_at'] ?? '').toString()),
    );
  }
}

class SavedDeal {
  SavedDeal({
    required this.id,
    required this.dealId,
    required this.dealTitle,
    required this.brandName,
    required this.brandSlug,
    required this.savedAt,
  });

  final String id;
  final int dealId;
  final String dealTitle;
  final String brandName;
  final String brandSlug;
  final DateTime? savedAt;

  factory SavedDeal.fromJson(Map<String, dynamic> json) {
    return SavedDeal(
      id: (json['id'] ?? '').toString(),
      dealId: (json['deal_id'] as num?)?.toInt() ?? 0,
      dealTitle: (json['deal_title'] ?? '').toString(),
      brandName: (json['brand_name'] ?? '').toString(),
      brandSlug: (json['brand_slug'] ?? '').toString(),
      savedAt: DateTime.tryParse((json['saved_at'] ?? '').toString()),
    );
  }
}

class FeedEvent {
  FeedEvent({
    required this.eventId,
    required this.actorId,
    required this.actorUsername,
    required this.actorDisplayName,
    required this.actorAvatarUrl,
    required this.eventType,
    required this.dealId,
    required this.dealTitle,
    required this.brandName,
    required this.brandSlug,
    required this.dealPrice,
    required this.proteinPerDollar,
    required this.dealRating,
    required this.targetUsername,
    required this.targetDisplayName,
    required this.createdAt,
  });

  final String eventId;
  final String actorId;
  final String actorUsername;
  final String actorDisplayName;
  final String? actorAvatarUrl;
  final String eventType;
  final int? dealId;
  final String? dealTitle;
  final String? brandName;
  final String? brandSlug;
  final double? dealPrice;
  final double? proteinPerDollar;
  final int? dealRating;
  final String? targetUsername;
  final String? targetDisplayName;
  final DateTime? createdAt;

  factory FeedEvent.fromJson(Map<String, dynamic> json) {
    return FeedEvent(
      eventId: (json['event_id'] ?? '').toString(),
      actorId: (json['actor_id'] ?? '').toString(),
      actorUsername: (json['actor_username'] ?? '').toString(),
      actorDisplayName: (json['actor_display_name'] ?? '').toString(),
      actorAvatarUrl: json['actor_avatar_url'] as String?,
      eventType: (json['event_type'] ?? '').toString(),
      dealId: (json['deal_id'] as num?)?.toInt(),
      dealTitle: json['deal_title']?.toString(),
      brandName: json['brand_name']?.toString(),
      brandSlug: json['brand_slug']?.toString(),
      dealPrice: (json['deal_price'] as num?)?.toDouble(),
      proteinPerDollar: (json['protein_per_dollar'] as num?)?.toDouble(),
      dealRating: (json['deal_rating'] as num?)?.toInt(),
      targetUsername: json['target_username']?.toString(),
      targetDisplayName: json['target_display_name']?.toString(),
      createdAt: DateTime.tryParse((json['created_at'] ?? '').toString()),
    );
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// ApiService uses Supabase for auth/profile data plus RPC-backed deal and
// nearby lookup surfaces. The app should not call Overpass/Postpass directly.
// ─────────────────────────────────────────────────────────────────────────────

class ApiService {
  // [baseUrl] is kept for test/fake service compatibility.
  ApiService({String? baseUrl});

  /// Where Google returns the user after consent.
  ///
  /// Mobile bounces through the app's custom URL scheme. A browser has no such
  /// scheme, so web returns to the bare origin -- deliberately NOT `/app/`,
  /// even though that's the app's own mount point now that `/` is the
  /// marketing site (see `routing.dart`). Supabase only redirects to URLs on
  /// its allowlist, and the bare origin is the one already there from before
  /// that split (adding `/app/` requires a Supabase dashboard change this
  /// project can't always make on demand). The marketing homepage forwards
  /// the OAuth callback on to `/app/` itself -- see the inline script in
  /// `website/generate.py`'s `render_homepage()` -- so no allowlist change is
  /// needed at all.
  static String get _googleCallbackUrl =>
      kIsWeb ? '${Uri.base.origin}/' : 'com.foodeals.app://login-callback/';

  static String _ts() => DateTime.now().toIso8601String();

  SupabaseClient get _sb {
    try {
      return Supabase.instance.client;
    } catch (_) {
      throw Exception(
        'Supabase is not initialized.\n'
        'Run with: flutter run --dart-define-from-file=dart-defines.local.json',
      );
    }
  }

  // ── Auth ──────────────────────────────────────────────────────────────────

  Future<String> login({
    required String email,
    required String password,
  }) async {
    try {
      final res = await _sb.auth.signInWithPassword(
        email: email,
        password: password,
      );
      final token = res.session?.accessToken;
      if (token == null || token.isEmpty) {
        throw Exception('Login succeeded but no access token was returned.');
      }
      return token;
    } on AuthException catch (e) {
      throw Exception(e.message);
    }
  }

  Future<String?> signup({
    required String email,
    required String password,
  }) async {
    try {
      final res = await _sb.auth.signUp(email: email, password: password);
      return res.session?.accessToken;
    } on AuthException catch (e) {
      throw Exception(e.message);
    }
  }

  Future<String> signInWithGoogle() async {
    debugPrint('[${_ts()}] [GoogleOAuth] signInWithGoogle() invoked');

    final GoTrueClient auth;
    try {
      auth = _sb.auth;
    } catch (_) {
      debugPrint('[${_ts()}] [GoogleOAuth] Supabase auth client not available');
      throw Exception(
        'Google OAuth is not configured because Supabase is not initialized.',
      );
    }

    final existingSession = auth.currentSession;
    if (existingSession != null) {
      debugPrint(
        '[${_ts()}] [GoogleOAuth] existing session found user=${existingSession.user.id}',
      );
      return existingSession.accessToken;
    }

    debugPrint(
      '[${_ts()}] [GoogleOAuth] launching provider=google redirectTo=$_googleCallbackUrl',
    );
    final launched = await auth.signInWithOAuth(
      OAuthProvider.google,
      redirectTo: _googleCallbackUrl,
      // Web signs in via a full-page redirect, so an in-app webview is both
      // meaningless and unsupported by url_launcher_web.
      authScreenLaunchMode: kIsWeb
          ? LaunchMode.platformDefault
          : LaunchMode.inAppWebView,
    );

    debugPrint('[${_ts()}] [GoogleOAuth] launch result=$launched');

    if (!launched) {
      throw Exception('Could not launch Google sign-in flow.');
    }

    if (kIsWeb) {
      // The browser is already navigating to Google's consent screen and this
      // page is being torn down, so there is no in-page auth event to wait for.
      // Sign-in finishes on the *next* page load, where Supabase restores the
      // session from the callback URL and main() routes on it. Never completing
      // simply leaves the caller's spinner up until navigation happens.
      return Completer<String>().future;
    }

    final completer = Completer<String>();
    late final StreamSubscription<AuthState> sub;

    sub = auth.onAuthStateChange.listen((authState) {
      final event = authState.event;
      final session = authState.session;
      debugPrint(
        '[${_ts()}] [GoogleOAuth] auth event=${event.name} session=${session != null} user=${session?.user.id}',
      );

      if (event == AuthChangeEvent.signedIn && session != null) {
        debugPrint(
          '[${_ts()}] [GoogleOAuth] signedIn received, completing flow',
        );
        if (!completer.isCompleted) {
          completer.complete(session.accessToken);
        }
      }
    });

    try {
      final token = await completer.future.timeout(
        const Duration(minutes: 2),
        onTimeout: () {
          debugPrint('[${_ts()}] [GoogleOAuth] timeout waiting for signedIn');
          throw Exception('Google sign-in timed out.');
        },
      );
      debugPrint(
        '[${_ts()}] [GoogleOAuth] completed successfully tokenLength=${token.length}',
      );
      if (token.length > 20) {
        try {
          await closeInAppWebView();
          debugPrint('[${_ts()}] [GoogleOAuth] requested in-app webview close');
        } catch (e) {
          debugPrint('[${_ts()}] [GoogleOAuth] webview close call failed: $e');
        }
      }
      return token;
    } finally {
      await sub.cancel();
      debugPrint('[${_ts()}] [GoogleOAuth] auth listener canceled');
    }
  }

  // ── Brands ────────────────────────────────────────────────────────────────

  Future<List<BrandReference>> getBrands({required String accessToken}) async {
    try {
      final data = await _sb.from('brands').select('slug, name').order('name');
      final brands = (data as List<dynamic>)
          .whereType<Map<String, dynamic>>()
          .map(BrandReference.fromJson)
          .where((b) => b.name.isNotEmpty && b.slug.isNotEmpty)
          .toList();
      return brands.isNotEmpty ? brands : _fallbackBrands();
    } on PostgrestException catch (e) {
      debugPrint('[${_ts()}] [Brands] Supabase fetch failed: ${e.message}');
      return _fallbackBrands();
    }
  }

  // ── Search aliases (Phase 2.3) ───────────────────────────────────────────

  /// `search_aliases`, cached for the life of this `ApiService`.
  ///
  /// Fetched via `get_search_aliases` rather than
  /// `_sb.from('search_aliases').select(...)`: every public-data table in
  /// this database has row-level security on with zero policies, so a direct
  /// table read returns an empty list, not an error, on every one of them —
  /// `getBrands` above already falls back to `_fallbackBrands()` for exactly
  /// this reason. RPCs (`SECURITY DEFINER`) are the only path to public data
  /// that actually works.
  Map<String, String>? _searchAliasCache;

  Future<Map<String, String>> _getSearchAliasMap() async {
    final cached = _searchAliasCache;
    if (cached != null) {
      return cached;
    }
    try {
      final data = await _sb.rpc('get_search_aliases');
      final map = <String, String>{
        for (final row in (data as List<dynamic>).whereType<Map<String, dynamic>>())
          if ((row['phrase'] as String?)?.isNotEmpty == true &&
              (row['canonical_phrase'] as String?)?.isNotEmpty == true)
            row['phrase'] as String: row['canonical_phrase'] as String,
      };
      _searchAliasCache = map;
      return map;
    } catch (e) {
      debugPrint('[${_ts()}] [SearchAliases] fetch failed: $e');
      // Empty, not cached: a transient failure gets to try again on the next
      // search rather than going quiet for the rest of the session.
      return const {};
    }
  }

  /// [food], expanded through `search_aliases` when it isn't empty. Skipped
  /// for an empty query — that means "rank everything," nothing to expand.
  Future<String> _expandFoodQuery(String food) async {
    if (food.trim().isEmpty) {
      return food;
    }
    final aliases = await _getSearchAliasMap();
    return expandQueryWithAliases(food, aliases);
  }

  // ── Deals ─────────────────────────────────────────────────────────────────

  Future<List<DealSummary>> getTopDeals({
    required String accessToken,
    required String food,
    required String metric,
    required int topN,
    required int offset,
    String? brandSlug,
  }) async {
    final expandedFood = await _expandFoodQuery(food);
    final normalizedFood = normalizeSearchText(expandedFood);
    final inferredBrandSlugs = brandSlug == null
        ? (() {
            final slugs = inferBrandSlugsFromQuery(normalizedFood).toList();
            slugs.sort();
            return slugs;
          })()
        : const <String>[];
    final fetchTopN = normalizedFood.isEmpty
        ? topN
        : math.min(math.max(topN * 3, 40), 50);
    final fetchOffset = normalizedFood.isEmpty ? offset : 0;
    final params = <String, dynamic>{
      'p_metric': _mapMetric(metric),
      'p_top_n': fetchTopN,
      'p_offset': fetchOffset,
    };
    if (brandSlug != null && brandSlug.trim().isNotEmpty) {
      params['p_brand_slugs'] = [brandSlug.trim()];
    } else if (inferredBrandSlugs.isNotEmpty) {
      params['p_brand_slugs'] = inferredBrandSlugs;
    }

    try {
      final data = await _sb.rpc('get_top_deals', params: params);
      final results = (data as List<dynamic>)
          .whereType<Map<String, dynamic>>()
          .map(
            (row) => DealSummary.fromJson(
              normalizeRpcJsonRow(row, expectedKey: 'get_top_deals'),
            ),
          )
          .toList();

      if (normalizedFood.isEmpty) {
        return results.take(topN).toList();
      }

      return rerankDealsForSearch(
        results,
        normalizedFood,
        metric: metric,
      ).skip(offset).take(topN).toList();
    } on PostgrestException catch (e) {
      throw Exception(e.message);
    }
  }

  // ── Items (Phase 2.2) ────────────────────────────────────────────────────

  /// get_top_items' own cap on p_top_n.
  static const _rpcPageSize = 50;

  /// Safety stop for the Lean/\$ read-everything loop: 600 items, well
  /// above today's ~450.
  static const _leanValueMaxPages = 12;

  /// Ranks menu items directly, via `get_top_items` — the home screen's
  /// default view. A deal is attached to a result when the item currently has
  /// one ([ItemSummary.deal]); it is no longer what gets ranked.
  Future<List<ItemSummary>> getTopItems({
    required String accessToken,
    required String food,
    required String metric,
    required int topN,
    required int offset,
    String? brandSlug,
    double? maxPrice,
    double? latitude,
    double? longitude,
    int? radiusMeters,
  }) async {
    final expandedFood = await _expandFoodQuery(food);
    final normalizedFood = normalizeSearchText(expandedFood);
    final inferredBrandSlugs = brandSlug == null
        ? (() {
            final slugs = inferBrandSlugsFromQuery(normalizedFood).toList();
            slugs.sort();
            return slugs;
          })()
        : const <String>[];
    final fetchTopN = normalizedFood.isEmpty
        ? topN
        : math.min(math.max(topN * 3, 40), 50);
    final fetchOffset = normalizedFood.isEmpty ? offset : 0;
    final params = <String, dynamic>{
      'p_metric': _mapMetric(metric),
      'p_top_n': fetchTopN,
      'p_offset': fetchOffset,
    };
    if (brandSlug != null && brandSlug.trim().isNotEmpty) {
      params['p_brand_slugs'] = [brandSlug.trim()];
    } else if (inferredBrandSlugs.isNotEmpty) {
      params['p_brand_slugs'] = inferredBrandSlugs;
    }
    if (maxPrice != null) {
      params['p_max_price'] = maxPrice;
    }
    // Availability filter, not a location-specific price — see the
    // `get_top_items_location` migration. Only sent when both coordinates
    // are known; the RPC treats a missing pair as "no location requested".
    if (latitude != null && longitude != null) {
      params['p_latitude'] = latitude;
      params['p_longitude'] = longitude;
      if (radiusMeters != null) {
        params['p_radius_m'] = radiusMeters;
      }
    }

    Future<List<ItemSummary>> fetchPage(Map<String, dynamic> pageParams) async {
      final data = await _sb.rpc('get_top_items', params: pageParams);
      return (data as List<dynamic>)
          .whereType<Map<String, dynamic>>()
          .map(
            (row) => ItemSummary.fromJson(
              normalizeRpcJsonRow(row, expectedKey: 'get_top_items'),
            ),
          )
          .toList();
    }

    try {
      if (metric == 'lean_value') {
        // The server can't sort by Lean/\$ and returns at most 50 rows a
        // call, so read every matching item and sort here, as the site
        // does. About ten calls for the whole menu; fewer with a brand or
        // location filter.
        final all = <ItemSummary>[];
        for (var page = 0; page < _leanValueMaxPages; page++) {
          final rows = await fetchPage({
            ...params,
            'p_top_n': _rpcPageSize,
            'p_offset': page * _rpcPageSize,
          });
          all.addAll(rows);
          if (rows.length < _rpcPageSize) break;
        }
        final sorted = sortItemsByLeanValue(all);
        if (normalizedFood.isEmpty) {
          return sorted.skip(offset).take(topN).toList();
        }
        return rerankItemsForSearch(
          sorted,
          normalizedFood,
          metric: metric,
        ).skip(offset).take(topN).toList();
      }

      final results = await fetchPage(params);

      if (normalizedFood.isEmpty) {
        return results.take(topN).toList();
      }

      return rerankItemsForSearch(
        results,
        normalizedFood,
        metric: metric,
      ).skip(offset).take(topN).toList();
    } on PostgrestException catch (e) {
      throw Exception(e.message);
    }
  }

  Future<DealDetailResult> getDealDetail({
    required String accessToken,
    required String dealId,
    required String metric,
  }) async {
    try {
      final rawData = await _sb.rpc(
        'get_deal_detail',
        params: {
          'p_deal_id': int.tryParse(dealId) ?? 0,
          'p_metric': _mapMetric(metric),
        },
      );

      if (rawData is List) {
        for (final row in rawData.whereType<Map<String, dynamic>>()) {
          return DealDetailResult.fromJson(
            normalizeRpcJsonRow(row, expectedKey: 'get_deal_detail'),
          );
        }
      }
      if (rawData is Map<String, dynamic>) {
        return DealDetailResult.fromJson(
          normalizeRpcJsonRow(rawData, expectedKey: 'get_deal_detail'),
        );
      }
      if (rawData is String) {
        return DealDetailResult.fromJson(
          jsonDecode(rawData) as Map<String, dynamic>,
        );
      }
      throw Exception(
        'Unexpected deal detail response: ${rawData.runtimeType}',
      );
    } on PostgrestException catch (e) {
      throw Exception(e.message);
    }
  }

  // ── Nearby Restaurants ────────────────────────────────────────────────────

  Future<List<NearbyPlace>> getNearbyRestaurants({
    required double latitude,
    required double longitude,
    required String accessToken,
    int radiusMeters = 4000,
    int limit = 25,
    String? keyword,
    List<String> brands = const [],
  }) async {
    final params = <String, dynamic>{
      'p_latitude': latitude,
      'p_longitude': longitude,
      'p_radius_m': radiusMeters,
      'p_limit': limit,
    };

    final searchKeyword = keyword?.trim();
    if (searchKeyword != null && searchKeyword.isNotEmpty) {
      params['p_keyword'] = searchKeyword;
    }

    final compactBrands = brands
        .map((brand) => brand.trim())
        .where((brand) => brand.isNotEmpty)
        .toList();
    if (compactBrands.isNotEmpty) {
      params['p_brand_slugs'] = compactBrands;
    }

    try {
      final data = await _sb.rpc('get_nearby_restaurants', params: params);
      final elements = (data as List<dynamic>)
          .whereType<Map<String, dynamic>>()
          .toList();

      final dbPlaces = _nearbyPlacesFromJson(
        elements,
        fallbackLatitude: latitude,
        fallbackLongitude: longitude,
      );
      if (dbPlaces.isNotEmpty) {
        return dbPlaces;
      }

      final seededPlaces = await _seedNearbyRestaurantsViaFunction(
        latitude: latitude,
        longitude: longitude,
        radiusMeters: radiusMeters,
        limit: limit,
        keyword: searchKeyword,
        brands: compactBrands,
      );
      if (seededPlaces.isNotEmpty) {
        return seededPlaces;
      }

      return _fallbackNearbyPlaces(
        latitude: latitude,
        longitude: longitude,
        brands: compactBrands,
      );
    } on PostgrestException catch (e) {
      throw Exception(e.message);
    }
  }

  Future<List<NearbyPlace>> _seedNearbyRestaurantsViaFunction({
    required double latitude,
    required double longitude,
    required int radiusMeters,
    required int limit,
    String? keyword,
    required List<String> brands,
  }) async {
    try {
      final response = await _sb.functions.invoke(
        'nearby-restaurants',
        body: {
          'latitude': latitude,
          'longitude': longitude,
          'radius_m': radiusMeters,
          'limit': limit,
          if (keyword != null && keyword.isNotEmpty) 'keyword': keyword,
          if (brands.isNotEmpty) 'brand_slugs': brands,
        },
      );

      final data = response.data;
      Map<String, dynamic>? payload;
      if (data is Map<String, dynamic>) {
        payload = data;
      } else if (data is String && data.trim().isNotEmpty) {
        final decoded = jsonDecode(data);
        if (decoded is Map<String, dynamic>) {
          payload = decoded;
        }
      }

      if (payload == null) {
        return const [];
      }

      final restaurants = (payload['restaurants'] as List<dynamic>? ?? const [])
          .whereType<Map<String, dynamic>>()
          .toList();
      return _nearbyPlacesFromJson(
        restaurants,
        fallbackLatitude: latitude,
        fallbackLongitude: longitude,
      );
    } catch (e) {
      debugPrint('[${_ts()}] [NearbySeed] edge function failed: $e');
      return const [];
    }
  }

  // ── Profile ───────────────────────────────────────────────────────────────

  /// Create (or upsert) a profile for a newly signed-up user.
  Future<UserProfile> createProfile({
    required String accessToken,
    required String username,
    required String displayName,
    List<String> foodPreferences = const [],
    String? goal,
    bool shareClaimedMeals = true,
  }) async {
    final uid = _sb.auth.currentUser?.id;
    if (uid == null) throw Exception('Not authenticated');

    try {
      final data = await _sb
          .from('profiles')
          .upsert({
            'user_id': uid,
            'username': username.trim().toLowerCase(),
            'display_name': displayName.trim(),
            'food_preferences': foodPreferences,
            if (goal != null) 'goal': goal,
            'share_claimed_meals': shareClaimedMeals,
          }, onConflict: 'user_id')
          .select()
          .single();
      return UserProfile.fromJson(data);
    } on PostgrestException catch (e) {
      throw Exception(e.message);
    }
  }

  /// Fetch the current user's profile. Returns null if not yet created.
  Future<UserProfile?> getMyProfile({required String accessToken}) async {
    final uid = _sb.auth.currentUser?.id;
    if (uid == null) return null;

    try {
      final data = await _sb
          .from('profiles')
          .select()
          .eq('user_id', uid)
          .single();
      return UserProfile.fromJson(data);
    } on PostgrestException catch (e) {
      if (e.code == 'PGRST116') return null; // No rows found
      throw Exception(e.message);
    }
  }

  /// Update one or more profile fields.
  Future<UserProfile> updateProfile({
    required String accessToken,
    String? username,
    String? displayName,
    String? bio,
    List<String>? foodPreferences,
    String? goal,
    bool? shareClaimedMeals,
  }) async {
    final uid = _sb.auth.currentUser?.id;
    if (uid == null) throw Exception('Not authenticated');

    final body = <String, dynamic>{};
    if (username != null) body['username'] = username.trim().toLowerCase();
    if (displayName != null) body['display_name'] = displayName.trim();
    if (bio != null) body['bio'] = bio.trim();
    if (foodPreferences != null) body['food_preferences'] = foodPreferences;
    if (goal != null) body['goal'] = goal;
    if (shareClaimedMeals != null) {
      body['share_claimed_meals'] = shareClaimedMeals;
    }

    try {
      final data = await _sb
          .from('profiles')
          .update(body)
          .eq('user_id', uid)
          .select()
          .single();
      return UserProfile.fromJson(data);
    } on PostgrestException catch (e) {
      throw Exception(e.message);
    }
  }

  // ── Friends ───────────────────────────────────────────────────────────────

  Future<List<Friendship>> getFriends({required String accessToken}) async {
    final uid = _sb.auth.currentUser?.id;
    if (uid == null) return [];

    try {
      final rows = await _sb
          .from('friendships')
          .select('id, requester_id, addressee_id, status, created_at')
          .or('requester_id.eq.$uid,addressee_id.eq.$uid')
          .eq('status', 'accepted');
      return _enrichFriendships(uid, rows as List<dynamic>);
    } on PostgrestException catch (e) {
      throw Exception(e.message);
    }
  }

  Future<List<Friendship>> getFriendRequests({
    required String accessToken,
  }) async {
    final uid = _sb.auth.currentUser?.id;
    if (uid == null) return [];

    try {
      final rows = await _sb
          .from('friendships')
          .select('id, requester_id, addressee_id, status, created_at')
          .eq('addressee_id', uid)
          .eq('status', 'pending');
      return _enrichFriendships(uid, rows as List<dynamic>);
    } on PostgrestException catch (e) {
      throw Exception(e.message);
    }
  }

  /// Joins friendship rows with profile data to produce [Friendship] objects.
  Future<List<Friendship>> _enrichFriendships(
    String uid,
    List<dynamic> rows,
  ) async {
    if (rows.isEmpty) return [];

    final cast = rows.cast<Map<String, dynamic>>();
    final otherIds = cast
        .map((r) {
          return (r['requester_id'] as String) == uid
              ? r['addressee_id'] as String
              : r['requester_id'] as String;
        })
        .toSet()
        .toList();

    final profileRows = await _sb
        .from('profiles')
        .select('user_id, username, display_name, avatar_url')
        .inFilter('user_id', otherIds);

    final profileMap = <String, Map<String, dynamic>>{
      for (final p
          in (profileRows as List<dynamic>).cast<Map<String, dynamic>>())
        p['user_id'] as String: p,
    };

    return cast.map((row) {
      final otherId = (row['requester_id'] as String) == uid
          ? row['addressee_id'] as String
          : row['requester_id'] as String;
      final profile = profileMap[otherId] ?? {};
      return Friendship.fromJson({
        'id': row['id'],
        'other_user_id': otherId,
        'other_username': profile['username'] ?? '',
        'other_display_name': profile['display_name'] ?? '',
        'other_avatar_url': profile['avatar_url'],
        'status': row['status'],
        'created_at': row['created_at'],
      });
    }).toList();
  }

  Future<void> sendFriendRequest({
    required String accessToken,
    required String username,
  }) async {
    final uid = _sb.auth.currentUser?.id;
    if (uid == null) throw Exception('Not authenticated');

    final target = await _sb
        .from('profiles')
        .select('user_id')
        .eq('username', username.trim().toLowerCase())
        .limit(1);
    if ((target as List).isEmpty) throw Exception('User not found: $username');
    final targetId = target.first['user_id'] as String;

    try {
      await _sb.from('friendships').insert({
        'requester_id': uid,
        'addressee_id': targetId,
        'status': 'pending',
      });
    } on PostgrestException catch (e) {
      throw Exception(e.message);
    }
  }

  Future<void> acceptFriendRequest({
    required String accessToken,
    required String username,
  }) async {
    final uid = _sb.auth.currentUser?.id;
    if (uid == null) throw Exception('Not authenticated');

    final target = await _sb
        .from('profiles')
        .select('user_id')
        .eq('username', username.trim().toLowerCase())
        .limit(1);
    if ((target as List).isEmpty) throw Exception('User not found: $username');
    final requesterId = target.first['user_id'] as String;

    try {
      await _sb
          .from('friendships')
          .update({'status': 'accepted'})
          .eq('requester_id', requesterId)
          .eq('addressee_id', uid)
          .eq('status', 'pending');
    } on PostgrestException catch (e) {
      throw Exception(e.message);
    }
  }

  Future<void> declineFriendRequest({
    required String accessToken,
    required String username,
  }) async {
    final uid = _sb.auth.currentUser?.id;
    if (uid == null) throw Exception('Not authenticated');

    final target = await _sb
        .from('profiles')
        .select('user_id')
        .eq('username', username.trim().toLowerCase())
        .limit(1);
    if ((target as List).isEmpty) return;
    final requesterId = target.first['user_id'] as String;

    try {
      await _sb
          .from('friendships')
          .delete()
          .eq('requester_id', requesterId)
          .eq('addressee_id', uid)
          .eq('status', 'pending');
    } on PostgrestException catch (e) {
      throw Exception(e.message);
    }
  }

  Future<void> removeFriend({
    required String accessToken,
    required String username,
  }) async {
    final uid = _sb.auth.currentUser?.id;
    if (uid == null) throw Exception('Not authenticated');

    final target = await _sb
        .from('profiles')
        .select('user_id')
        .eq('username', username.trim().toLowerCase())
        .limit(1);
    if ((target as List).isEmpty) return;
    final otherId = target.first['user_id'] as String;

    try {
      await _sb
          .from('friendships')
          .delete()
          .or(
            'and(requester_id.eq.$uid,addressee_id.eq.$otherId),'
            'and(requester_id.eq.$otherId,addressee_id.eq.$uid)',
          );
    } on PostgrestException catch (e) {
      throw Exception(e.message);
    }
  }

  // ── Saved Deals ───────────────────────────────────────────────────────────

  Future<List<SavedDeal>> getSavedDeals({
    required String accessToken,
    int limit = 50,
  }) async {
    final uid = _sb.auth.currentUser?.id;
    if (uid == null) return [];

    try {
      final data = await _sb
          .from('saved_deals')
          .select(
            'id, deal_id, saved_at, '
            'deal:deals!deal_id(title, brand:brands!brand_id(slug, name))',
          )
          .eq('user_id', uid)
          .order('saved_at', ascending: false)
          .limit(limit);
      return (data as List<dynamic>)
          .whereType<Map<String, dynamic>>()
          .map(_savedDealFromRow)
          .toList();
    } on PostgrestException catch (e) {
      throw Exception(e.message);
    }
  }

  static SavedDeal _savedDealFromRow(Map<String, dynamic> row) {
    final deal = row['deal'] as Map<String, dynamic>? ?? {};
    final brand = deal['brand'] as Map<String, dynamic>? ?? {};
    final dealId = (row['deal_id'] as num?)?.toInt() ?? 0;
    final brandSlug = _rowString(
      {'brand_slug': brand['slug'], ...row},
      const ['brand_slug'],
    );
    final brandName = _rowString(
      {'brand_name': brand['name'], ...row},
      const ['brand_name'],
    );
    final resolvedBrandName = brandName.isNotEmpty
        ? brandName
        : _fallbackBrandName(brandSlug);
    final dealTitle = _rowString(
      {'deal_title': deal['title'], ...row},
      const ['deal_title', 'title'],
    );
    return SavedDeal.fromJson({
      'id': row['id'],
      'deal_id': dealId,
      'deal_title': dealTitle.isNotEmpty
          ? dealTitle
          : (resolvedBrandName.isNotEmpty
                ? '$resolvedBrandName deal'
                : 'Saved deal #$dealId'),
      'brand_name': resolvedBrandName,
      'brand_slug': brandSlug,
      'saved_at': row['saved_at'],
    });
  }

  Future<void> saveDeal({
    required String accessToken,
    required int dealId,
  }) async {
    final uid = _sb.auth.currentUser?.id;
    if (uid == null) throw Exception('Not authenticated');

    try {
      await _sb.from('saved_deals').upsert({
        'user_id': uid,
        'deal_id': dealId,
      }, onConflict: 'user_id,deal_id');
    } on PostgrestException catch (e) {
      throw Exception(e.message);
    }
  }

  Future<void> unsaveDeal({
    required String accessToken,
    required int dealId,
  }) async {
    final uid = _sb.auth.currentUser?.id;
    if (uid == null) throw Exception('Not authenticated');

    try {
      await _sb
          .from('saved_deals')
          .delete()
          .eq('user_id', uid)
          .eq('deal_id', dealId);
    } on PostgrestException catch (e) {
      throw Exception(e.message);
    }
  }

  // ── Social Feed ───────────────────────────────────────────────────────────

  Future<List<FeedEvent>> getSocialFeed({
    required String accessToken,
    int limit = 50,
  }) async {
    try {
      final data = await _sb.from('v_friends_feed').select().limit(limit);
      return (data as List<dynamic>)
          .whereType<Map<String, dynamic>>()
          .map(FeedEvent.fromJson)
          .toList();
    } on PostgrestException catch (e) {
      throw Exception(e.message);
    }
  }

  // ── Claimed Deals ─────────────────────────────────────────────────────────

  Future<List<ClaimedDeal>> getClaimedDeals({
    required String accessToken,
    int limit = 50,
  }) async {
    final uid = _sb.auth.currentUser?.id;
    if (uid == null) return [];

    try {
      final data = await _sb
          .from('claimed_deals')
          .select(
            'id, deal_id, rating, shared_with_friends, claimed_at, archived_at, '
            'deal:deals!deal_id(title, brand:brands!brand_id(slug, name))',
          )
          .eq('user_id', uid)
          .order('claimed_at', ascending: false)
          .limit(limit);
      return (data as List<dynamic>)
          .whereType<Map<String, dynamic>>()
          .map(_claimedDealFromRow)
          .toList();
    } on PostgrestException catch (e) {
      throw Exception(e.message);
    }
  }

  static ClaimedDeal _claimedDealFromRow(Map<String, dynamic> row) {
    final deal = row['deal'] as Map<String, dynamic>? ?? {};
    final brand = deal['brand'] as Map<String, dynamic>? ?? {};
    final dealId = (row['deal_id'] as num?)?.toInt() ?? 0;
    final brandSlug = _rowString(
      {'brand_slug': brand['slug'], ...row},
      const ['brand_slug'],
    );
    final brandName = _rowString(
      {'brand_name': brand['name'], ...row},
      const ['brand_name'],
    );
    final resolvedBrandName = brandName.isNotEmpty
        ? brandName
        : _fallbackBrandName(brandSlug);
    final dealTitle = _rowString(
      {'deal_title': deal['title'], ...row},
      const ['deal_title', 'title'],
    );
    return ClaimedDeal.fromJson({
      'id': row['id'],
      'deal_id': dealId,
      'deal_title': dealTitle.isNotEmpty
          ? dealTitle
          : (resolvedBrandName.isNotEmpty
                ? '$resolvedBrandName deal'
                : 'Claimed deal #$dealId'),
      'brand_name': resolvedBrandName,
      'brand_slug': brandSlug,
      'rating': row['rating'],
      'shared_with_friends': row['shared_with_friends'],
      'claimed_at': row['claimed_at'],
      'archived_at': row['archived_at'],
    });
  }

  Future<ClaimedDeal> claimDeal({
    required String accessToken,
    required int dealId,
    int? rating,
    bool archive = false,
    bool? sharedWithFriends,
  }) async {
    final uid = _sb.auth.currentUser?.id;
    if (uid == null) throw Exception('Not authenticated');

    try {
      // Record the claim
      final data = await _sb
          .from('claimed_deals')
          .insert({
            'user_id': uid,
            'deal_id': dealId,
            if (rating != null) 'rating': rating,
            'shared_with_friends': sharedWithFriends ?? false,
          })
          .select(
            'id, deal_id, rating, shared_with_friends, claimed_at, archived_at, '
            'deal:deals!deal_id(title, brand:brands!brand_id(slug, name))',
          )
          .single();

      // For one-time / new-user deals, also archive so they stop showing up
      if (archive) {
        await _sb.from('archived_deals').upsert({
          'user_id': uid,
          'deal_id': dealId,
          'reason': 'claimed',
        }, onConflict: 'user_id,deal_id');
      }

      return _claimedDealFromRow(data);
    } on PostgrestException catch (e) {
      throw Exception(e.message);
    }
  }

  // ── Archived Deals ────────────────────────────────────────────────────────

  Future<List<ArchivedDeal>> getArchivedDeals({
    required String accessToken,
    int limit = 200,
  }) async {
    final uid = _sb.auth.currentUser?.id;
    if (uid == null) return [];

    try {
      final data = await _sb
          .from('archived_deals')
          .select(
            'id, deal_id, reason, created_at, '
            'deal:deals!deal_id(title, brand:brands!brand_id(slug, name))',
          )
          .eq('user_id', uid)
          .order('created_at', ascending: false)
          .limit(limit);
      return (data as List<dynamic>)
          .whereType<Map<String, dynamic>>()
          .map(_archivedDealFromRow)
          .toList();
    } on PostgrestException catch (e) {
      throw Exception(e.message);
    }
  }

  static ArchivedDeal _archivedDealFromRow(Map<String, dynamic> row) {
    final deal = row['deal'] as Map<String, dynamic>? ?? {};
    final brand = deal['brand'] as Map<String, dynamic>? ?? {};
    return ArchivedDeal.fromJson({
      'id': row['id'],
      'deal_id': row['deal_id'],
      'deal_title': deal['title'] ?? '',
      'brand_name': brand['name'] ?? '',
      'brand_slug': brand['slug'] ?? '',
      'reason': row['reason'],
      'archived_at': row['created_at'], // table uses created_at
    });
  }

  Future<ArchivedDeal> archiveDeal({
    required String accessToken,
    required int dealId,
    String reason = 'claimed',
  }) async {
    final uid = _sb.auth.currentUser?.id;
    if (uid == null) throw Exception('Not authenticated');

    try {
      final data = await _sb
          .from('archived_deals')
          .upsert({
            'user_id': uid,
            'deal_id': dealId,
            'reason': reason,
          }, onConflict: 'user_id,deal_id')
          .select(
            'id, deal_id, reason, created_at, '
            'deal:deals!deal_id(title, brand:brands!brand_id(slug, name))',
          )
          .single();
      return _archivedDealFromRow(data);
    } on PostgrestException catch (e) {
      throw Exception(e.message);
    }
  }

  Future<void> unarchiveDeal({
    required String accessToken,
    required int dealId,
  }) async {
    final uid = _sb.auth.currentUser?.id;
    if (uid == null) throw Exception('Not authenticated');

    try {
      await _sb
          .from('archived_deals')
          .delete()
          .eq('user_id', uid)
          .eq('deal_id', dealId);
    } on PostgrestException catch (e) {
      throw Exception(e.message);
    }
  }

  // ── Helpers ───────────────────────────────────────────────────────────────

  String _mapMetric(String metric) {
    switch (metric) {
      case 'protein':
        return 'protein_per_dollar';
      case 'lean_protein':
        return 'protein_per_calorie';
      case 'calories':
        return 'calories_per_dollar';
      // Not a server sort: getTopItems fetches every item by protein/\$ and
      // re-sorts them in the app.
      case 'lean_value':
        return 'protein_per_dollar';
      default:
        return 'protein_per_dollar';
    }
  }

  List<NearbyPlace> _nearbyPlacesFromJson(
    List<Map<String, dynamic>> elements, {
    required double fallbackLatitude,
    required double fallbackLongitude,
  }) {
    return elements.map((element) {
      return NearbyPlace(
        name: (element['name'] ?? '').toString(),
        brand: (element['brand'] ?? '').toString(),
        brandSlug: (element['brand_slug'] as String?)?.trim(),
        hasDeals: element['has_deals'] == true,
        isPlaceholder: false,
        latitude: (element['latitude'] as num?)?.toDouble() ?? fallbackLatitude,
        longitude:
            (element['longitude'] as num?)?.toDouble() ?? fallbackLongitude,
        address: (element['address'] as String?)?.trim(),
      );
    }).toList();
  }

  List<NearbyPlace> _fallbackNearbyPlaces({
    required double latitude,
    required double longitude,
    required List<String> brands,
  }) {
    const fallbackBrands = {
      'mcdonald_s': "McDonald's",
      'burger_king': 'Burger King',
      'wendy_s': "Wendy's",
    };
    final slugs = brands.isEmpty ? fallbackBrands.keys : brands;
    var index = 0;
    return slugs.where(fallbackBrands.containsKey).map((slug) {
      final angle = index++ * (math.pi * 2 / 6);
      final latOffset = math.sin(angle) * 0.012;
      final lonOffset = math.cos(angle) * 0.012;
      return NearbyPlace(
        name: fallbackBrands[slug]!,
        brand: fallbackBrands[slug]!,
        brandSlug: slug,
        hasDeals: true,
        isPlaceholder: true,
        latitude: latitude + latOffset,
        longitude: longitude + lonOffset,
        address: 'Nearby location lookup pending',
      );
    }).toList();
  }

  List<BrandReference> _fallbackBrands() {
    return [
      BrandReference(slug: 'mcdonald_s', name: "McDonald's"),
      BrandReference(slug: 'burger_king', name: 'Burger King'),
      BrandReference(slug: 'wendy_s', name: "Wendy's"),
      BrandReference(slug: 'sonic', name: 'Sonic'),
      BrandReference(slug: 'jack_in_the_box', name: 'Jack in the Box'),
      BrandReference(slug: 'whataburger', name: 'Whataburger'),
    ];
  }
}
