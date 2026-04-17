import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:food_deals/screens/onboarding_screen.dart';
import 'package:integration_test/integration_test.dart';

import '../app_feature_tests/support/fake_api_service.dart';
import '../app_feature_tests/support/test_app.dart';

void main() {
  IntegrationTestWidgetsFlutterBinding.ensureInitialized();

  testWidgets('onboarding to login to home flow works', (tester) async {
    await tester.pumpWidget(
      buildTestApp(
        OnboardingScreen(
          apiService: FakeApiService(),
          enableLocationLookup: false,
          enableMap: false,
        ),
      ),
    );

    expect(find.text('Find the Best Deals in Your City!'), findsOneWidget);

    await tester.tap(find.widgetWithText(ElevatedButton, 'Login'));
    await tester.pumpAndSettle();

    await tester.enterText(find.byType(TextField).at(0), 'qa@example.com');
    await tester.enterText(find.byType(TextField).at(1), 'password123');
    await tester.tap(find.widgetWithText(ElevatedButton, 'Login'));
    await tester.pump();
    await tester.pumpAndSettle();

    expect(find.text('top deals'), findsOneWidget);
    expect(find.text('Search'), findsOneWidget);
    expect(find.text('Go to Deal'), findsOneWidget);
  });
}
