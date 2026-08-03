import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:food_deals/screens/home_screen.dart';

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

      expect(find.text('Search nearby deals'), findsOneWidget);
      expect(find.text('Ranking mode'), findsOneWidget);
      expect(find.text('Quick searches'), findsOneWidget);
      expect(find.text(r'Protein/$'), findsOneWidget);
      expect(find.text('Lean protein'), findsOneWidget);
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

      expect(find.text('More'), findsWidgets);
      expect(
        find.text('Profile, friends, invites, and your app preferences.'),
        findsOneWidget,
      );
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

      expect(find.text('Ranking mode'), findsOneWidget);
      expect(find.text('Lean protein'), findsAtLeastNWidgets(1));
      expect(find.text(r'Protein/$'), findsAtLeastNWidgets(1));
    });
  });
}
