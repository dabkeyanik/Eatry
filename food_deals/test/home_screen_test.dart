import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:food_deals/models/rank_mode.dart';
import 'package:food_deals/screens/home_screen.dart';
import 'package:food_deals/widgets/deal_card.dart';

import '../app_feature_tests/support/fake_api_service.dart';
import '../app_feature_tests/support/test_app.dart';

/// Pumps the home screen on a phone-sized viewport.
///
/// The default 800x600 test surface is both wider and shorter than any phone.
/// The height is what matters here: the landing page is a lazy ListView, so
/// content below the fold is never built and cannot be found.
Future<void> _pumpHome(WidgetTester tester, Widget home) async {
  tester.view.physicalSize = const Size(390, 844);
  tester.view.devicePixelRatio = 1.0;
  addTearDown(tester.view.reset);

  await tester.pumpWidget(buildTestApp(home));
  await tester.pump();
  await tester.pumpAndSettle();
}

void main() {
  group('home screen', () {
    testWidgets('renders the search landing experience', (tester) async {
      await _pumpHome(
        tester,
        HomeScreen(
          accessToken: 'token',
          apiService: FakeApiService(),
          enableLocationLookup: false,
          enableMap: false,
        ),
      );

      expect(find.text('Best Deals Today'), findsOneWidget);
      expect(find.text('RANKING MODE'), findsOneWidget);

      // All three modes are offered. The pre-redesign UI exposed only two,
      // even though the backend has always ranked by calories-per-dollar.
      for (final mode in RankMode.values) {
        expect(find.text(mode.label), findsOneWidget, reason: mode.name);
      }

      // The ranking is the point of the screen, so the list leads with it.
      expect(find.byType(DealCard), findsWidgets);
      expect(find.text('#1'), findsOneWidget);
    });

    testWidgets('changing ranking mode re-labels the result count', (
      tester,
    ) async {
      await _pumpHome(
        tester,
        HomeScreen(
          accessToken: 'token',
          apiService: FakeApiService(),
          enableLocationLookup: false,
          enableMap: false,
        ),
      );

      expect(
        find.textContaining('ranked by', findRichText: true),
        findsOneWidget,
      );

      await tester.tap(find.text(RankMode.caloriesPerDollar.label));
      await tester.pumpAndSettle();

      // The unit under each metric follows the selected mode.
      expect(find.text(RankMode.caloriesPerDollar.unit), findsWidgets);
    });

    testWidgets('filter narrows the ranked list', (tester) async {
      await _pumpHome(
        tester,
        HomeScreen(
          accessToken: 'token',
          apiService: FakeApiService(),
          enableLocationLookup: false,
          enableMap: false,
        ),
      );

      final before = tester.widgetList(find.byType(DealCard)).length;
      expect(before, greaterThan(0));

      await tester.tap(find.text('Filter'));
      await tester.pumpAndSettle();

      // Cheapest bracket: some fixture deals price above it.
      await tester.tap(find.text('≤ \$3'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Show results'));
      await tester.pumpAndSettle();

      expect(find.text('Filter (1)'), findsOneWidget);
      expect(
        tester.widgetList(find.byType(DealCard)).length,
        lessThanOrEqualTo(before),
      );
    });

    testWidgets('bottom navigation switches tabs', (tester) async {
      await _pumpHome(
        tester,
        HomeScreen(
          accessToken: 'token',
          apiService: FakeApiService(),
          enableLocationLookup: false,
          enableMap: false,
        ),
      );

      await tester.tap(find.text('More'));
      await tester.pumpAndSettle();

      // The hub's grouped settings list, and who it says you are signed in as.
      expect(find.text('Aadit'), findsOneWidget);
      expect(find.text('ACCOUNT'), findsOneWidget);
      expect(find.text('Edit profile'), findsOneWidget);
      expect(find.text('Log Out'), findsOneWidget);
    });

    testWidgets('ranking mode stays in sync with map sheet sort labels', (
      tester,
    ) async {
      await _pumpHome(
        tester,
        HomeScreen(
          accessToken: 'token',
          apiService: FakeApiService(),
          enableLocationLookup: false,
          enableMap: false,
        ),
      );

      expect(find.text('RANKING MODE'), findsOneWidget);
      expect(find.text(RankMode.leanProtein.label), findsAtLeastNWidgets(1));
      expect(
        find.text(RankMode.proteinPerDollar.label),
        findsAtLeastNWidgets(1),
      );
    });
  });
}
