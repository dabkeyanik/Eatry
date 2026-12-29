// Everything the walk-in screen fetches or saves, in one place so a test
// can swap it for a fake. The rules themselves are in walk_in_rules.dart.
//
// Same sources as the site's walk-in page (website/here.js):
//   - stores: OpenStreetMap, live, through Geofabrik's Postpass SQL API,
//     falling back to the stores in our own database;
//   - city and state: Postpass too (administrative boundaries);
//   - ZIP codes: zippopotam.us, falling back to Nominatim;
//   - local price levels: the site's /here/price-index.json;
//   - menus: get_top_items, the same RPC the rest of the app ranks with.

import 'dart:async';
import 'dart:convert';

import 'package:flutter/services.dart' show rootBundle;
import 'package:http/http.dart' as http;
import 'package:shared_preferences/shared_preferences.dart';
import 'package:supabase_flutter/supabase_flutter.dart';

import '../services/api_service.dart' show normalizeRpcJsonRow;
import 'walk_in_rules.dart';

/// Where a ZIP code is.
class ZipLocation {
  const ZipLocation(this.lat, this.lng, this.label, this.area);
  final double lat;
  final double lng;
  final String label;
  final Area? area;
}

/// What the user picked last time, so the screen opens the way they left it.
class WalkInPrefs {
  const WalkInPrefs({this.goal = WalkInGoal.protein, this.budget = 10, this.zip});
  final WalkInGoal goal;
  final int budget;
  final String? zip;
}

class WalkInService {
  WalkInService({http.Client? client}) : _http = client ?? http.Client();

  final http.Client _http;

  static const siteUrl = 'https://eatry-web.onrender.com';
  static final _postpass = Uri.parse('https://postpass.geofabrik.de/api/interpreter');

  /// get_top_items' cap on rows per call.
  static const _pageSize = 50;

  List<WalkInBrand>? _brands;
  Future<PriceIndex?>? _index;

  /// Every chain the site ranks (assets/walk_in_brands.json, checked
  /// against the site by scrapers/tests/test_walk_in_cases.py).
  Future<List<WalkInBrand>> brands() async {
    if (_brands != null) return _brands!;
    final raw = jsonDecode(await rootBundle.loadString('assets/walk_in_brands.json')) as List;
    return _brands = [
      for (final b in raw) WalkInBrand.fromJson(Map<String, dynamic>.from(b as Map)),
    ];
  }

  Future<List<Map<String, dynamic>>> _postpassRows(String sql, Duration timeout) async {
    final res = await _http
        .post(_postpass, body: {'data': sql, 'options[geojson]': 'false'})
        .timeout(timeout);
    if (res.statusCode != 200) throw Exception('HTTP ${res.statusCode}');
    final j = jsonDecode(res.body);
    final rows = j is Map ? j['result'] : null;
    if (rows is! List) throw Exception('unexpected response');
    return [for (final r in rows) Map<String, dynamic>.from(r as Map)];
  }

  /// The tracked chains' stores within [radiusM], nearest store per chain,
  /// nearest first. OpenStreetMap first; if that's down, our own database
  /// (fewer chains and areas).
  Future<List<Place>> findNearby(double lat, double lng, double radiusM) async {
    final all = await brands();
    try {
      final qids = [for (final b in all) ...b.qids];
      final rows = await _postpassRows(
        nearbySql(lat, lng, radiusM, qids),
        const Duration(seconds: 10),
      );
      return placesFromRows(rows, all);
    } catch (_) {
      return _dbNearby(all, lat, lng, radiusM);
    }
  }

  Future<List<Place>> _dbNearby(
    List<WalkInBrand> all,
    double lat,
    double lng,
    double radiusM,
  ) async {
    final found = await Future.wait(all.map((b) async {
      try {
        final rows = await _rpc({
          'p_metric': 'protein_per_dollar',
          'p_top_n': 1,
          'p_brand_slugs': [b.slug],
          'p_latitude': lat,
          'p_longitude': lng,
          'p_radius_m': radiusM.round(),
        });
        final loc = rows.isEmpty ? null : rows.first['nearest_location'];
        if (loc is! Map || loc['distance_m'] is! num) return null;
        return Place(
          slug: b.slug,
          name: b.name,
          address: loc['address']?.toString(),
          distance: (loc['distance_m'] as num).toDouble(),
        );
      } catch (_) {
        return null;
      }
    }));
    return stableSorted(
      found.whereType<Place>(),
      (a, b) => a.distance!.compareTo(b.distance!),
    );
  }

  /// The city and state a point is in, or null.
  Future<Area?> findArea(double lat, double lng) async {
    try {
      return areaFromRows(await _postpassRows(areaSql(lat, lng), const Duration(seconds: 10)));
    } catch (_) {
      return null;
    }
  }

  /// A ZIP code's rough center, or null when there's no such ZIP.
  Future<ZipLocation?> geocodeZip(String zip) async {
    try {
      final res = await _http
          .get(Uri.parse('https://api.zippopotam.us/us/$zip'))
          .timeout(const Duration(seconds: 8));
      if (res.statusCode == 404) return null;
      if (res.statusCode != 200) throw Exception('HTTP ${res.statusCode}');
      final places = (jsonDecode(res.body) as Map)['places'] as List?;
      if (places == null || places.isEmpty) return null;
      final p = places.first as Map;
      final city = p['place name']?.toString();
      final st = p['state abbreviation']?.toString();
      return ZipLocation(
        double.parse(p['latitude'].toString()),
        double.parse(p['longitude'].toString()),
        '$city, $st',
        st == null ? null : Area(city: city, state: st, stateName: p['state']?.toString()),
      );
    } catch (_) {
      final res = await _http
          .get(Uri.https('nominatim.openstreetmap.org', '/search', {
            'format': 'json',
            'limit': '1',
            'countrycodes': 'us',
            'postalcode': zip,
          }))
          .timeout(const Duration(seconds: 8));
      final list = jsonDecode(res.body) as List;
      if (list.isEmpty) return null;
      final first = list.first as Map;
      return ZipLocation(
        double.parse(first['lat'].toString()),
        double.parse(first['lon'].toString()),
        zip,
        null,
      );
    }
  }

  /// Drive Thru Index's local price levels, from the site. Null when it
  /// can't be loaded: prices then stay national.
  Future<PriceIndex?> priceIndex() {
    return _index ??= () async {
      try {
        final res = await _http
            .get(Uri.parse('$siteUrl/here/price-index.json'))
            .timeout(const Duration(seconds: 10));
        if (res.statusCode != 200) throw Exception('HTTP ${res.statusCode}');
        return PriceIndex.fromJson(jsonDecode(res.body) as Map<String, dynamic>);
      } catch (_) {
        _index = null; // try again next time
        return null;
      }
    }();
  }

  Future<List<Map<String, dynamic>>> _rpc(Map<String, dynamic> params) async {
    final data = await Supabase.instance.client
        .rpc('get_top_items', params: params)
        .timeout(const Duration(seconds: 12));
    return [
      for (final row in (data as List).whereType<Map<String, dynamic>>())
        normalizeRpcJsonRow(row, expectedKey: 'get_top_items'),
    ];
  }

  /// Every item of [slugs]' menus, a page of 50 at a time.
  Future<List<WalkInItem>> menus(List<String> slugs) async {
    final items = <WalkInItem>[];
    final maxOffset = slugs.length == 1 ? 500 : 2000;
    for (var offset = 0; ; offset += _pageSize) {
      final rows = await _rpc({
        'p_metric': 'protein_per_dollar',
        'p_top_n': _pageSize,
        'p_offset': offset,
        'p_brand_slugs': slugs,
      });
      items.addAll(rows.map(WalkInItem.fromJson));
      if (rows.length < _pageSize || offset >= maxOffset) break;
    }
    return items;
  }

  // ── Saved on this device ─────────────────────────────────────────────────

  static const _prefsKey = 'eatry.here.prefs';
  static const _adjustKey = 'eatry.here.adjust';

  Future<WalkInPrefs> loadPrefs() async {
    try {
      final sp = await SharedPreferences.getInstance();
      final j = jsonDecode(sp.getString(_prefsKey) ?? '{}') as Map;
      final budget = j['budget'];
      return WalkInPrefs(
        goal: WalkInGoal.fromKey(j['goal'] as String?),
        budget: budget is int && const [5, 10, 15, 20].contains(budget) ? budget : 10,
        zip: j['zip'] as String?,
      );
    } catch (_) {
      return const WalkInPrefs();
    }
  }

  Future<void> savePrefs(WalkInPrefs p) async {
    try {
      final sp = await SharedPreferences.getInstance();
      await sp.setString(
        _prefsKey,
        jsonEncode({'goal': p.goal.key, 'budget': p.budget, 'zip': p.zip}),
      );
    } catch (_) {
      // Nowhere to save (private browsing): the screen still works.
    }
  }

  /// A store's price correction: per store when we know which store (its
  /// OpenStreetMap id), else per chain.
  static String adjustKey(String brandSlug, Place? place) =>
      place?.key != null ? 'store:${place!.key}' : 'chain:$brandSlug';

  Future<PriceAdjust?> loadAdjust(String key) async {
    try {
      final sp = await SharedPreferences.getInstance();
      final all = jsonDecode(sp.getString(_adjustKey) ?? '{}') as Map;
      final one = all[key];
      return one is Map ? PriceAdjust.fromJson(Map<String, dynamic>.from(one)) : null;
    } catch (_) {
      return null;
    }
  }

  Future<void> saveAdjust(String key, PriceAdjust? adj) async {
    try {
      final sp = await SharedPreferences.getInstance();
      final all = Map<String, dynamic>.from(jsonDecode(sp.getString(_adjustKey) ?? '{}') as Map);
      if (adj == null) {
        all.remove(key);
      } else {
        all[key] = adj.toJson();
      }
      await sp.setString(_adjustKey, jsonEncode(all));
    } catch (_) {
      // As above: a correction then lasts until the screen closes.
    }
  }
}
