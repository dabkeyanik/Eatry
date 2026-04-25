import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:food_deals/services/api_service.dart';

import '../app_feature_tests/support/fixture_loader.dart';

DealSummary _testDeal({
  required String dealId,
  required String title,
  required String restaurant,
  required String brandSlug,
  String? optionLabel,
  double? proteinPerDollar,
  double? proteinPerCalorie,
  double? valueScore,
}) {
  return DealSummary(
    dealId: dealId,
    optionId: 'opt-$dealId',
    title: title,
    brandSlug: brandSlug,
    restaurant: restaurant,
    dealType: 'fixed_price',
    requiresApp: true,
    requiresLoyalty: false,
    app: '$restaurant App',
    platformSlug: null,
    storeExternalId: null,
    listingUrl: null,
    price: 5,
    regularPrice: 8,
    savings: 3,
    calories: 500,
    proteinG: 25,
    valueScore: valueScore ?? 1.5,
    proteinPerDollar: proteinPerDollar ?? 5,
    proteinPerCalorie: proteinPerCalorie ?? 0.05,
    caloriesPerDollar: 100,
    overallRank: 1,
    brandRank: 1,
    optionLabel: optionLabel,
    couponLinks: null,
  );
}

void main() {
  test('DealSummary parses evaluated deal payloads', () {
    final payload = loadFixtureMap('top_deals.json');
    final results = (payload['results'] as List<dynamic>)
        .whereType<Map<String, dynamic>>()
        .map(DealSummary.fromJson)
        .toList();

    expect(results, hasLength(2));
    expect(results.first.title, 'Free Snack Wrap');
    expect(results.first.restaurant, "McDonald's");
    expect(results.first.proteinPerDollar, 16.0);
    expect(results[1].subtitle, contains('Burger stack combo'));
  });

  test('DealDetailResult parses options and items', () {
    final detail = DealDetailResult.fromJson(
      jsonDecode(loadFixture('deal_detail.json')) as Map<String, dynamic>,
    );

    expect(detail.brandName, "McDonald's");
    expect(detail.requiresApp, isTrue);
    expect(detail.options, hasLength(1));
    expect(detail.options.first.items.single.name, 'Ranch Snack Wrap');
    expect(detail.options.first.proteinPerDollar, 16.0);
  });

  test('inferBrandSlugsFromQuery catches brand-specific menu language', () {
    expect(inferBrandSlugsFromQuery('whopper meal'), contains('burger_king'));
    expect(inferBrandSlugsFromQuery('big mac deal'), contains('mcdonald_s'));
    expect(inferBrandSlugsFromQuery('frosty run'), contains('wendy_s'));
  });

  test(
    'rerankDealsForSearch prefers direct concept matches over generic value',
    () {
      final deals = [
        _testDeal(
          dealId: 'bk-1',
          title: 'Whopper Meal',
          restaurant: 'Burger King',
          brandSlug: 'burger_king',
          optionLabel: '1x Whopper + fries + drink',
          proteinPerDollar: 4.8,
        ),
        _testDeal(
          dealId: 'mcd-1',
          title: 'Free Snack Wrap',
          restaurant: "McDonald's",
          brandSlug: 'mcdonald_s',
          optionLabel: '1x Ranch Snack Wrap',
          proteinPerDollar: 16,
        ),
      ];

      final reranked = rerankDealsForSearch(
        deals,
        'whopper',
        metric: 'protein',
      );

      expect(reranked, isNotEmpty);
      expect(reranked.first.brandSlug, 'burger_king');
    },
  );

  test(
    'rerankDealsForSearch handles multi-token queries with partial matches',
    () {
      final deals = [
        _testDeal(
          dealId: 'mcd-1',
          title: 'Free Snack Wrap',
          restaurant: "McDonald's",
          brandSlug: 'mcdonald_s',
          optionLabel: '1x Ranch Snack Wrap with crispy chicken',
          proteinPerDollar: 16,
        ),
        _testDeal(
          dealId: 'wen-1',
          title: r'$3 Off $20+ Purchase',
          restaurant: "Wendy's",
          brandSlug: 'wendy_s',
          optionLabel: '3x Crispy Chicken Sandwich',
          proteinPerDollar: 8.1,
        ),
      ];

      final reranked = rerankDealsForSearch(
        deals,
        'chicken pizza',
        metric: 'protein',
      );

      expect(reranked, isNotEmpty);
      expect(
        reranked.every(
          (deal) => '${deal.title} ${deal.subtitle}'.toLowerCase().contains(
            'chicken',
          ),
        ),
        isTrue,
      );
    },
  );
}
