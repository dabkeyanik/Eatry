import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:food_deals/services/api_service.dart';

import '../app_feature_tests/support/fixture_loader.dart';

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
}
