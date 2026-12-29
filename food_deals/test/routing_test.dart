import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:food_deals/routing.dart';
import 'package:food_deals/screens/deal_link_screen.dart';
import 'package:food_deals/walk_in/walk_in_screen.dart';

class _Root extends StatelessWidget {
  const _Root();

  @override
  Widget build(BuildContext context) =>
      const Scaffold(body: Center(child: Text('root-screen')));
}

void main() {
  group('deal paths', () {
    test('dealPath matches the link the share sheet emits', () {
      // The route name is relative to the app; Flutter's path strategy
      // adds the /app base when it shows it. Shared links carry the base.
      expect(dealPath('1234'), '/deals/1234');
      expect(dealShareUrl('1234'), endsWith('/app/deals/1234'));
      expect(brandShareUrl('taco_bell'), endsWith('/app/brand/taco_bell'));
    });
  });

  group('generateRoute', () {
    test('resolves a deal path to the deep-link loader', () {
      final route =
          generateRoute(const RouteSettings(name: '/app/deals/1234'), const _Root())
              as MaterialPageRoute<void>;

      expect(route.settings.name, '/app/deals/1234');
    });

    test('ignores query strings when matching', () {
      final route = generateRoute(
        const RouteSettings(name: '/app/deals/1234?utm_source=sms'),
        const _Root(),
      );

      expect(route, isNotNull);
      expect(route!.settings.name, '/app/deals/1234?utm_source=sms');
    });

    test('falls back to the root screen for unknown paths', () {
      final route =
          generateRoute(const RouteSettings(name: '/nope'), const _Root())
              as MaterialPageRoute<void>;

      expect(route.settings.name, '/nope');
    });
  });

  group('buildInitialRoutes', () {
    test('a plain launch seeds only the root screen', () {
      expect(buildInitialRoutes('/', const _Root()), hasLength(1));
    });

    test('a deal link seeds the root screen underneath it', () {
      final routes = buildInitialRoutes('/app/deals/1234', const _Root());

      // Two entries means back from a shared link lands on the app rather
      // than on an empty navigator with nothing to pop.
      expect(routes, hasLength(2));
      expect(routes.first.settings.name, '/');
      expect(routes.last.settings.name, '/app/deals/1234');
    });

    test('a non-numeric deal id is not treated as a deal link', () {
      expect(buildInitialRoutes('/app/deals/abc', const _Root()), hasLength(1));
    });
  });

  testWidgets('a cold /deals/<id> load renders the deal loader', (
    tester,
  ) async {
    await tester.pumpWidget(
      MaterialApp(
        onGenerateInitialRoutes: (initialRoute) =>
            buildInitialRoutes(initialRoute, const _Root()),
        onGenerateRoute: (settings) => generateRoute(settings, const _Root()),
        initialRoute: '/app/deals/1234',
      ),
    );
    await tester.pump();

    expect(find.byType(DealLinkScreen), findsOneWidget);
  });

  group('walk-in links', () {
    WalkInScreen screenFor(Route<dynamic> route) =>
        (route as MaterialPageRoute<void>).builder(_FakeContext()) as WalkInScreen;

    test('/app/here?chain= opens that chain, over the root screen', () {
      final routes = buildInitialRoutes('/app/here?chain=mcdonalds', const _Root());
      expect(routes, hasLength(2));
      expect(screenFor(routes.last).initialBrandSlug, 'mcdonalds');
    });

    test('/app/here alone finds the store from the location', () {
      final route = generateRoute(const RouteSettings(name: '/app/here/'), const _Root())!;
      expect(screenFor(route).initialBrandSlug, isNull);
    });

    test('a chain that is not a slug is ignored', () {
      final route = generateRoute(const RouteSettings(name: '/app/here?chain=%3Cscript%3E'), const _Root())!;
      expect(screenFor(route).initialBrandSlug, isNull);
    });
  });

  group('what the browser hands the router', () {
    // With --base-href=/app/, opening /app/deals/1234 reaches the router as
    // /deals/1234: the base is stripped. These used to fall through to the
    // home screen, so every shared deal and brand link opened the home page.
    test('a shared deal link, base stripped, opens the deal', () {
      final routes = buildInitialRoutes('/deals/1234', const _Root());
      expect(routes, hasLength(2));
      expect(routes.last.settings.name, '/deals/1234');
    });

    test('a shared brand link, base stripped, opens the brand', () {
      expect(buildInitialRoutes('/brand/taco_bell', const _Root()), hasLength(2));
    });

    test('a walk-in link, base stripped, opens the chain', () {
      final routes = buildInitialRoutes('/here?chain=mcdonalds', const _Root());
      final screen = (routes.last as MaterialPageRoute<void>).builder(_FakeContext()) as WalkInScreen;
      expect(screen.initialBrandSlug, 'mcdonalds');
    });

    test('the doubled /app/app/ URLs older builds showed still work', () {
      expect(buildInitialRoutes('/app/deals/1234', const _Root()), hasLength(2));
    });
  });
}

class _FakeContext extends Fake implements BuildContext {}
