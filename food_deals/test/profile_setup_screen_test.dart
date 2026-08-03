import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:food_deals/screens/profile_setup_screen.dart';

import '../app_feature_tests/support/fake_api_service.dart';
import '../app_feature_tests/support/test_app.dart';

Future<void> _pumpWizard(WidgetTester tester) async {
  await tester.pumpWidget(
    buildTestApp(
      ProfileSetupScreen(
        accessToken: 'token',
        apiService: FakeApiService(),
        enableLocationLookup: false,
        enableMap: false,
      ),
    ),
  );
  await tester.pumpAndSettle();
}

Future<void> _tap(WidgetTester tester, Finder finder) async {
  await tester.ensureVisible(finder);
  await tester.pumpAndSettle();
  await tester.tap(finder);
  await tester.pumpAndSettle();
}

void main() {
  group('profile setup', () {
    testWidgets('will not advance past an invalid username', (tester) async {
      await _pumpWizard(tester);

      await _tap(tester, find.widgetWithText(ElevatedButton, 'Continue'));

      expect(find.text('Username is required'), findsOneWidget);
      expect(find.text('Pick a username'), findsOneWidget);

      await tester.enterText(find.byType(TextField), 'A B');
      await _tap(tester, find.widgetWithText(ElevatedButton, 'Continue'));

      expect(
        find.text('3-30 characters: lowercase letters, numbers, underscores'),
        findsOneWidget,
      );
    });

    testWidgets('walks forward and back through the steps', (tester) async {
      await _pumpWizard(tester);

      await tester.enterText(find.byType(TextField), 'john_doe');
      await _tap(tester, find.widgetWithText(ElevatedButton, 'Continue'));
      expect(find.text('What should we call you?'), findsOneWidget);

      await _tap(tester, find.widgetWithText(ElevatedButton, 'Continue'));
      expect(find.text('What food are you into?'), findsOneWidget);

      // Back exists from step two on; the wizard used to be one-way.
      await _tap(tester, find.widgetWithText(TextButton, 'Back'));
      expect(find.text('What should we call you?'), findsOneWidget);
    });

    testWidgets('food chips toggle, and only the optional steps skip', (
      tester,
    ) async {
      await _pumpWizard(tester);

      // A username is required before a profile can be created, so step one
      // offers no way past it.
      expect(find.text('Skip for now'), findsNothing);

      await tester.enterText(find.byType(TextField), 'john_doe');
      await _tap(tester, find.widgetWithText(ElevatedButton, 'Continue'));
      await _tap(tester, find.widgetWithText(ElevatedButton, 'Continue'));

      expect(find.text('Skip for now'), findsOneWidget);

      final chip = find.text('🍔 Burgers');
      expect(chip, findsOneWidget);

      Color chipColor() => (tester
                  .widget<Material>(
                    find.ancestor(of: chip, matching: find.byType(Material)).first,
                  )
                  .color ??
              const Color(0x00000000));

      final unselected = chipColor();
      await _tap(tester, chip);
      expect(chipColor(), isNot(unselected));
    });
  });
}
