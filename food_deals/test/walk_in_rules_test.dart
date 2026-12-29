// Runs the shared walk-in cases (scrapers/tests/fixtures/walk_in_cases.json)
// through the app's port of the rules. The expected values come from the
// site's own code (website/here.js), so a pass means the app and the site
// pick the same store, the same order and the same prices.

import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:food_deals/walk_in/walk_in_rules.dart';

const _fixtures = '../scrapers/tests/fixtures';

Object? _json(String name) => jsonDecode(File('$_fixtures/$name').readAsStringSync());

final _named = <String, Object?>{
  '@mcdonalds': _json('here_mcdonalds_items.json'),
  '@price_index': _json('here_price_index.json'),
};

Object? _resolve(Object? v) => v is String && _named.containsKey(v) ? _named[v] : v;

List<WalkInItem> _items(Object? v) => [
  for (final m in (_resolve(v) as List)) WalkInItem.fromJson(Map<String, dynamic>.from(m as Map)),
];

List<Map<String, dynamic>> _maps(Object? v) => [
  for (final m in (v as List)) Map<String, dynamic>.from(m as Map),
];

Place _place(Map<String, dynamic> m) => Place(
  slug: m['slug'] as String,
  name: (m['name'] ?? m['slug']) as String,
  address: m['address'] as String?,
  distance: (m['distance'] as num).toDouble(),
);

Daypart? _daypart(Object? v) => switch (v) {
  'breakfast' => Daypart.breakfast,
  'main' => Daypart.main,
  _ => null,
};

Area? _area(Object? v) {
  if (v == null) return null;
  final m = v as Map;
  return Area(city: m['city'] as String?, state: m['state'] as String, stateName: m['stateName'] as String?);
}

PriceIndex? _index(Object? v) {
  final r = _resolve(v);
  return r == null ? null : PriceIndex.fromJson(Map<String, dynamic>.from(r as Map));
}

String? _iso(DateTime? t) {
  if (t == null) return null;
  // JavaScript's toISOString: always UTC, always milliseconds.
  final u = t.toUtc().toIso8601String();
  final dot = u.indexOf('.');
  return dot < 0 ? u.replaceFirst('Z', '.000Z') : '${u.substring(0, dot + 4)}Z';
}

/// Each view mirrors make_walk_in_cases.js's VIEWS entry of the same name.
final _views = <String, Object? Function(Map<String, dynamic>, DateTime)>{
  'basket': (a, now) {
    final o = a['opts'] as Map;
    final b = buildBasket(
      _items(a['items']),
      goal: WalkInGoal.fromKey(o['goal'] as String?),
      budget: (o['budget'] as num).toDouble(),
      daypart: _daypart(o['daypart']),
      brandSlug: o['brandSlug'] as String?,
      now: now,
    );
    return {
      'picks': [for (final p in b.picks) [p.item.title, p.price, p.isDeal]],
      'total': b.total,
      'protein': b.protein,
      'calories': b.calories,
      'split': b.split,
    };
  },
  'detect': (a, now) {
    final places = [for (final m in _maps(a['places'])) _place(m)];
    final r = detectPlace(places, (a['accuracy'] as num?)?.toDouble());
    final (kind, list) = switch (r) {
      DetectedHere(:final place) => ('here', [place]),
      DetectedAsk(:final options) => ('ask', options),
      DetectedFar(:final options) => ('far', options),
      DetectedNone() => ('none', <Place>[]),
    };
    return {'kind': kind, 'slugs': [for (final p in list) p.slug]};
  },
  'places': (a, now) {
    final brands = [for (final m in _maps(a['brands'])) WalkInBrand.fromJson(m)];
    return [
      for (final p in placesFromRows(_maps(a['rows']), brands))
        [p.slug, p.distance, p.address, p.key, p.airport],
    ];
  },
  'menuPrice': (a, now) => [for (final p in a['prices'] as List) menuPrice((p as num).toDouble())],
  'factorFrom': (a, now) {
    final item = a['title'] != null
        ? _items(a['items']).firstWhere((i) => i.title == a['title'])
        : WalkInItem.fromJson(Map<String, dynamic>.from(a['item'] as Map));
    return factorFrom(item, a['actual']);
  },
  'adjust': (a, now) {
    final items = _items(a['items']);
    final raw = a['adj'] as Map?;
    PriceAdjust? adj;
    if (raw != null) {
      var factor = (raw['factor'] as num?)?.toDouble();
      if (raw['factorFromTitle'] != null) {
        factor = factorFrom(items.firstWhere((i) => i.title == raw['factorFromTitle']), raw['actual']);
      }
      adj = PriceAdjust(
        factor: factor ?? 1,
        noDeals: raw['noDeals'] == true,
        at: raw['at'] is num ? DateTime.fromMillisecondsSinceEpoch((raw['at'] as num).toInt(), isUtc: true) : null,
      );
    }
    final titles = (a['titles'] as List).cast<String>();
    return [
      for (final i in adjustItems(items, adj))
        if (titles.contains(i.title))
          [i.title, i.price, i.regularPrice, i.priceIsDeal, i.priceEstimated, _iso(i.priceObservedAt)],
    ];
  },
  'areaFromRows': (a, now) {
    final r = areaFromRows(_maps(a['rows']));
    return r == null ? null : {'city': r.city, 'state': r.state, 'stateName': r.stateName};
  },
  'localLevel': (a, now) {
    final r = localLevel(_index(a['index']), a['brand'] as String, _area(a['area']));
    return r == null ? null : {'factor': r.factor, 'where': r.where};
  },
  'rankArea': (a, now) {
    final o = a['opts'] as Map;
    final r = rankArea(
      _items(a['items']),
      goal: WalkInGoal.fromKey(o['goal'] as String?),
      places: [for (final m in _maps(o['places'])) _place(m)],
      index: _index(o['index']),
      area: _area(o['area']),
      daypart: _daypart(o['daypart']),
      limit: o['limit'] as int?,
    );
    final keys = r.levels.keys.toList()..sort();
    return {
      'rows': [for (final x in r.rows) [x.item.title, x.item.price, x.place.distance]],
      'total': r.total,
      'split': r.split,
      'levels': {for (final k in keys) k: r.levels[k]?.factor},
    };
  },
  'stale': (a, now) {
    final items = _items(a['items']);
    final newest = newestPrice(items);
    return {
      'newest': _iso(newest),
      'stale': [for (final it in items) isStale(it, now, newest)],
    };
  },
  'goals': (a, now) {
    final item = WalkInItem.fromJson({...Map<String, dynamic>.from(a['item'] as Map), 'title': 'x', 'price': a['price']});
    final price = (a['price'] as num).toDouble();
    return [for (final g in WalkInGoal.values) [g.key, g.show(item, price)]];
  },
};

/// JSON equality, with numbers compared as numbers (3 == 3.0) to the cent's
/// rounding noise, since JavaScript prints 3 where Dart has 3.0.
void _expectSame(Object? got, Object? want, String at) {
  if (want is num) {
    expect(got, isA<num>(), reason: at);
    expect((got as num).toDouble(), closeTo(want.toDouble(), 1e-9), reason: at);
  } else if (want is List) {
    expect(got, isA<List>(), reason: at);
    final g = got as List;
    expect(g.length, want.length, reason: '$at: length (got $g)');
    for (var i = 0; i < want.length; i++) {
      _expectSame(g[i], want[i], '$at[$i]');
    }
  } else if (want is Map) {
    expect(got, isA<Map>(), reason: at);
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
  final doc = _json('walk_in_cases.json') as Map;
  final now = DateTime.fromMillisecondsSinceEpoch(doc['now'] as int, isUtc: true);

  group('walk-in rules agree with the site', () {
    for (final c in (doc['cases'] as List).cast<Map>()) {
      test(c['name'] as String, () {
        final view = _views[c['view']];
        expect(view, isNotNull, reason: 'no Dart view for ${c['view']}');
        final got = view!(Map<String, dynamic>.from(c['args'] as Map), now);
        _expectSame(got, c['expect'], c['view'] as String);
      });
    }
  });

  group('app-only checks', () {
    test('nearby SQL takes only numbers and brand ids', () {
      final sql = nearbySql(40.42, -86.9, 2000, ['Q38076', "Q1'; DROP TABLE x; --"]);
      expect(sql, contains('(Q38076)'));
      expect(sql, isNot(contains('DROP')));
      expect(sql, contains('ST_DWithin'));
      expect(() => nearbySql(double.nan, -86.9, 2000, ['Q38076']), throwsArgumentError);
    });

    test('breakfast until 10:30', () {
      expect(defaultDaypart(DateTime(2026, 12, 20, 10, 29)), Daypart.breakfast);
      expect(defaultDaypart(DateTime(2026, 12, 20, 10, 30)), Daypart.main);
    });

    test('every site chain is in the app list, with a store id to look up', () {
      final brands = jsonDecode(File('assets/walk_in_brands.json').readAsStringSync()) as List;
      expect(brands, hasLength(greaterThanOrEqualTo(23)));
      for (final b in brands) {
        expect((b['qids'] as List), isNotEmpty, reason: b['slug'] as String);
      }
    });
  });
}
