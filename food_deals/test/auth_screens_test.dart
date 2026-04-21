import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:food_deals/screens/login_screen.dart';
import 'package:food_deals/screens/onboarding_screen.dart';
import 'package:food_deals/screens/signup_screen.dart';

import '../app_feature_tests/support/fake_api_service.dart';
import '../app_feature_tests/support/test_app.dart';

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

      await tester.tap(find.widgetWithText(ElevatedButton, 'Login'));
      await tester.pumpAndSettle();

      expect(find.text('Login Here'), findsOneWidget);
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

      await tester.tap(find.widgetWithText(ElevatedButton, 'Get Started'));
      await tester.pumpAndSettle();

      expect(find.text('Create Account'), findsOneWidget);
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

      await tester.tap(find.widgetWithText(ElevatedButton, 'Login'));
      await tester.pumpAndSettle();

      expect(find.text('Please enter email and password.'), findsOneWidget);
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
      await tester.tap(find.widgetWithText(ElevatedButton, 'Sign Up'));
      await tester.pump();
      await tester.pumpAndSettle();

      expect(find.text('Pick a username'), findsOneWidget);
      expect(find.text('Continue'), findsOneWidget);
    });
  });
}
