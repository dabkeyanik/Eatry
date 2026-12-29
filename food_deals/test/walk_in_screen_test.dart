import 'dart:convert';
import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:food_deals/theme/app_theme.dart';
import 'package:food_deals/walk_in/walk_in_rules.dart';
import 'package:food_deals/walk_in/walk_in_service.dart';
import 'package:food_deals/walk_in/walk_in_screen.dart';

// McDonald's as get_top_items returned it on 2026-12-20 (the site's
// walk-in fixture), and that day at noon.
final _mcd = [
  for (final m in jsonDecode(
    File('../scrapers/tests/fixtures/here_mcdonalds_items.json').readAsStringSync(),
  ) as List)
    WalkInItem.fromJson({...Map<String, dynamic>.from(m as Map), 'brand_slug': 'mcdonald_s'}),
];
final _noon = DateTime.utc(2026, 12, 20, 12);

const _brands = [
  WalkInBrand(slug: 'mcdonald_s', name: "McDonald's", urlSlug: 'mcdonalds', qids: ['Q38076']),
  WalkInBrand(slug: 'wendy_s', name: "Wendy's", urlSlug: 'wendys', qids: ['Q550258']),
];

/// No network, no device storage.
class _FakeService extends WalkInService {
  _FakeService({this.places = const [], this.index});

  final List<Place> places;
  final PriceIndex? index;
  final saved = <String, PriceAdjust?>{};
  List<String>? lastMenus;

  @override
  Future<List<WalkInBrand>> brands() async => _brands;

  @override
  Future<List<WalkInItem>> menus(List<String> slugs) async {
    lastMenus = slugs;
    return [for (final it in _mcd) if (slugs.contains(it.brandSlug)) it];
  }

  @override
  Future<PriceIndex?> priceIndex() async => index;

  @override
  Future<ZipLocation?> geocodeZip(String zip) async => zip == '92101'
      ? const ZipLocation(32.7, -117.2, 'San Diego, CA', Area(city: 'San Diego', state: 'CA', stateName: 'California'))
      : null;

  @override
  Future<List<Place>> findNearby(double lat, double lng, double radiusM) async => places;

  @override
  Future<WalkInPrefs> loadPrefs() async => const WalkInPrefs();

  @override
  Future<void> savePrefs(WalkInPrefs p) async {}

  @override
  Future<PriceAdjust?> loadAdjust(String key) async => saved[key];

  @override
  Future<void> saveAdjust(String key, PriceAdjust? adj) async => saved[key] = adj;
}

Future<void> _pump(WidgetTester tester, Widget screen) async {
  tester.view.physicalSize = const Size(430, 1600);
  tester.view.devicePixelRatio = 1.0;
  addTearDown(tester.view.reset);
  await tester.pumpWidget(MaterialApp(theme: buildAppTheme(), home: screen));
  await tester.pumpAndSettle();
}

void main() {
  testWidgets('a chain opens straight to its best order', (tester) async {
    final service = _FakeService();
    await _pump(
      tester,
      WalkInScreen(service: service, initialBrandSlug: 'mcdonald_s', locateOnOpen: false, now: () => _noon),
    );

    expect(find.text('ORDERING AT'), findsOneWidget);
    expect(find.text("McDonald's"), findsOneWidget);
    expect(find.text(r'BEST ORDER UNDER $10 FOR PROTEIN'), findsOneWidget);
    // The same order the site builds (walk_in_cases.json, "lunch, protein,
    // $10"): one McDouble at its $3 deal price, then menu prices.
    expect(find.text(r'62 g protein · $9.78'), findsOneWidget);
    expect(find.text('McDouble  · deal'), findsOneWidget);
    expect(service.lastMenus, ['mcdonald_s']);
  });

  testWidgets('a smaller budget builds a smaller order', (tester) async {
    await _pump(
      tester,
      WalkInScreen(service: _FakeService(), initialBrandSlug: 'mcdonalds', locateOnOpen: false, now: () => _noon),
    );
    await tester.tap(find.text(r'$5'));
    await tester.pumpAndSettle();
    expect(find.text(r'BEST ORDER UNDER $5 FOR PROTEIN'), findsOneWidget);
  });

  testWidgets('one price from the menu board scales the rest', (tester) async {
    final service = _FakeService();
    await _pump(
      tester,
      WalkInScreen(service: service, initialBrandSlug: 'mcdonald_s', locateOnOpen: false, now: () => _noon),
    );

    await tester.tap(find.text('Prices here different? Fix them'));
    await tester.pumpAndSettle();
    await tester.tap(find.byType(DropdownButtonFormField<WalkInItem>));
    await tester.pumpAndSettle();
    await tester.tap(find.textContaining('Egg McMuffin (typical price').last);
    await tester.pumpAndSettle();
    await tester.enterText(find.widgetWithText(TextField, 'What it costs here'), '8.49');
    await tester.tap(find.text('Update prices'));
    await tester.pumpAndSettle();

    // $8.49 for a $6.29 Egg McMuffin is +35% (factorFrom: 1.35).
    expect(find.textContaining('Prices adjusted to this store: +35% vs the typical price'), findsOneWidget);
    expect(service.saved['chain:mcdonald_s']?.factor, 1.35);
  });

  testWidgets('a price that cannot be right is refused', (tester) async {
    await _pump(
      tester,
      WalkInScreen(service: _FakeService(), initialBrandSlug: 'mcdonald_s', locateOnOpen: false, now: () => _noon),
    );
    await tester.tap(find.text('Prices here different? Fix them'));
    await tester.pumpAndSettle();
    await tester.tap(find.byType(DropdownButtonFormField<WalkInItem>));
    await tester.pumpAndSettle();
    await tester.tap(find.textContaining('Egg McMuffin (typical price').last);
    await tester.pumpAndSettle();
    await tester.enterText(find.widgetWithText(TextField, 'What it costs here'), '84.9');
    await tester.tap(find.text('Update prices'));
    await tester.pumpAndSettle();
    expect(find.textContaining('doesn’t look like this item’s price'), findsOneWidget);
  });

  testWidgets('a ZIP code ranks every nearby chain at local prices', (tester) async {
    final service = _FakeService(
      places: const [Place(slug: 'mcdonald_s', name: "McDonald's", address: '1 Main St', distance: 800)],
      index: const PriceIndex(asOf: '2026-12-20', cities: {
        'CA': {'san diego': {'mcdonald_s': 124}},
      }),
    );
    await _pump(tester, WalkInScreen(service: service, locateOnOpen: false, now: () => _noon));

    expect(find.text('Use my location'), findsOneWidget);
    await tester.enterText(find.widgetWithText(TextField, 'Or enter a ZIP code'), '92101');
    await tester.tap(find.text('Find'));
    await tester.pumpAndSettle();

    expect(find.text('Best near San Diego, CA'), findsOneWidget);
    expect(find.textContaining("McDonald's +24%"), findsOneWidget);
    expect(find.textContaining('Source: Drive Thru Index, prices checked Dec 20, 2026'), findsOneWidget);
  });

  testWidgets('an unknown ZIP code says so', (tester) async {
    await _pump(tester, WalkInScreen(service: _FakeService(), locateOnOpen: false, now: () => _noon));
    await tester.enterText(find.widgetWithText(TextField, 'Or enter a ZIP code'), '00000');
    await tester.tap(find.text('Find'));
    await tester.pumpAndSettle();
    expect(find.text('WE COULDN’T FIND ZIP 00000'), findsOneWidget);
  });
}
