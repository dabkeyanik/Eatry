import 'package:flutter_test/flutter_test.dart';
import 'package:food_deals/screens/deal_detail_screen.dart';
import 'package:food_deals/services/api_service.dart';

import '../app_feature_tests/support/fake_api_service.dart';
import '../app_feature_tests/support/test_app.dart';

DealSummary _sampleDeal() {
  return DealSummary(
    dealId: 'deal-mcd-1',
    optionId: 'opt-mcd-1',
    title: 'Free Snack Wrap',
    brandSlug: 'mcdonalds',
    restaurant: "McDonald's",
    dealType: 'free_item',
    requiresApp: true,
    requiresLoyalty: true,
    app: "McDonald's App",
    platformSlug: null,
    storeExternalId: null,
    listingUrl: null,
    price: 1,
    regularPrice: 3.29,
    savings: 2.29,
    calories: 330,
    proteinG: 16,
    valueScore: 2.29,
    proteinPerDollar: 16,
    proteinPerCalorie: 0.048,
    caloriesPerDollar: 330,
    overallRank: 1,
    brandRank: 1,
    optionLabel: '1x Ranch Snack Wrap',
    couponLinks: null,
  );
}

void main() {
  group('deal detail screen', () {
    testWidgets('renders evaluated detail payload', (tester) async {
      await tester.pumpWidget(
        buildTestApp(
          DealDetailScreen(
            deal: _sampleDeal(),
            accessToken: 'token',
            metric: 'protein',
            apiService: FakeApiService(),
          ),
        ),
      );

      await tester.pump();
      await tester.pumpAndSettle();

      expect(find.text("McDonald's"), findsOneWidget);
      expect(find.text('Free Snack Wrap'), findsOneWidget);
      expect(find.text('App required'), findsOneWidget);
      expect(find.text('Lean protein'), findsAtLeastNWidgets(1));
      expect(
        find.text(
          "New users in the McDonald's app can unlock a free Snack Wrap with a minimum purchase.",
        ),
        findsOneWidget,
      );
      await tester.scrollUntilVisible(find.text('Before you claim'), 250);
      expect(find.text('Before you claim'), findsOneWidget);
      expect(find.text('Value snapshot'), findsOneWidget);
      expect(find.text('Best option'), findsOneWidget);
      await tester.scrollUntilVisible(find.text('Claim & archive'), 250);
      expect(find.text('Claim & archive'), findsOneWidget);
    });

    testWidgets('shows error state when detail lookup fails', (tester) async {
      await tester.pumpWidget(
        buildTestApp(
          DealDetailScreen(
            deal: _sampleDeal(),
            accessToken: 'token',
            metric: 'protein',
            apiService: FakeApiService(failDetail: true),
          ),
        ),
      );

      await tester.pump();
      await tester.pumpAndSettle();

      expect(find.text('Detail unavailable'), findsOneWidget);
    });
  });
}
