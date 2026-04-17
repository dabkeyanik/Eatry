import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:food_deals/screens/home_screen.dart';

import '../app_feature_tests/support/fake_api_service.dart';
import '../app_feature_tests/support/test_app.dart';

void main() {
  group('home screen', () {
    testWidgets('loads feed with fake evaluated deals', (tester) async {
      await tester.pumpWidget(
        buildTestApp(
          HomeScreen(
            accessToken: 'token',
            apiService: FakeApiService(),
            enableLocationLookup: false,
            enableMap: false,
          ),
        ),
      );

      await tester.pump();
      await tester.pumpAndSettle();

      expect(find.text('top deals'), findsOneWidget);
      expect(
        find.text(
          'Social feed placeholder is ready. Deals will connect to feed interactions later.',
        ),
        findsNothing,
      );
      expect(find.text('Go to Deal'), findsOneWidget);
    });

    testWidgets('bottom navigation switches tabs', (tester) async {
      await tester.pumpWidget(
        buildTestApp(
          HomeScreen(
            accessToken: 'token',
            apiService: FakeApiService(),
            enableLocationLookup: false,
            enableMap: false,
          ),
        ),
      );

      await tester.pump();
      await tester.pumpAndSettle();
      await tester.tap(find.text('More'));
      await tester.pumpAndSettle();

      expect(find.text('More (placeholder)'), findsOneWidget);
    });
  });
}
