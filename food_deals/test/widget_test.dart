import 'package:flutter_test/flutter_test.dart';
import 'package:food_deals/main.dart';

void main() {
  testWidgets('app launches into onboarding when there is no session', (
    WidgetTester tester,
  ) async {
    await tester.pumpWidget(const MyApp());
    await tester.pumpAndSettle();

    expect(find.text('Find the Best Deals in Your City.'), findsOneWidget);
    expect(find.text("Get Started — it's free"), findsOneWidget);
    expect(find.text('Already have an account? Log In'), findsOneWidget);
  });
}
