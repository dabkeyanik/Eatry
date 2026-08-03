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
  group('CardGrid', () {
    testWidgets('stacks in one column on a phone', (tester) async {
      await _pumpAt(
        tester,
        _phone,
        const Scaffold(
          body: CardGrid(
            children: [
              SizedBox(height: 40, child: Text('a')),
              SizedBox(height: 40, child: Text('b')),
            ],
          ),
        ),
      );

      final a = tester.getRect(find.text('a'));
      final b = tester.getRect(find.text('b'));
      expect(b.top, greaterThan(a.top));
      expect(b.left, a.left);
    });

    testWidgets('fills the width with columns on desktop', (tester) async {
      await _pumpAt(
        tester,
        _desktop,
        const Scaffold(
          body: CardGrid(
            children: [
              SizedBox(height: 40, child: Text('a')),
              SizedBox(height: 40, child: Text('b')),
            ],
          ),
        ),
      );

      final a = tester.getRect(find.text('a'));
      final b = tester.getRect(find.text('b'));
      // Side by side, not stacked: the window is filled by adding columns
      // rather than by stretching one card into an unreadable band.
      expect(b.left, greaterThan(a.left));
      expect(b.top, a.top);
    });

    test('column count grows with the viewport', () {
      expect(gridColumnsFor(390), 1);
      expect(gridColumnsFor(899), 1);
      expect(gridColumnsFor(1000), 2);
      expect(gridColumnsFor(1440), 3);
      expect(gridColumnsFor(1920), 4);
    });

    test('page gutter grows with the viewport', () {
      expect(pageGutter(390), 16);
      expect(pageGutter(1000), 32);
      expect(pageGutter(1920), 48);
    });
  });

  group('onboarding', () {
    // The hero is drawn rather than photographed, so the rank badge inside it
    // is what locates the art on screen.
    final art = find.text('#1');
    final headline = find.text('Find the Best Deals in Your City.');

    testWidgets('uses the side-by-side layout on desktop', (tester) async {
      await _pumpAt(tester, _desktop, const OnboardingScreen());

      // Side by side: the copy starts to the right of where the art ends.
      expect(
        tester.getRect(headline).left,
        greaterThan(tester.getRect(art).right),
      );
      expect(find.text("Get Started — it's free"), findsOneWidget);
      expect(find.text('Already have an account? Log In'), findsOneWidget);
    });

    testWidgets('stacks art above copy on a phone', (tester) async {
      await _pumpAt(tester, _phone, const OnboardingScreen());

      expect(
        tester.getRect(headline).top,
        greaterThan(tester.getRect(art).top),
      );
      expect(find.text("Get Started — it's free"), findsOneWidget);
    });

    testWidgets('desktop layout fits without overflowing', (tester) async {
      await _pumpAt(tester, _desktop, const OnboardingScreen());
      // pumpWidget throws on overflow, so reaching here is the assertion.
      expect(tester.takeException(), isNull);
    });
  });
}
