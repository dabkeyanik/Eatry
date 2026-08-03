import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:food_deals/screens/onboarding_screen.dart';
import 'package:food_deals/widgets/responsive.dart';

/// Renders [child] at a specific logical window size.
Future<void> _pumpAt(
  WidgetTester tester,
  Size size,
  Widget child,
) async {
  tester.view.physicalSize = size;
  tester.view.devicePixelRatio = 1.0;
  addTearDown(tester.view.reset);
  await tester.pumpWidget(MaterialApp(home: child));
  await tester.pump();
}

const _desktop = Size(1440, 900);
const _phone = Size(390, 844);

void main() {
  group('PhoneColumn', () {
    testWidgets('caps width on desktop', (tester) async {
      await _pumpAt(
        tester,
        _desktop,
        const PhoneColumn(child: Scaffold(body: Text('content'))),
      );

      final box = tester.getSize(find.byType(Scaffold));
      expect(box.width, kPhoneMaxWidth);
    });

    testWidgets('reports the capped width through MediaQuery', (tester) async {
      late double seen;
      await _pumpAt(
        tester,
        _desktop,
        PhoneColumn(
          child: Builder(
            builder: (context) {
              seen = MediaQuery.of(context).size.width;
              return const SizedBox.shrink();
            },
          ),
        ),
      );

      // Screens lay out off MediaQuery; if this still reported 1440 they would
      // size for the full window and overflow the 520px column.
      expect(seen, kPhoneMaxWidth);
    });

    testWidgets('leaves phone widths untouched', (tester) async {
      await _pumpAt(
        tester,
        _phone,
        const PhoneColumn(child: Scaffold(body: Text('content'))),
      );

      expect(tester.getSize(find.byType(Scaffold)).width, _phone.width);
    });
  });

  group('onboarding', () {
    testWidgets('uses the side-by-side layout on desktop', (tester) async {
      await _pumpAt(tester, _desktop, const OnboardingScreen());

      final image = tester.getRect(find.byType(Image));
      final headline = tester.getRect(
        find.text('Find the Best Deals in Your City!'),
      );

      // Side by side: the copy starts to the right of where the art ends.
      expect(headline.left, greaterThan(image.right - 1));
      expect(find.text('Get Started'), findsOneWidget);
      expect(find.text('Login'), findsOneWidget);
    });

    testWidgets('stacks art above copy on a phone', (tester) async {
      await _pumpAt(tester, _phone, const OnboardingScreen());

      final image = tester.getRect(find.byType(Image));
      final headline = tester.getRect(
        find.text('Find the Best Deals in Your City!'),
      );

      expect(headline.top, greaterThan(image.top));
      expect(find.text('Get Started'), findsOneWidget);
    });

    testWidgets('desktop layout fits without overflowing', (tester) async {
      await _pumpAt(tester, _desktop, const OnboardingScreen());
      // pumpWidget throws on overflow, so reaching here is the assertion.
      expect(tester.takeException(), isNull);
    });
  });
}
