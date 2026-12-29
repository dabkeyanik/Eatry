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

      expect(find.text("MCDONALD'S"), findsOneWidget);
      expect(find.text('Free Snack Wrap'), findsOneWidget);
      expect(find.text('App required'), findsOneWidget);

      // Price, the saving and what it was ranked at.
      // Once in the header, once under "With this deal" (Phase 2.5).
      expect(find.text(r'$1.00'), findsNWidgets(2));
      expect(find.text(r'$3.29'), findsOneWidget);
      expect(find.textContaining('Save \$2.29'), findsOneWidget);
      expect(find.text('#1'), findsOneWidget);

      // The macro stat blocks.
      expect(find.text('PROTEIN'), findsOneWidget);
      expect(find.text('CALORIES'), findsOneWidget);
      expect(find.text('16'), findsOneWidget);
      expect(find.text('330'), findsOneWidget);

      // 0.048 g/kcal protein-per-calorie inverts to 1/0.048 ≈ 20.8 calories
      // needed per gram of protein — lower is leaner.
      expect(find.text('LEAN PROTEIN'), findsOneWidget);
      expect(find.text('20.8'), findsOneWidget);

      // The item this deal discounts, and what the deal does to its metric
      // (Phase 2.5): 4.9 g/$ on its own vs 16.0 g/$ with the deal applied.
      expect(find.text('What this deal is on'), findsOneWidget);
      expect(find.text('NORMALLY'), findsOneWidget);
      expect(find.text('4.9'), findsOneWidget);
      expect(find.text('WITH THIS DEAL'), findsOneWidget);
      // Also the headline metric at the top of the screen.
      expect(find.text('16.0'), findsNWidgets(2));
      expect(
        find.text('See Ranch Snack Wrap on its own'),
        findsOneWidget,
      );

      expect(
        find.text(
          "New users in the McDonald's app can unlock a free Snack Wrap with a minimum purchase.",
        ),
        findsOneWidget,
      );
      await tester.scrollUntilVisible(find.text('Before you claim'), 250);
      expect(find.text('Before you claim'), findsOneWidget);
      await tester.scrollUntilVisible(find.text('EVALUATED OPTIONS'), 250);
      expect(find.text('EVALUATED OPTIONS'), findsOneWidget);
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
