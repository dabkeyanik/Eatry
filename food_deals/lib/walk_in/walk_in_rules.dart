// The walk-in rules: which restaurant am I in, and what should I order here?
//
// A Dart port of the site's EatryBasket (website/here.js), kept free of
// Flutter and network code like the original. The site and the app are
// checked against the same cases (scrapers/tests/fixtures/
// walk_in_cases.json): the Python suite runs them through here.js, and
// test/walk_in_rules_test.dart runs them through this file, so the two
// can't quietly disagree. Change a rule in both places, then regenerate the
// cases (scrapers/tests/fixtures/make_walk_in_cases.js).

import 'dart:math' as math;

/// Breakfast ends at 10:30 local.
const breakfastEndsMinute = 10 * 60 + 30;

/// A price over this many days older than its chain's newest price didn't
/// come back in the latest update: likely off the menu.
const staleDays = 60;

/// Older than this outright, a price is stale whatever the chain's date.
const maxPriceDays = 365;

/// The most items in one order.
const maxItems = 4;

/// Chains that serve breakfast all day, so the daypart split doesn't apply.
const allDayBreakfast = {'jack_in_the_box'};

const _dayMs = 86400000;

/// JavaScript's Math.round: halves round up, toward +infinity. Dart's
/// round() rounds them away from zero, and differs on a few doubles just
/// under a half, so prices are rounded this way to match the site exactly.
double jsRound(double x) => (x + 0.5).floorToDouble();

double? _num(Object? v) {
  if (v is num) return v.toDouble();
  if (v is String) return double.tryParse(v.trim());
  return null;
}

/// One menu item as get_top_items returns it, with only what the walk-in
/// rules read.
class WalkInItem {
  const WalkInItem({
    required this.title,
    this.brandSlug = '',
    this.category,
    required this.price,
    this.regularPrice,
    this.priceIsDeal = false,
    this.dealId,
    this.dealTitle,
    this.priceObservedAt,
    this.proteinG,
    this.calories,
    this.priceEstimated = false,
    this.storePrice = false,
    this.itemId,
    this.fromPhoto = false,
  });

  factory WalkInItem.fromJson(Map<String, dynamic> j) {
    final deal = j['price_deal'];
    final dealMap = deal is Map ? deal : null;
    return WalkInItem(
      title: (j['title'] ?? '').toString(),
      brandSlug: (j['brand_slug'] ?? '').toString(),
      category: j['category'] as String?,
      price: _num(j['price']) ?? 0,
      regularPrice: _num(j['regular_price']),
      priceIsDeal: j['price_is_deal'] == true,
      dealId: dealMap?['deal_id']?.toString(),
      dealTitle: dealMap?['title']?.toString(),
      priceObservedAt: j['price_observed_at'] == null
          ? null
          : DateTime.tryParse(j['price_observed_at'].toString()),
      proteinG: _num(j['protein_g']),
      calories: _num(j['calories']),
      storePrice: j['store_price'] == true,
      itemId: j['item_id']?.toString(),
    );
  }

  final String title;
  final String brandSlug;
  final String? category;

  /// What it costs now: the deal price when [priceIsDeal].
  final double price;
  final double? regularPrice;
  final bool priceIsDeal;

  /// The deal behind [price], when there is one. A deal prices one item.
  final String? dealId;
  final String? dealTitle;
  final DateTime? priceObservedAt;
  final double? proteinG;
  final double? calories;

  /// A national price scaled to this store: shown with "≈".
  final bool priceEstimated;

  /// Seen at this store (a photo), not a national price.
  final bool storePrice;

  /// get_top_items' item_id: what a photographed price is saved against.
  final String? itemId;

  /// Priced from the user's own photo, just now.
  final bool fromPhoto;

  /// `regular_price || price`, as the site reads it: a missing or zero
  /// regular price falls back to the current one.
  double get regularOrPrice =>
      (regularPrice != null && regularPrice != 0) ? regularPrice! : price;

  bool get isRankable =>
      (proteinG ?? 0) > 0 && (calories ?? 0) > 0 && price > 0;

  WalkInItem copyWith({
    double? price,
    double? regularPrice,
    bool? priceIsDeal,
    String? Function()? dealId,
    String? Function()? dealTitle,
    DateTime? priceObservedAt,
    bool? priceEstimated,
    bool? storePrice,
    bool? fromPhoto,
  }) {
    return WalkInItem(
      title: title,
      brandSlug: brandSlug,
      category: category,
      price: price ?? this.price,
      regularPrice: regularPrice ?? this.regularPrice,
      priceIsDeal: priceIsDeal ?? this.priceIsDeal,
      dealId: dealId == null ? this.dealId : dealId(),
      dealTitle: dealTitle == null ? this.dealTitle : dealTitle(),
      priceObservedAt: priceObservedAt ?? this.priceObservedAt,
      proteinG: proteinG,
      calories: calories,
      priceEstimated: priceEstimated ?? this.priceEstimated,
      storePrice: storePrice ?? this.storePrice,
      itemId: itemId,
      fromPhoto: fromPhoto ?? this.fromPhoto,
    );
  }
}

/// What the order is optimised for. Every [score] is higher-is-better.
enum WalkInGoal {
  protein('Protein'),
  calories('Calories'),
  lean('Lean'),
  leanValue(r'Lean/$');

  const WalkInGoal(this.label);
  final String label;

  /// The site's key for this goal (here.js GOALS), also what's saved.
  String get key => switch (this) {
    WalkInGoal.leanValue => 'leanvalue',
    _ => name,
  };

  static WalkInGoal fromKey(String? key) =>
      values.firstWhere((g) => g.key == key, orElse: () => WalkInGoal.protein);

  double score(WalkInItem it, double price) {
    final p = it.proteinG ?? 0;
    final c = it.calories ?? 0;
    return switch (this) {
      WalkInGoal.protein => p / price,
      WalkInGoal.calories => c / price,
      // Lower calories per gram of protein is leaner; price only gates.
      WalkInGoal.lean => p / c,
      // cal/g x $/g, lower is better, scored as its reciprocal.
      WalkInGoal.leanValue => (p * p) / (c * price),
    };
  }

  String show(WalkInItem it, double price) {
    final p = it.proteinG ?? 0;
    final c = it.calories ?? 0;
    return switch (this) {
      WalkInGoal.protein => '${(p / price).toStringAsFixed(1)} g/\$',
      WalkInGoal.calories => '${jsRound(c / price).toInt()} cal/\$',
      WalkInGoal.lean => '${(c / p).toStringAsFixed(1)} cal/g',
      WalkInGoal.leanValue => ((c / p) * (price / p)).toStringAsFixed(2),
    };
  }
}

enum Daypart { breakfast, main }

int? _ms(DateTime? t) => t?.millisecondsSinceEpoch;

/// The newest price date among one chain's items, or null. Prices seen at
/// one store don't count: they are newer than any source update and would
/// make every national price look stale.
DateTime? newestPrice(Iterable<WalkInItem> items) {
  DateTime? newest;
  for (final it in items) {
    if (it.storePrice) continue;
    final t = it.priceObservedAt;
    if (t != null && (newest == null || t.isAfter(newest))) newest = t;
  }
  return newest;
}

/// Stale: no date, over [maxPriceDays] old, or over [staleDays] older than
/// the chain's newest price ([newest]; omitted, [now]).
bool isStale(WalkInItem item, DateTime now, [DateTime? newest]) {
  final t = _ms(item.priceObservedAt);
  if (t == null) return true;
  final n = now.millisecondsSinceEpoch;
  if ((n - t) / _dayMs > maxPriceDays) return true;
  final ref = _ms(newest) ?? n;
  return (ref - t) / _dayMs > staleDays;
}

bool isBreakfast(WalkInItem item) =>
    (item.category ?? '').toLowerCase() == 'breakfast';

bool hasBreakfastMenu(Iterable<WalkInItem> items, String? brandSlug) {
  if (allDayBreakfast.contains(brandSlug)) return false;
  return items.any(isBreakfast);
}

Daypart defaultDaypart(DateTime localTime) =>
    localTime.hour * 60 + localTime.minute < breakfastEndsMinute
    ? Daypart.breakfast
    : Daypart.main;

bool inDaypart(WalkInItem item, Daypart? daypart, bool splitApplies) {
  if (!splitApplies) return true;
  return daypart == Daypart.breakfast ? isBreakfast(item) : !isBreakfast(item);
}

String? _dealKey(WalkInItem item) => item.priceIsDeal ? item.dealId : null;

/// What [item] costs given the deals already used: a deal price is good for
/// one item, after that it's the regular menu price.
double? _effectivePrice(WalkInItem item, Set<String> usedDeals) {
  final d = _dealKey(item);
  if (d != null && usedDeals.contains(d)) {
    final r = item.regularPrice;
    return (r == null || r == 0) ? null : r;
  }
  return item.price;
}

class BasketPick {
  const BasketPick(this.item, this.price, this.isDeal);
  final WalkInItem item;
  final double price;
  final bool isDeal;
}

class Basket {
  const Basket(this.picks, this.total, this.protein, this.calories, this.split);
  final List<BasketPick> picks;
  final double total;
  final double protein;
  final double calories;

  /// The chain has a separate breakfast menu, so the daypart applies.
  final bool split;
}

/// Greedy best order under [budget]: each deal prices one item (the rest
/// of that deal's items fall back to their regular price), breakfast and
/// the main menu never mix, and stale prices are left out.
Basket buildBasket(
  List<WalkInItem> items, {
  required WalkInGoal goal,
  required double budget,
  required DateTime now,
  Daypart? daypart,
  String? brandSlug,
}) {
  final newest = newestPrice(items);
  final split = hasBreakfastMenu(items, brandSlug);
  final pool = items
      .where(
        (it) =>
            it.isRankable &&
            !isStale(it, now, newest) &&
            inDaypart(it, daypart, split),
      )
      .toList();
  final picked = <BasketPick>[];
  final usedDeals = <String>{};
  var left = budget;

  while (picked.length < maxItems) {
    int? bestIndex;
    double? bestPrice;
    double? bestScore;
    for (var i = 0; i < pool.length; i++) {
      final it = pool[i];
      final price = _effectivePrice(it, usedDeals);
      if (price == null || price == 0 || price > left + 1e-9) continue;
      final s = goal.score(it, price);
      if (bestScore == null || s > bestScore) {
        bestIndex = i;
        bestPrice = price;
        bestScore = s;
      }
    }
    if (bestIndex == null) break;
    final best = pool[bestIndex];
    final d = _dealKey(best);
    picked.add(BasketPick(best, bestPrice!, d != null && !usedDeals.contains(d)));
    if (d != null) usedDeals.add(d);
    left -= bestPrice;
    pool.removeAt(bestIndex);
  }

  final total = picked.fold<double>(0, (s, p) => s + p.price);
  return Basket(
    picked,
    jsRound(total * 100) / 100,
    picked.fold<double>(0, (s, p) => s + (p.item.proteinG ?? 0)),
    picked.fold<double>(0, (s, p) => s + (p.item.calories ?? 0)),
    split,
  );
}

/// The chain list: every chain the site ranks, with the Wikidata IDs that
/// OpenStreetMap tags its stores with (`brand:wikidata`).
class WalkInBrand {
  const WalkInBrand({
    required this.slug,
    required this.name,
    required this.urlSlug,
    required this.qids,
  });

  factory WalkInBrand.fromJson(Map<String, dynamic> j) => WalkInBrand(
    slug: j['slug'] as String,
    name: j['name'] as String,
    urlSlug: (j['url_slug'] ?? j['slug']) as String,
    qids: [for (final q in (j['qids'] as List? ?? const [])) q.toString()],
  );

  final String slug;
  final String name;
  final String urlSlug;
  final List<String> qids;
}

/// The nearest store of one chain.
class Place {
  const Place({
    required this.slug,
    required this.name,
    required this.address,
    required this.distance,
    this.key,
    this.airport,
  });

  final String slug;
  final String name;
  final String? address;

  /// Meters, or null for a store picked from a list far from the user.
  final double? distance;

  /// The OpenStreetMap id (`N:42`): which store, for its price corrections.
  final String? key;

  /// The airport this store is in, if any. Airport stores charge more and
  /// usually skip national deals.
  final String? airport;

  /// The same store without the "you're here" distance and address.
  Place withoutPosition() =>
      Place(slug: slug, name: name, address: null, distance: null, key: key, airport: airport);
}

sealed class Detection {
  const Detection();
}

/// Clearly in this one.
class DetectedHere extends Detection {
  const DetectedHere(this.place);
  final Place place;
}

/// Close to a few, or the location is vague: ask which.
class DetectedAsk extends Detection {
  const DetectedAsk(this.options);
  final List<Place> options;
}

/// Nothing within 250 m: the nearest few.
class DetectedFar extends Detection {
  const DetectedFar(this.options);
  final List<Place> options;
}

class DetectedNone extends Detection {
  const DetectedNone();
}

/// Which chain, if any, the user is standing in. [places] is sorted by
/// distance; [accuracyM] is the location's accuracy radius.
Detection detectPlace(List<Place> places, double? accuracyM) {
  final near = places.where((p) => (p.distance ?? double.infinity) <= 250).toList();
  if (places.isEmpty) return const DetectedNone();
  if (near.isEmpty) return DetectedFar(places.take(5).toList());
  final first = near[0];
  final second = near.length > 1 ? near[1] : null;
  final clear =
      first.distance! <= 120 &&
      (second == null || second.distance! - first.distance! >= 50);
  if (clear && (accuracyM == null || accuracyM <= 150)) {
    return DetectedHere(first);
  }
  return DetectedAsk(near.take(3).toList());
}

final _qidPattern = RegExp(r'^Q[0-9]+$');

/// SQL for Postpass (Geofabrik's read-only SQL API over OpenStreetMap):
/// every store of the tracked chains within [radiusM] of a point, nearest
/// first. Only numbers and Q-ids reach the text: nothing a user typed.
String nearbySql(double lat, double lng, double radiusM, List<String> qids) {
  if (!lat.isFinite || !lng.isFinite || !radiusM.isFinite) {
    throw ArgumentError('bad coordinates');
  }
  final ids = qids.where(_qidPattern.hasMatch).join('|');
  final dLat = radiusM / 111320;
  final dLng = radiusM / (111320 * math.max(math.cos(lat * math.pi / 180), 0.01));
  final here = 'ST_SetSRID(ST_MakePoint($lng, $lat), 4326)::geography';
  return "SELECT osm_type, osm_id, tags->>'brand:wikidata' AS qids, tags->>'name' AS name, "
      "concat_ws(' ', tags->>'addr:housenumber', tags->>'addr:street') AS street, tags->>'addr:city' AS city, "
      'ST_Distance(ST_PointOnSurface(geom)::geography, $here) AS distance_m, '
      "(SELECT a.tags->>'name' FROM postpass_polygon a WHERE a.geom && p.geom "
      "AND a.tags->>'aeroway' = 'aerodrome' AND ST_Intersects(a.geom, ST_PointOnSurface(p.geom)) LIMIT 1) AS airport "
      'FROM postpass_pointpolygon p WHERE geom && ST_MakeEnvelope('
      '${lng - dLng}, ${lat - dLat}, ${lng + dLng}, ${lat + dLat}, 4326) '
      "AND tags->>'amenity' IN ('fast_food', 'restaurant', 'cafe') "
      "AND tags->>'brand:wikidata' ~ '(^|;)\\s*($ids)\\s*(;|\$)' "
      'AND ST_DWithin(ST_PointOnSurface(geom)::geography, $here, $radiusM) '
      'ORDER BY distance_m';
}

/// [list] sorted by [compare], equal elements kept in their original order.
/// (Dart's List.sort isn't guaranteed stable; JavaScript's is.)
List<T> stableSorted<T>(Iterable<T> list, int Function(T a, T b) compare) {
  final indexed = list.toList().asMap().entries.toList()
    ..sort((a, b) {
      final c = compare(a.value, b.value);
      return c != 0 ? c : a.key.compareTo(b.key);
    });
  return [for (final e in indexed) e.value];
}

String? _text(Object? v) => v?.toString();

/// Postpass rows -> one place per chain (its nearest store), nearest first.
/// A "Taco Bell; KFC" combo store counts for both chains.
List<Place> placesFromRows(List<Map<String, dynamic>> rows, List<WalkInBrand> brands) {
  final byQid = <String, WalkInBrand>{};
  for (final b in brands) {
    for (final q in b.qids) {
      byQid[q] = b;
    }
  }
  final best = <String, Place>{};
  for (final row in rows) {
    for (final q in (_text(row['qids']) ?? '').split(';')) {
      final b = byQid[q.trim()];
      if (b == null) continue;
      final d = _num(row['distance_m']) ?? double.nan;
      final existing = best[b.slug];
      if (existing != null && existing.distance! <= d) continue;
      final address = [_text(row['street']), _text(row['city'])]
          .where((x) => x != null && x.trim().isNotEmpty)
          .join(', ');
      final name = _text(row['name']);
      final osmType = _text(row['osm_type']);
      final osmId = row['osm_id'];
      final airport = _text(row['airport']);
      best[b.slug] = Place(
        slug: b.slug,
        name: b.name,
        address: address.isNotEmpty
            ? address
            : (name != null && name.isNotEmpty ? name : b.name),
        distance: d,
        key: (osmType != null && osmType.isNotEmpty && osmId != null)
            ? '$osmType:$osmId'
            : null,
        airport: (airport != null && airport.isNotEmpty) ? airport : null,
      );
    }
  }
  return stableSorted(best.values, (a, b) => a.distance!.compareTo(b.distance!));
}

/// A scaled price as a menu would print it: to the nearest dime, less a
/// cent ($3.32 -> $3.29). It's an estimate either way; this one reads like
/// one, and the screen marks it with "≈".
double menuPrice(double p) =>
    math.max(0.09, jsRound((jsRound(p * 10) / 10 - 0.01) * 100) / 100);

/// How this store's prices differ from the typical ones.
class PriceAdjust {
  const PriceAdjust({
    this.factor = 1,
    this.noDeals = false,
    this.at,
    this.item,
    this.actual,
    this.auto = false,
    this.local,
  });

  factory PriceAdjust.fromJson(Map<String, dynamic> j) => PriceAdjust(
    factor: _num(j['factor']) ?? 1,
    noDeals: j['noDeals'] == true,
    at: j['at'] is num
        ? DateTime.fromMillisecondsSinceEpoch((j['at'] as num).toInt())
        : null,
    item: j['item'] as String?,
    actual: _num(j['actual']),
  );

  Map<String, dynamic> toJson() => {
    'factor': factor,
    'noDeals': noDeals,
    if (at != null) 'at': at!.millisecondsSinceEpoch,
    'item': item,
    'actual': actual,
  };

  /// Every regular price is multiplied by this.
  final double factor;

  /// The store doesn't take national deals.
  final bool noDeals;

  /// When the user checked the store: corrected prices count as current.
  final DateTime? at;

  /// The item and price the user typed, for "from your $8.49 Big Mac".
  final String? item;
  final double? actual;

  /// Not the user's: from the city's price level or the airport rule.
  final bool auto;
  final LocalLevel? local;
}

/// [items] priced for one store: regular prices scaled by [adj]'s factor
/// (as a menu would print them), national deals dropped when it doesn't
/// take them. A kept deal price is not scaled.
List<WalkInItem> adjustItems(List<WalkInItem> items, PriceAdjust? adj) {
  if (adj == null) return items;
  final factor = adj.factor > 0 ? adj.factor : 1.0;
  double scale(double p) => factor == 1 ? p : menuPrice(p * factor);
  return [
    for (final it in items)
      () {
        final regular = it.regularOrPrice;
        final keepDeal = it.priceIsDeal && !adj.noDeals;
        return it.copyWith(
          price: keepDeal ? it.price : scale(regular),
          regularPrice: scale(regular),
          priceEstimated: factor != 1 && !keepDeal,
          priceIsDeal: keepDeal,
          dealId: () => keepDeal ? it.dealId : null,
          dealTitle: () => keepDeal ? it.dealTitle : null,
          priceObservedAt: factor != 1 && adj.at != null ? adj.at : null,
        );
      }(),
  ];
}

/// The factor from one price on the menu board, or null if it isn't a
/// believable price for [item] (under half, or over three times, ours).
double? factorFrom(WalkInItem? item, Object? actualPrice) {
  if (item == null) return null;
  final base = item.regularOrPrice;
  final actual = actualPrice is num
      ? actualPrice.toDouble()
      : double.tryParse('${actualPrice ?? ''}'.trim());
  if (base == 0 || actual == null || !actual.isFinite || actual <= 0) {
    return null;
  }
  final f = actual / base;
  return f >= 0.5 && f <= 3 ? jsRound(f * 1000) / 1000 : null;
}

/// Postpass SQL for "which city and state is this point in": level 4 is
/// the state, 8 a city or town, 5 New York City.
String areaSql(double lat, double lng) {
  if (!lat.isFinite || !lng.isFinite) throw ArgumentError('bad coordinates');
  final pt = 'ST_SetSRID(ST_MakePoint($lng, $lat), 4326)';
  return "SELECT tags->>'admin_level' AS lvl, tags->>'name' AS name, tags->>'ISO3166-2' AS iso "
      "FROM postpass_polygon WHERE geom && $pt AND tags->>'boundary' = 'administrative' "
      "AND tags->>'admin_level' IN ('4', '5', '8') AND ST_Intersects(geom, $pt)";
}

/// Where the user is: city (may be null) and two-letter state.
class Area {
  const Area({this.city, required this.state, this.stateName});
  final String? city;
  final String state;
  final String? stateName;
}

final _usState = RegExp(r'^US-[A-Z]{2}$');

Area? areaFromRows(List<Map<String, dynamic>> rows) {
  String? state, stateName, city, nyc;
  for (final r in rows) {
    final lvl = _text(r['lvl']);
    final name = _text(r['name']);
    final iso = _text(r['iso']) ?? '';
    if (lvl == '4' && _usState.hasMatch(iso)) {
      state = iso.substring(3);
      stateName = name;
    }
    if (lvl == '8' && name != null && name.isNotEmpty) city = name;
    if (lvl == '5' && name != null && name.isNotEmpty) nyc = name;
  }
  return state == null ? null : Area(city: city ?? nyc, state: state, stateName: stateName);
}

/// "City of New York" -> "new york", as website/price_index.py keys cities.
String cityKey(String? name) {
  var key = (name ?? '')
      .toLowerCase()
      .replaceAll('.', '')
      .replaceAll(RegExp(r'\s+'), ' ')
      .trim();
  for (final p in ['city of ', 'town of ', 'village of ']) {
    if (key.startsWith(p)) key = key.substring(p.length);
  }
  return key;
}

/// Drive Thru Index's per-city and per-state price levels for each chain
/// (website/here/price-index.json): 124 means 24% over the typical price.
class PriceIndex {
  const PriceIndex({this.asOf, this.cities = const {}, this.states = const {}});

  factory PriceIndex.fromJson(Map<String, dynamic> j) {
    Map<String, num> levels(Object? m) => {
      for (final e in (m as Map? ?? const {}).entries)
        if (e.value is num) e.key.toString(): e.value as num,
    };
    return PriceIndex(
      asOf: j['as_of'] as String?,
      cities: {
        for (final s in (j['cities'] as Map? ?? const {}).entries)
          s.key.toString(): {
            for (final c in (s.value as Map? ?? const {}).entries)
              c.key.toString(): levels(c.value),
          },
      },
      states: {
        for (final s in (j['states'] as Map? ?? const {}).entries)
          s.key.toString(): levels(s.value),
      },
    );
  }

  final String? asOf;
  final Map<String, Map<String, Map<String, num>>> cities;
  final Map<String, Map<String, num>> states;
}

class LocalLevel {
  const LocalLevel(this.factor, this.where);
  final double factor;

  /// The city, or the state when the city has no level of its own.
  final String where;
}

/// How [brandSlug]'s prices compare here: the city's level, else the
/// state's, else null (national prices).
LocalLevel? localLevel(PriceIndex? index, String brandSlug, Area? area) {
  if (index == null || area == null) return null;
  if (area.city != null) {
    final city = index.cities[area.state]?[cityKey(area.city)];
    final v = city?[brandSlug];
    if (v != null && v != 0) return LocalLevel(v / 100, area.city!);
  }
  final v = index.states[area.state]?[brandSlug];
  if (v != null && v != 0) return LocalLevel(v / 100, area.stateName ?? area.state);
  return null;
}

class AreaRow {
  const AreaRow(this.item, this.place, this.score);
  final WalkInItem item;
  final Place place;
  final double score;
}

class AreaRanking {
  const AreaRanking(this.rows, this.total, this.levels, this.split);
  final List<AreaRow> rows;
  final int total;

  /// Each nearby chain's local level; null where prices are national.
  final Map<String, LocalLevel?> levels;
  final bool split;
}

/// Every item at every chain near the user, ranked together by [goal], each
/// chain's prices scaled by its own local level, exactly as its own screen
/// would show them. Rows point at the nearest store of their chain.
AreaRanking rankArea(
  List<WalkInItem> items, {
  required WalkInGoal goal,
  required List<Place> places,
  PriceIndex? index,
  Area? area,
  Daypart? daypart,
  int? limit,
}) {
  final near = <String, Place>{};
  for (final p in places) {
    final have = near[p.slug];
    if (have == null || p.distance! < have.distance!) near[p.slug] = p;
  }
  final bySlug = <String, List<WalkInItem>>{};
  for (final it in items) {
    if (near.containsKey(it.brandSlug)) {
      (bySlug[it.brandSlug] ??= []).add(it);
    }
  }
  final levels = <String, LocalLevel?>{};
  var split = false;
  final rows = <AreaRow>[];
  for (final entry in bySlug.entries) {
    final slug = entry.key;
    final level = localLevel(index, slug, area);
    levels[slug] = level;
    final menu = adjustItems(
      entry.value,
      level == null ? null : PriceAdjust(factor: level.factor),
    );
    final chainSplit = hasBreakfastMenu(menu, slug);
    split = split || chainSplit;
    for (final it in menu) {
      if (!it.isRankable) continue;
      if (!inDaypart(it, daypart, chainSplit)) continue;
      rows.add(AreaRow(it, near[slug]!, goal.score(it, it.price)));
    }
  }
  final sorted = stableSorted(rows, (a, b) {
    final byScore = b.score.compareTo(a.score);
    if (byScore != 0) return byScore;
    final byDistance = a.place.distance!.compareTo(b.place.distance!);
    if (byDistance != 0) return byDistance;
    return a.item.title.toLowerCase().compareTo(b.item.title.toLowerCase());
  });
  return AreaRanking(
    limit != null ? sorted.take(limit).toList() : sorted,
    sorted.length,
    levels,
    split,
  );
}
