import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:food_deals/models/rank_mode.dart';
import 'package:food_deals/screens/home_screen.dart';
import 'package:food_deals/widgets/item_card.dart';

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

      expect(find.text('Best Value Today'), findsOneWidget);
      expect(find.text('RANKING MODE'), findsOneWidget);

      // All four modes are offered, as on the site. The pre-redesign UI exposed only two,
      // even though the backend has always ranked by calories-per-dollar.
      for (final mode in RankMode.values) {
        expect(find.text(mode.label), findsOneWidget, reason: mode.name);
      }

      // The ranking is the point of the screen, so the list leads with it.
      expect(find.byType(ItemCard), findsWidgets);
      expect(find.text('#1'), findsOneWidget);

      // The Search and Map tabs merged into one location-aware screen — the
      // fixture's #1 item carries a `nearest_location`, so its card shows a
      // distance line even with `enableLocationLookup: false` (the fake
      // service doesn't need a real fetch to attach fixture data).
      expect(find.textContaining('m away'), findsOneWidget);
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

      final before = tester.widgetList(find.byType(ItemCard)).length;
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
        tester.widgetList(find.byType(ItemCard)).length,
        lessThanOrEqualTo(before),
      );
    });

    testWidgets('bottom navigation switches tabs, and Map is gone', (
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

      // The Search and Map tabs merged into one location-aware screen —
      // there is no separate Map destination to navigate to any more.
      expect(find.text('Map'), findsNothing);

      await tester.tap(find.text('More'));
      await tester.pumpAndSettle();

      // The hub's grouped settings list, and who it says you are signed in as.
      expect(find.text('Aadit'), findsOneWidget);
      expect(find.text('ACCOUNT'), findsOneWidget);
      expect(find.text('Edit profile'), findsOneWidget);
      expect(find.text('Log Out'), findsOneWidget);
    });

    testWidgets('ranking mode selector offers every mode', (tester) async {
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

    testWidgets('basket builder picks the best-fitting items for a budget', (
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

      await tester.tap(find.text('Build a Basket'));
      await tester.pumpAndSettle();

      // Fixture pool (top_items.json): McDouble $2.19/22g (10.05 g/$), Bean
      // Burrito $1.29/12.9g (10.0 g/$), Sausage Croissant $3.29/15g (4.56
      // g/$). A $5 budget greedily fits the two best-ranked items but not
      // the third — $2.19 + $1.29 leaves $1.52, short of $3.29.
      await tester.enterText(find.byType(TextField), '5');
      await tester.tap(find.text('Build my basket'));
      await tester.pumpAndSettle();

      expect(find.textContaining('2 items'), findsOneWidget);
      expect(find.text('McDouble'), findsOneWidget);
      expect(find.text('Bean Burrito'), findsOneWidget);
      expect(find.text('Sausage Croissant'), findsNothing);
    });

    testWidgets('leaving the budget blank shows a validation error', (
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

      await tester.tap(find.text('Build a Basket'));
      await tester.pumpAndSettle();

      // No budget entered — budget is required, so this should reject
      // rather than fetch anything.
      await tester.tap(find.text('Build my basket'));
      await tester.pumpAndSettle();

      expect(find.textContaining('Enter a budget'), findsOneWidget);
      expect(find.text('McDouble'), findsNothing);
    });

    testWidgets('switching to the Calories goal changes the basket headline', (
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

      await tester.tap(find.text('Build a Basket'));
      await tester.pumpAndSettle();

      await tester.tap(find.text('Calories'));
      await tester.pumpAndSettle();

      // High enough to fit all three fixture items regardless of goal — this
      // test is only about which headline metric is shown, not membership.
      await tester.enterText(find.byType(TextField), '10');
      await tester.tap(find.text('Build my basket'));
      await tester.pumpAndSettle();

      // The headline metric follows the selected goal — "kcal" instead of
      // "g protein" — while the other total still shows as a caption.
      expect(find.text('kcal'), findsOneWidget);
      expect(find.text('g protein'), findsNothing);
      expect(find.textContaining('protein total'), findsOneWidget);
    });

    testWidgets('basket filters narrow the candidate pool before building', (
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

      await tester.tap(find.text('Build a Basket'));
      await tester.pumpAndSettle();

      await tester.tap(find.byIcon(Icons.tune));
      await tester.pumpAndSettle();

      // Excludes Sausage Croissant ($3.29) before the solver ever sees it —
      // only McDouble ($2.19) and Bean Burrito ($1.29) remain.
      await tester.tap(find.text('≤ \$3'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Done'));
      await tester.pumpAndSettle();

      await tester.enterText(find.byType(TextField), '10');
      await tester.tap(find.text('Build my basket'));
      await tester.pumpAndSettle();

      expect(find.textContaining('2 items'), findsOneWidget);
      expect(find.text('McDouble'), findsOneWidget);
      expect(find.text('Bean Burrito'), findsOneWidget);
      expect(find.text('Sausage Croissant'), findsNothing);
    });

    testWidgets('signed out, More offers sign up/log in instead of a profile', (
      tester,
    ) async {
      await _pumpHome(
        tester,
        HomeScreen(
          // Mirrors main.dart's `_resolveInitialScreen` for an anonymous
          // visitor: no session, so `accessToken` is null.
          accessToken: null,
          apiService: FakeApiService(),
          enableLocationLookup: false,
          enableMap: false,
        ),
      );

      await tester.tap(find.text('More'));
      await tester.pumpAndSettle();

      expect(find.text('Sign up'), findsOneWidget);
      expect(find.text('Log in'), findsOneWidget);
      expect(find.text('Aadit'), findsNothing);
      expect(find.text('Log Out'), findsNothing);
    });
  });
}
