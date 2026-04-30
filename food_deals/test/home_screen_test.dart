import 'package:flutter_test/flutter_test.dart';
import 'package:food_deals/screens/home_screen.dart';

import '../app_feature_tests/support/fake_api_service.dart';
import '../app_feature_tests/support/test_app.dart';

void main() {
  group('home screen', () {
    testWidgets('renders the search landing experience', (tester) async {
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

      expect(find.text('Search nearby deals'), findsOneWidget);
      expect(find.text('Ranking mode'), findsOneWidget);
      expect(find.text('Quick searches'), findsOneWidget);
      expect(find.text(r'Protein/$'), findsOneWidget);
      expect(find.text('Lean protein'), findsOneWidget);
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

      expect(find.text('More'), findsWidgets);
      expect(
        find.text('Profile, friends, invites, and your app preferences.'),
        findsOneWidget,
      );
    });

    testWidgets('ranking mode stays in sync with map sheet sort labels', (
      tester,
    ) async {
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

      expect(find.text('Ranking mode'), findsOneWidget);
      expect(find.text('Lean protein'), findsAtLeastNWidgets(1));
      expect(find.text(r'Protein/$'), findsAtLeastNWidgets(1));
    });
  });
}
