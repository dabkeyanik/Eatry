import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:food_deals/theme/app_theme.dart';
import 'package:food_deals/walk_in/photo_rules.dart';
import 'package:food_deals/walk_in/walk_in_rules.dart';
import 'package:food_deals/walk_in/walk_in_service.dart';
import 'package:food_deals/walk_in/walk_in_screen.dart';

// McDonald's as get_top_items returned it on 2026-12-20 (the site's
// walk-in fixture, numbered 1-45 as item ids), and that day at noon.
final _mcd = [
  for (final (i, m) in (jsonDecode(
    File('../scrapers/tests/fixtures/here_mcdonalds_items.json').readAsStringSync(),
  ) as List).indexed)
    WalkInItem.fromJson({
      ...Map<String, dynamic>.from(m as Map),
      'brand_slug': 'mcdonald_s',
      'item_id': '${i + 1}',
    }),
];
const _bigMacId = '21';
final _noon = DateTime.utc(2026, 12, 20, 12);

const _brands = [
  WalkInBrand(slug: 'mcdonald_s', name: "McDonald's", urlSlug: 'mcdonalds', qids: ['Q38076']),
  WalkInBrand(slug: 'wendy_s', name: "Wendy's", urlSlug: 'wendys', qids: ['Q550258']),
];

/// No network, no device storage.
class _FakeService extends WalkInService {
  _FakeService({this.places = const [], this.index, this.photo, this.photoError, this.seen = const []});

  final List<Place> places;
  final PriceIndex? index;
  final saved = <String, PriceAdjust?>{};
  List<String>? lastMenus;

  /// What read-photo "returns", or the error it fails with.
  final Map<String, dynamic>? photo;
  final PhotoError? photoError;
  String? readKind;

  /// get_store_prices rows, per store key.
  List<StorePrice> seen;
  final submitted = <Map<String, dynamic>>[];

  @override
  Future<Uint8List?> pickPhoto() async => Uint8List.fromList([0xFF, 0xD8, 0xFF, 0xE0]);

  @override
  Future<PhotoRead> readPhoto({
    required String kind,
    required Uint8List bytes,
    required String brandName,
    required List<String> menuNames,
  }) async {
    readKind = kind;
    if (photoError != null) throw photoError!;
    return PhotoRead.fromJson({...photo!, 'kind': kind});
  }

  @override
  Future<List<StorePrice>> storePrices(Place? place, String brandSlug) async =>
      place?.key == 'node:42' ? seen : const [];

  @override
  Future<PriceAccuracy?> priceAccuracy() async => null;

  @override
  Future<Map<String, dynamic>> submitPrices(Map<String, dynamic> submission) async {
    submitted.add(submission);
    seen = [StorePrice(_bigMacId, 6.99, '2026-12-20')];
    return {'accepted': 1, 'pending': 1, 'skipped': 0};
  }

  @override
  Future<String> clientId() async => 'test-phone';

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

Future<void> _pump(WidgetTester tester, Widget screen, {double height = 1600}) async {
  tester.view.physicalSize = Size(430, height);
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

  // A menu board photo, as read-photo returns it.
  const menuPhoto = {
    'ok': true,
    'items': [
      {'name': 'BIG MAC', 'menu_name': null, 'price': 6.99, 'calories': 590},
      {'name': 'McDbl', 'menu_name': 'McDouble', 'price': 3.69, 'calories': null},
      {'name': 'Filet O Fish', 'menu_name': null, 'price': 56.9, 'calories': null}, // misread
      {'name': 'Spicy Deluxe McCrispy Sandwich', 'menu_name': null, 'price': 6.79, 'calories': null},
      {'name': 'Mango Smoothie', 'menu_name': null, 'price': 3.89, 'calories': 250},
    ],
  };

  // A ZIP search, then the store under the top nearby pick: a known store
  // (node:42) in San Diego, +24%.
  Future<_FakeService> openSanDiegoStore(WidgetTester tester, _FakeService service) async {
    await _pump(tester, WalkInScreen(service: service, locateOnOpen: false, now: () => _noon), height: 3200);
    await tester.enterText(find.widgetWithText(TextField, 'Or enter a ZIP code'), '92101');
    await tester.tap(find.text('Find'));
    await tester.pumpAndSettle();
    await tester.tap(find.textContaining("McDonald's · ").first);
    await tester.pumpAndSettle();
    return service;
  }

  _FakeService sanDiego({Map<String, dynamic>? photo, PhotoError? error, List<StorePrice> seen = const []}) =>
      _FakeService(
        places: const [
          Place(slug: 'mcdonald_s', name: "McDonald's", address: '1 Main St', distance: 800, key: 'node:42'),
        ],
        index: const PriceIndex(asOf: '2026-12-20', cities: {
          'CA': {'san diego': {'mcdonald_s': 124}},
        }),
        photo: photo,
        photoError: error,
        seen: seen,
      );

  testWidgets('a menu photo ranks what it read at the store’s prices', (tester) async {
    final service = _FakeService(photo: menuPhoto);
    await _pump(
      tester,
      WalkInScreen(service: service, initialBrandSlug: 'mcdonald_s', locateOnOpen: false, now: () => _noon),
      height: 3200,
    );
    await tester.tap(find.text('Read the menu board'));
    await tester.pumpAndSettle();

    expect(service.readKind, 'menu');
    expect(find.text('FROM YOUR MENU PHOTO'), findsOneWidget);
    expect(find.text('Ranked at these prices'), findsOneWidget);
    // Big Mac (exact name) and McDouble (the model's menu name), at the
    // photo's prices.
    expect(find.text('Big Mac'), findsOneWidget);
    expect(find.textContaining(r'$6.99 · 25 g · 580 cal · from your photo'), findsOneWidget);
    expect(find.textContaining(r'$3.69 · 22 g'), findsOneWidget);
    // $56.90 for a $5.69 Filet-O-Fish is a misread, not a price.
    expect(find.text(r'Left out, price looks misread: Filet-O-Fish $56.90.'), findsOneWidget);
    expect(find.text('1 more line we don’t have nutrition for'), findsOneWidget);
    // No store id: nothing to save the prices against.
    expect(find.textContaining('To save these prices for other people'), findsOneWidget);

    // A close name waits for a yes.
    expect(find.text('Spicy Deluxe McCrispy'), findsNothing);
    await tester.tap(find.text('Yes'));
    await tester.pumpAndSettle();
    expect(find.text('Spicy Deluxe McCrispy'), findsOneWidget);
  });

  testWidgets('photographed prices are saved for the store, then shown as seen here', (tester) async {
    final service = await openSanDiegoStore(tester, sanDiego(photo: menuPhoto));
    expect(find.textContaining('came from menu and receipt photos'), findsNothing);

    await tester.tap(find.text('Read the menu board'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Save 2 prices for this store'));
    await tester.pumpAndSettle();

    final sub = service.submitted.single;
    expect(sub['place_key'], 'node:42');
    expect(sub['state_code'], 'CA');
    expect(sub['client_id'], 'test-phone');
    expect([for (final l in sub['lines'] as List) [l['menu_item_id'], l['price']]], [
      [21, 6.99],
      [4, 3.69],
    ]);
    expect(find.text('Saved 1 price for this store. 1 more will show once someone else sees the same price.'),
        findsOneWidget);

    await tester.tap(find.text("Back to McDonald's"));
    await tester.pumpAndSettle();
    expect(find.text('1 price here came from menu and receipt photos taken at this store, marked “seen here.”'),
        findsOneWidget);
  });

  testWidgets('a store’s seen prices beat the city estimate', (tester) async {
    // Cheeseburger (item 5): $2.49 typical, about $3.09 at San Diego's
    // level, $2.69 seen at this store.
    await openSanDiegoStore(tester, sanDiego(seen: const [StorePrice('5', 2.69, '2026-12-18')]));
    expect(find.text(r'$2.69 · 15 g · 300 cal · seen here Dec 18'), findsOneWidget);
  });

  testWidgets('a receipt that adds up says so', (tester) async {
    final service = _FakeService(photo: {
      'ok': true,
      'date': '2026-12-19',
      'subtotal': 10.68,
      'items': [
        {'name': 'BIG MAC', 'menu_name': 'Big Mac', 'qty': 1, 'unit_price': 6.99, 'line_total': 6.99},
        {'name': 'MCDOUBLE', 'menu_name': 'McDouble', 'qty': 1, 'unit_price': 3.69, 'line_total': 3.69},
      ],
    });
    await _pump(
      tester,
      WalkInScreen(service: service, initialBrandSlug: 'mcdonald_s', locateOnOpen: false, now: () => _noon),
      height: 3200,
    );
    await tester.tap(find.text('Scan my receipt'));
    await tester.pumpAndSettle();
    expect(service.readKind, 'receipt');
    expect(find.text(r'The lines add up to the $10.68 subtotal, so the prices were read right.'), findsOneWidget);
  });

  testWidgets('a photo that can’t be read points to typing one price', (tester) async {
    await _pump(
      tester,
      WalkInScreen(
        service: _FakeService(
          photoError: const PhotoError('Photo reading is out of free reads for today. Type a price below instead.'),
        ),
        initialBrandSlug: 'mcdonald_s',
        locateOnOpen: false,
        now: () => _noon,
      ),
      height: 3200,
    );
    await tester.tap(find.text('Read the menu board'));
    await tester.pumpAndSettle();
    expect(find.text('Photo reading is out of free reads for today. Type a price below instead.'), findsOneWidget);
    // The fix panel is open without a tap.
    expect(find.text('Update prices'), findsOneWidget);
  });
}
