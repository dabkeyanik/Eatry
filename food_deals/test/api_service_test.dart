import 'package:flutter_test/flutter_test.dart';
import 'package:food_deals/services/api_service.dart';

void main() {
  group('normalizeRpcJsonRow', () {
    test('unwraps get_top_deals payloads from Supabase RPC rows', () {
      final wrappedRow = {
        'get_top_deals': {
          'deal_id': '16',
          'option_id': '1',
          'title': 'Free Snack Wrap',
          'brand_name': "McDonald's",
          'brand_slug': 'mcdonald_s',
          'deal_type': 'free_item',
          'requires_app': true,
          'requires_loyalty': true,
          'out_of_pocket': 1.0,
          'total_calories': 275.0,
          'total_protein_g': 11.5,
          'metrics': {
            'protein_per_dollar': 11.5,
            'protein_per_calorie': 0.0418,
          },
          'ranks': {'overall': 2, 'brand': 1},
          'coupon_links': {'claim_url': 'https://example.com/deal'},
          'brand': {'slug': 'mcdonald_s', 'name': "McDonald's"},
        },
      };

      final normalized = normalizeRpcJsonRow(
        wrappedRow,
        expectedKey: 'get_top_deals',
      );
      final deal = DealSummary.fromJson(normalized);

      expect(deal.dealId, '16');
      expect(deal.title, 'Free Snack Wrap');
      expect(deal.brandSlug, 'mcdonald_s');
      expect(deal.restaurant, "McDonald's");
      expect(deal.price, 1.0);
      expect(deal.requiresApp, isTrue);
    });

    test('leaves already-flat rows untouched', () {
      final flatRow = {
        'deal_id': '99',
        'title': 'Whopper Meal',
        'brand_name': 'Burger King',
        'brand_slug': 'burger_king',
      };

      final normalized = normalizeRpcJsonRow(
        flatRow,
        expectedKey: 'get_top_deals',
      );

      expect(normalized, same(flatRow));
    });
  });
}
