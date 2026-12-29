// Runs the shared photo cases (scrapers/tests/fixtures/photo_cases.json)
// through the app's port of the photo rules. The expected values come from
// the site's own code (website/photo.js), so a pass means a menu or receipt
// photo is matched, checked and saved the same way in the app as on the
// site.

import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:food_deals/walk_in/photo_rules.dart';
import 'package:food_deals/walk_in/walk_in_rules.dart';

const _fixtures = '../scrapers/tests/fixtures';

final _doc = jsonDecode(File('$_fixtures/photo_cases.json').readAsStringSync()) as Map;
final _nowMs = _doc['now'] as int;

List<WalkInItem> _menu(Map a) => [
  for (final m in (_doc['menus'] as Map)[a['menu'] ?? 'default'] as List)
    WalkInItem.fromJson(Map<String, dynamic>.from(m as Map)),
];

List<PhotoLine> _lines(Object? v) => [
  for (final l in v as List) PhotoLine.fromJson(Map<String, dynamic>.from(l as Map)),
];

double? _d(Object? v) => v is num ? v.toDouble() : null;

/// matchLines, then the user's "Yes" and "No" taps.
List<PhotoMatch> _tapped(Map a) {
  final ms = matchLines(_lines(a['lines']), _menu(a), (a['brand'] ?? 'mcdonald_s') as String);
  for (final i in (a['confirm'] as List? ?? const [])) {
    ms[i as int].confirm();
  }
  for (final i in (a['reject'] as List? ?? const [])) {
    ms[i as int].reject();
  }
  return ms;
}

ExpectedPrice? _expected(Map a) {
  final f = _d(a['factor']);
  return f == null ? null : (it) => it.regularOrPrice * f;
}

String? _iso(DateTime? t) {
  if (t == null) return null;
  final u = t.toUtc().toIso8601String();
  final dot = u.indexOf('.');
  return dot < 0 ? u.replaceFirst('Z', '.000Z') : '${u.substring(0, dot + 4)}Z';
}

String _day(DateTime t) =>
    '${t.year.toString().padLeft(4, '0')}-${t.month.toString().padLeft(2, '0')}-${t.day.toString().padLeft(2, '0')}';

Place? _place(Object? v) {
  if (v is! Map) return null;
  return Place(slug: 'x', name: 'x', address: v['address'] as String?, distance: null, key: v['key'] as String?);
}

Area? _area(Object? v) => v is Map ? Area(state: v['state'] as String) : null;

final _views = <String, Object? Function(Map a)>{
  'fold': (a) => [for (final t in a['texts'] as List) fold(t)],
  'tokens': (a) => [for (final n in a['names'] as List) matchTokens(n, a['brand'] as String?)],
  'unitPrice': (a) => [for (final l in _lines(a['lines'])) unitPrice(l)],
  'match': (a) => [
    for (final m in _tapped(a)) [m.line.name, m.item?.title, m.method, m.price],
  ],
  'receipt': (a) {
    final r = a['receipt'] as Map;
    final c = receiptCheck(_d(r['subtotal']), _lines(r['items']));
    return c == null ? null : {'ok': c.ok, 'sum': c.sum, 'subtotal': c.subtotal, 'diff': c.diff};
  },
  'priceCheck': (a) => [
    for (final p in a['pairs'] as List) priceCheck(_d((p as List)[0]), _d(p[1])),
  ],
  'photoItems': (a) => [
    for (final i in photoItems(_tapped(a), _expected(a), _nowMs))
      [i.title, i.price, _iso(i.priceObservedAt), i.fromPhoto],
  ],
  'submission': (a) => submission(
    kind: (a['kind'] ?? 'menu') as String,
    brandSlug: (a['brand'] ?? 'mcdonald_s') as String,
    matches: _tapped(a),
    expected: _expected(a),
    place: _place(a['place']),
    area: _area(a['area']),
    observedOn: a['observedOn'] as String?,
    receiptOk: a['receiptOk'] as bool?,
    clientId: a['clientId'] as String?,
  ),
  'storePrices': (a) => [
    for (final i in applyStorePrices(_menu(a), [
      for (final r in a['rows'] as List) StorePrice.fromJson(Map<String, dynamic>.from(r as Map)),
    ]))
      [i.title, i.price, i.storePrice, i.storePrice ? _day(i.priceObservedAt!) : null],
  ],
};

/// JSON equality, numbers compared as numbers (JavaScript prints 3 where
/// Dart has 3.0).
void _expectSame(Object? got, Object? want, String at) {
  if (want is num) {
    expect(got, isA<num>(), reason: at);
    expect((got as num).toDouble(), closeTo(want.toDouble(), 1e-9), reason: at);
  } else if (want is List) {
    expect(got, isA<List>(), reason: '$at (got $got)');
    final g = got as List;
    expect(g.length, want.length, reason: '$at: length (got $g)');
    for (var i = 0; i < want.length; i++) {
      _expectSame(g[i], want[i], '$at[$i]');
    }
  } else if (want is Map) {
    expect(got, isA<Map>(), reason: '$at (got $got)');
    final g = got as Map;
    expect(g.keys.toSet(), want.keys.toSet(), reason: '$at: keys');
    for (final k in want.keys) {
      _expectSame(g[k], want[k], '$at.$k');
    }
  } else {
    expect(got, want, reason: at);
  }
}

void main() {
  group('photo rules agree with the site', () {
    for (final c in (_doc['cases'] as List).cast<Map>()) {
      test(c['name'] as String, () {
        final view = _views[c['view']];
        expect(view, isNotNull, reason: 'no Dart view for ${c['view']}');
        _expectSame(view!(c['args'] as Map), c['expect'], c['view'] as String);
      });
    }
  });

  group('app-only checks', () {
    test('read-photo replies parse, junk lines dropped', () {
      final r = PhotoRead.fromJson({
        'kind': 'receipt',
        'ok': true,
        'date': '2026-12-19',
        'subtotal': 11.37,
        'items': [
          {'name': 'McChicken', 'menu_name': null, 'qty': 2, 'unit_price': 3.79, 'line_total': 7.58},
          'junk',
        ],
      });
      expect(r.isMenu, isFalse);
      expect(r.lines.single.lineTotal, 7.58);
      expect(r.date, '2026-12-19');
      expect(PhotoRead.fromJson({'kind': 'menu', 'ok': false}).ok, isFalse);
    });

    test('accuracy note needs five prices', () {
      expect(PriceAccuracy.fromJson({'n': 4, 'median_error': 0.06})!.note, '');
      expect(PriceAccuracy.fromJson({'n': 12, 'median_error': 0.064})!.note,
          ' Checked against 12 prices people paid: typically within 6%.');
      expect(PriceAccuracy.fromJson({'n': 12, 'median_error': 0.001})!.note, contains('within 1%'));
      expect(PriceAccuracy.fromJson(null), isNull);
    });

    test('item ids come through from get_top_items', () {
      expect(WalkInItem.fromJson({'title': 'x', 'price': 1, 'item_id': 42}).itemId, '42');
    });
  });
}
