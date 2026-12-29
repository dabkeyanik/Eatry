// Menu-board and receipt photos: what happens once a photo has been read.
//
// The read-photo edge function asks a free vision model for the photo's
// lines ({name, price} per item). Everything after that is here, a Dart
// port of the site's EatryPhoto (website/photo.js): matching lines to our
// menu, checking a receipt adds up, keeping misread prices out, and turning
// the rest into items to rank and prices to save for the store.
//
// Like walk_in_rules.dart, it is checked against cases the site's own code
// produced (scrapers/tests/fixtures/photo_cases.json, written by
// make_photo_cases.js), so a photo is read the same way on both. Change a
// rule in both places, then regenerate the cases.

import 'walk_in_rules.dart';

/// A price this far from what we expect is a misread, not a price.
const minPriceRatio = 0.6;
const maxPriceRatio = 2.0;

/// A name match short of exact must score this (Jaccard on tokens) and
/// beat the next best by [fuzzyMargin]; the user then confirms it.
const fuzzyMin = 0.6;
const fuzzyMargin = 0.15;

/// linker.SUB_BRAND_TOKENS: labels a chain repeats on some names only.
const _subBrand = {
  'mcdonald_s': ['mccafe'],
  'chick_fil_a': ['chick', 'fil', 'a'],
};
const _connectives = ['and', 'the', 'a', 'an', 'of'];

/// ffn._PAGE_NOISE: "5 pc", "with" add nothing a receipt can be held to.
const _noise = ['with', 'piece', 'pieces', 'pc', 'pcs'];
final _sizeRe = RegExp(
  r'\(\s*(?:extra\s+)?(?:small|medium|large|regular|kids?|snack)\b[^)]*\)',
  caseSensitive: false,
);
final _marks = RegExp('[®™©]');
final _combining = RegExp('[\u0300-\u036f]');
final _notWord = RegExp('[^a-z0-9]+');

/// What JavaScript's NFD-then-strip-marks does to the letters menus use.
const _accents = {
  'a': 'àáâãäåāăą',
  'c': 'çćĉċč',
  'd': 'ď',
  'e': 'èéêëēĕėęě',
  'g': 'ğ',
  'i': 'ìíîïĩīĭį',
  'l': 'ĺľ',
  'n': 'ñńņň',
  'o': 'òóôõöōŏő',
  'r': 'ř',
  's': 'śš',
  't': 'ť',
  'u': 'ùúûüũūŭůűų',
  'y': 'ýÿ',
  'z': 'źżž',
};
final Map<String, String> _plain = {
  for (final e in _accents.entries)
    for (final ch in e.value.split('')) ch: e.key,
};

double _round2(double n) => jsRound(n * 100) / 100;

double? _num(Object? v) {
  if (v is num) return v.toDouble();
  if (v is String) return double.tryParse(v.trim());
  return null;
}

String? _str(Object? v) => v is String && v.isNotEmpty ? v : null;

/// Lowercase ASCII words: no marks, accents or punctuation.
String fold(Object? text) {
  var s = (text ?? '').toString().replaceAll(_marks, '').toLowerCase();
  s = s.split('').map((ch) => _plain[ch] ?? ch).join().replaceAll(_combining, '');
  return s.replaceAll(_notWord, ' ').trim();
}

/// linker.token_set: a name's words, without sizes in brackets,
/// connectives and the chain's own sub-brand label.
List<String> tokenSet(Object? name, [List<String> subBrand = const []]) {
  final drop = [..._connectives, ...subBrand];
  final out = <String>[];
  for (final t in fold((name ?? '').toString().replaceAll(_sizeRe, ' ')).split(' ')) {
    if (t.isNotEmpty && !drop.contains(t) && !out.contains(t)) out.add(t);
  }
  return out..sort();
}

String _singular(String t) =>
    t.length > 3 && t.endsWith('s') && !t.endsWith('ss') ? t.substring(0, t.length - 1) : t;

/// What two names are compared on (ffn._tokens): [tokenSet], minus noise
/// words, plurals folded.
List<String> matchTokens(Object? name, String? brandSlug) {
  final out = <String>[];
  for (var t in tokenSet(name, _subBrand[brandSlug] ?? const [])) {
    if (_noise.contains(t)) continue;
    t = _singular(t);
    if (!out.contains(t)) out.add(t);
  }
  return out..sort();
}

double _jaccard(List<String> a, List<String> b) {
  if (a.isEmpty || b.isEmpty) return 0;
  final inter = a.where(b.contains).length;
  return inter / (a.length + b.length - inter);
}

/// One line the model read off a menu board or a receipt.
class PhotoLine {
  const PhotoLine({
    required this.name,
    this.menuName,
    this.price,
    this.calories,
    this.section,
    this.qty,
    this.unitPrice,
    this.lineTotal,
  });

  factory PhotoLine.fromJson(Map<String, dynamic> j) => PhotoLine(
        name: (j['name'] ?? '').toString(),
        menuName: _str(j['menu_name']),
        price: _num(j['price']),
        calories: _num(j['calories']),
        section: _str(j['section']),
        qty: _num(j['qty']),
        unitPrice: _num(j['unit_price']),
        lineTotal: _num(j['line_total']),
      );

  final String name;

  /// The model's pick from our menu names, when it saw one: trusted only
  /// if it really is one of ours.
  final String? menuName;
  final double? price;
  final double? calories;
  final String? section;

  // Receipts only.
  final double? qty;
  final double? unitPrice;
  final double? lineTotal;
}

/// What one unit of a line costs, or null when no price was read.
double? unitPrice(PhotoLine line) {
  final qty = (line.qty ?? 0) > 0 ? line.qty! : 1.0;
  if ((line.unitPrice ?? 0) > 0) return _round2(line.unitPrice!);
  if ((line.price ?? 0) > 0) return _round2(line.price!);
  if ((line.lineTotal ?? 0) > 0) return _round2(line.lineTotal! / qty);
  return null;
}

/// A line and the menu item we think it is. [item] and [method] change
/// when the user answers "Is this our ...?".
class PhotoMatch {
  PhotoMatch(this.line, this.price, this.item, this.method);

  final PhotoLine line;
  final double? price;
  WalkInItem? item;

  /// 'model', 'exact', 'fuzzy' (needs a yes), 'ambiguous', or null.
  String? method;
  bool confirmed = false;

  /// Counts as a match: never ambiguous, and fuzzy only once confirmed.
  bool get settled =>
      item != null && method != 'ambiguous' && (method != 'fuzzy' || confirmed);

  void confirm() => confirmed = true;

  void reject() {
    item = null;
    method = null;
  }
}

/// Match each line to one of [menu] (the chain's get_top_items rows): the
/// model's menu name if it is ours, then the line's own name, exactly or
/// by a clear best overlap.
List<PhotoMatch> matchLines(List<PhotoLine> lines, List<WalkInItem> menu, String? brandSlug) {
  final keyed = [
    for (final it in menu) (item: it, tokens: matchTokens(it.title, brandSlug)),
  ];
  final byTitle = <String, List<WalkInItem>>{};
  for (final it in menu) {
    byTitle.putIfAbsent(fold(it.title), () => []).add(it);
  }
  final byKey = <String, List<WalkInItem>>{};
  for (final k in keyed) {
    byKey.putIfAbsent(k.tokens.join(' '), () => []).add(k.item);
  }

  return [
    for (final line in lines)
      () {
        final price = unitPrice(line);
        final named = line.menuName != null ? byTitle[fold(line.menuName)] : null;
        if (named != null && named.length == 1) return PhotoMatch(line, price, named[0], 'model');

        final tokens = matchTokens(line.name, brandSlug);
        final exact = tokens.isNotEmpty ? byKey[tokens.join(' ')] : null;
        if (exact != null && exact.length == 1) return PhotoMatch(line, price, exact[0], 'exact');
        if (exact != null && exact.length > 1) return PhotoMatch(line, price, null, 'ambiguous');

        final scored = stableSorted(
          [for (final k in keyed) (item: k.item, s: _jaccard(tokens, k.tokens))],
          (a, b) => b.s.compareTo(a.s),
        );
        if (scored.isNotEmpty &&
            scored[0].s >= fuzzyMin &&
            (scored.length < 2 || scored[0].s - scored[1].s >= fuzzyMargin)) {
          return PhotoMatch(line, price, scored[0].item, 'fuzzy');
        }
        return PhotoMatch(line, price, null, null);
      }(),
  ];
}

/// Do a receipt's lines add up to its subtotal?
class ReceiptCheck {
  const ReceiptCheck(this.ok, this.sum, this.subtotal, this.diff);
  final bool ok;
  final double sum;
  final double subtotal;
  final double diff;
}

/// A model that misread a price almost never misreads it into a sum that
/// still matches, so lines adding up means the prices were read right.
/// Null when there's nothing to check.
ReceiptCheck? receiptCheck(double? subtotal, List<PhotoLine> lines) {
  if (!((subtotal ?? 0) > 0) || lines.isEmpty) return null;
  var sum = 0.0;
  for (final l in lines) {
    final qty = (l.qty ?? 0) > 0 ? l.qty! : 1.0;
    // Discounts come back as negative line totals and count here.
    final lt = l.lineTotal;
    sum += (lt != null && lt != 0) ? lt : (unitPrice(l) ?? 0) * qty;
  }
  final diff = _round2(sum - subtotal!);
  return ReceiptCheck(diff.abs() <= 0.05, _round2(sum), _round2(subtotal), diff);
}

/// Is [price] believable for an item we expect to cost [expected] here?
bool priceCheck(double? price, double? expected) {
  if (!((price ?? 0) > 0)) return false;
  if (!((expected ?? 0) > 0)) return true;
  final r = price! / expected!;
  return r >= minPriceRatio && r <= maxPriceRatio;
}

/// The price we'd have shown for an item at this store.
typedef ExpectedPrice = double? Function(WalkInItem item);

/// Items to rank from matched lines: our nutrition at the photo's price,
/// dated [nowMs]. Unbelievable prices and repeats are left out.
List<WalkInItem> photoItems(List<PhotoMatch> matches, ExpectedPrice? expected, int nowMs) {
  final at = DateTime.fromMillisecondsSinceEpoch(nowMs, isUtc: true);
  final seen = <String>{};
  final out = <WalkInItem>[];
  for (final m in matches) {
    final item = m.item;
    if (item == null || m.price == null || (m.method == 'fuzzy' && !m.confirmed)) continue;
    if (!priceCheck(m.price, expected?.call(item))) continue;
    if (item.itemId == null || !seen.add(item.itemId!)) continue;
    out.add(item.copyWith(
      price: m.price,
      regularPrice: m.price,
      priceIsDeal: false,
      dealId: () => null,
      dealTitle: () => null,
      priceObservedAt: at,
      fromPhoto: true,
    ));
  }
  return out;
}

/// What submit_prices takes: matched, believable lines only, or null when
/// there's nothing to save.
Map<String, dynamic>? submission({
  required String kind,
  required String brandSlug,
  required List<PhotoMatch> matches,
  ExpectedPrice? expected,
  Place? place,
  Area? area,
  String? observedOn,
  bool? receiptOk,
  String? clientId,
}) {
  final lines = <Map<String, dynamic>>[];
  for (final m in matches) {
    final item = m.item;
    if (item == null || m.price == null || !m.settled) continue;
    final exp = expected?.call(item);
    if (!priceCheck(m.price, exp)) continue;
    final name = m.line.name;
    lines.add({
      'menu_item_id': num.tryParse(item.itemId ?? ''),
      'raw_name': name.length > 120 ? name.substring(0, 120) : name,
      'price': m.price,
      'predicted_price': (exp ?? 0) > 0 ? _round2(exp!) : null,
    });
  }
  if (lines.isEmpty) return null;
  return {
    'kind': kind,
    'brand_slug': brandSlug,
    'place_key': _str(place?.key),
    'place_name': _str(place?.address),
    // The site doesn't send a store's coordinates either.
    'latitude': null,
    'longitude': null,
    'state_code': _str(area?.state),
    'observed_on': _str(observedOn),
    'receipt_ok': receiptOk,
    'client_id': _str(clientId),
    'lines': lines,
  };
}

/// One price people photographed at a store (get_store_prices).
class StorePrice {
  const StorePrice(this.itemId, this.price, this.observedOn);

  factory StorePrice.fromJson(Map<String, dynamic> j) => StorePrice(
        j['menu_item_id']?.toString(),
        _num(j['price']) ?? 0,
        (j['observed_on'] ?? '').toString(),
      );

  final String? itemId;
  final double price;

  /// YYYY-MM-DD.
  final String observedOn;
}

/// Prices seen at this store replace ours for those items, dated the day
/// they were seen (local noon, so it shows as that day everywhere).
List<WalkInItem> applyStorePrices(List<WalkInItem> items, List<StorePrice> prices) {
  if (prices.isEmpty) return items;
  final by = {for (final p in prices) if (p.itemId != null) p.itemId!: p};
  return [
    for (final it in items)
      () {
        final p = it.itemId != null ? by[it.itemId] : null;
        if (p == null) return it;
        return it.copyWith(
          price: p.price,
          regularPrice: p.price,
          priceIsDeal: false,
          dealId: () => null,
          dealTitle: () => null,
          priceObservedAt: DateTime.tryParse('${p.observedOn}T12:00:00'),
          storePrice: true,
        );
      }(),
  ];
}

/// What read-photo returned for one photo.
class PhotoRead {
  const PhotoRead({
    required this.kind,
    required this.ok,
    required this.lines,
    this.date,
    this.subtotal,
    this.total,
  });

  factory PhotoRead.fromJson(Map<String, dynamic> j) => PhotoRead(
        kind: j['kind'] == 'receipt' ? 'receipt' : 'menu',
        ok: j['ok'] != false,
        lines: [
          for (final l in (j['items'] as List? ?? const []))
            if (l is Map) PhotoLine.fromJson(Map<String, dynamic>.from(l)),
        ],
        date: _str(j['date']),
        subtotal: _num(j['subtotal']),
        total: _num(j['total']),
      );

  /// 'menu' or 'receipt'.
  final String kind;

  /// False when the model says the photo isn't a menu (or receipt).
  final bool ok;
  final List<PhotoLine> lines;

  /// The receipt's date, YYYY-MM-DD.
  final String? date;
  final double? subtotal;
  final double? total;

  bool get isMenu => kind == 'menu';
}

/// How close local estimates have come to prices people paid
/// (get_price_accuracy).
class PriceAccuracy {
  const PriceAccuracy(this.n, this.medianError);

  static PriceAccuracy? fromJson(Object? j) {
    if (j is! Map) return null;
    return PriceAccuracy((_num(j['n']) ?? 0).toInt(), _num(j['median_error']));
  }

  final int n;
  final double? medianError;

  /// " Checked against 12 prices people paid: typically within 6%.", or ''
  /// until there are enough.
  String get note {
    if (n < 5 || medianError == null) return '';
    final pct = jsRound(medianError! * 100).toInt();
    return ' Checked against $n prices people paid: typically within ${pct < 1 ? 1 : pct}%.';
  }
}
