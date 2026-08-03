import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:food_deals/screens/login_screen.dart';
import 'package:food_deals/screens/onboarding_screen.dart';
import 'package:food_deals/screens/signup_screen.dart';

import '../app_feature_tests/support/fake_api_service.dart';
import '../app_feature_tests/support/test_app.dart';

/// Taps a button that may be below the fold on the test surface.
Future<void> _tapButton(WidgetTester tester, String label) async {
  final finder = find.widgetWithText(ElevatedButton, label);
  await tester.ensureVisible(finder);
  await tester.pumpAndSettle();
  await tester.tap(finder);
}

void main() {
  group('auth screens', () {
    testWidgets('onboarding routes to login', (tester) async {
      await tester.pumpWidget(
        buildTestApp(
          OnboardingScreen(
            apiService: FakeApiService(),
            enableLocationLookup: false,
            enableMap: false,
          ),
        ),
      );

      await _tapButton(tester, 'Already have an account? Log In');
      await tester.pumpAndSettle();

      expect(find.text('Welcome back'), findsOneWidget);
    });

    testWidgets('onboarding routes to signup', (tester) async {
      await tester.pumpWidget(
        buildTestApp(
          OnboardingScreen(
            apiService: FakeApiService(),
            enableLocationLookup: false,
            enableMap: false,
          ),
        ),
      );

      await _tapButton(tester, "Get Started — it's free");
      await tester.pumpAndSettle();

      expect(find.text('Create account'), findsOneWidget);
    });

    testWidgets('login shows validation message when fields are empty', (
      tester,
    ) async {
      await tester.pumpWidget(
        buildTestApp(
          LoginScreen(
            apiService: FakeApiService(),
            enableLocationLookup: false,
            enableMap: false,
          ),
        ),
      );

      await _tapButton(tester, 'Log In');
      await tester.pumpAndSettle();

      expect(find.text('Please enter email and password.'), findsOneWidget);
    });

    testWidgets('password field can be revealed', (tester) async {
      await tester.pumpWidget(
        buildTestApp(
          LoginScreen(
            apiService: FakeApiService(),
            enableLocationLookup: false,
            enableMap: false,
          ),
        ),
      );

      TextField passwordField() =>
          tester.widget<TextField>(find.byType(TextField).at(1));

      expect(passwordField().obscureText, isTrue);
      await tester.tap(find.byTooltip('Show password'));
      await tester.pumpAndSettle();
      expect(passwordField().obscureText, isFalse);
    });

    testWidgets('signup success routes into profile setup', (tester) async {
      await tester.pumpWidget(
        buildTestApp(
          SignupScreen(
            apiService: FakeApiService(),
            enableLocationLookup: false,
            enableMap: false,
          ),
        ),
      );

      await tester.enterText(find.byType(TextField).at(0), 'hi@example.com');
      await tester.enterText(find.byType(TextField).at(1), 'password123');
      await _tapButton(tester, 'Create Account');
      await tester.pump();
      await tester.pumpAndSettle();

      expect(find.text('Pick a username'), findsOneWidget);
      expect(find.text('Continue'), findsOneWidget);
    });
  });
}
