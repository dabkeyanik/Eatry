import 'package:flutter_test/flutter_test.dart';
import 'package:food_deals/services/api_service.dart';

import '../app_feature_tests/support/fake_api_service.dart';

/// A deal that matches no search term in particular — like the ones actually in
/// the database, which are discount offers rather than named menu items.
DealSummary _genericDeal() {
  return DealSummary(
    dealId: '23',
    optionId: '150',
    title: r'$3 Off $20+ Purchase',
    brandSlug: 'wendy_s',
    restaurant: "Wendy's",
    dealType: 'fixed_off',
    requiresApp: false,
    requiresLoyalty: false,
    app: '',
    platformSlug: null,
    storeExternalId: null,
    listingUrl: null,
    price: 17,
    regularPrice: 20,
    savings: 3,
    calories: 2322,
    proteinG: 135,
    valueScore: null,
    proteinPerDollar: 7.94,
    proteinPerCalorie: 0.0581,
    caloriesPerDollar: 136.58,
    overallRank: 1,
    brandRank: 1,
    optionLabel: null,
    couponLinks: null,
  );
}

void main() {
  group('default search query', () {
    test('an empty query keeps every ranked deal', () async {
      final api = FakeApiService(overrideTopDeals: [_genericDeal()]);

      final deals = await api.getTopDeals(
        accessToken: 'token',
        food: '',
        metric: 'lean_protein',
        topN: 20,
        offset: 0,
      );

      expect(deals, hasLength(1));
    });

    test('rerank drops deals that do not match the query', () {
      // This is why booting with a hardcoded "burger" showed nothing: the
      // database holds discount offers, not deals named after a burger.
      expect(rerankDealsForSearch([_genericDeal()], 'burger'), isEmpty);
      expect(rerankDealsForSearch([_genericDeal()], ''), hasLength(1));
    });
  });

  group('search alias expansion (Phase 2.3)', () {
    const aliases = {
      'dlt': 'doritos locos tacos',
      'whopper': 'burger',
      'big mac': 'big mac',
    };

    test('a query containing an alias phrase gains its canonical phrase', () {
      // The verified real gap: Taco Bell's own item name shares no substring
      // with "dlt", so nothing downstream can find it without this.
      expect(
        expandQueryWithAliases('dlt', aliases),
        'dlt doritos locos tacos',
      );
    });

    test('an unmatched query is returned unchanged', () {
      expect(expandQueryWithAliases('crunchwrap', aliases), 'crunchwrap');
    });

    test('an empty query is returned unchanged', () {
      expect(expandQueryWithAliases('', aliases), '');
    });

    test('empty aliases is a no-op regardless of the query', () {
      expect(expandQueryWithAliases('whopper', const {}), 'whopper');
    });

    test('a canonical phrase already present in the query is not repeated', () {
      // "big mac" -> "big mac" is its own canonical phrase; expanding it
      // should not duplicate the query.
      expect(expandQueryWithAliases('big mac', aliases), 'big mac');
    });

    test('a query can match more than one alias', () {
      final expanded = expandQueryWithAliases('whopper or dlt', aliases);
      expect(expanded, contains('burger'));
      expect(expanded, contains('doritos locos tacos'));
    });
  });
}
