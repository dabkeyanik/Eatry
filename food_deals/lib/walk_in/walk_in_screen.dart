// "I'm at a restaurant": which one am I in, and what should I order?
//
// The app's version of the site's walk-in page (/here/, website/here.js).
// It finds the store from the phone's location (or a ZIP code, or a pick
// from the list), scales prices to the city with Drive Thru Index's local
// levels, and builds the best order under a budget. A photo of the menu
// board or a receipt replaces the estimates with the store's real prices,
// and can save them for the next person. The rules live in
// walk_in_rules.dart and photo_rules.dart, checked against the site's own
// cases; this file only lays them out.

import 'package:flutter/foundation.dart' show Uint8List;
import 'package:flutter/material.dart';
import 'package:geolocator/geolocator.dart';
import 'package:url_launcher/url_launcher.dart';

import '../theme/tokens.dart';
import '../widgets/controls.dart';
import 'photo_rules.dart';
import 'walk_in_rules.dart';
import 'walk_in_service.dart';

const _budgets = [5, 10, 15, 20];
final _dti = Uri.parse('https://drivethruindex.com/');

String _money(double n) => '\$${n.toStringAsFixed(2)}';

/// Feet under 1,000 ft, else miles, as the site shows distances.
String _dist(double m) {
  final ft = m * 3.28084;
  return ft < 1000
      ? '${(jsRound(ft / 10) * 10).toInt()} ft'
      : '${(m / 1609.34).toStringAsFixed(1)} mi';
}

const _months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
String _monthLabel(DateTime? t) {
  if (t == null) return 'an unknown date';
  final u = t.toUtc();
  return '${_months[u.month - 1]} ${u.year}';
}

/// "Dec 18": the day a store price was seen, local.
String _shortDay(DateTime? t) => t == null ? '' : '${_months[t.month - 1]} ${t.day}';

String _dayLabel(DateTime t) {
  final u = t.toUtc();
  return '${_months[u.month - 1]} ${u.day}, ${u.year}';
}

/// "+24%", "-8%" or "the same as".
String _pct(double factor) {
  final p = jsRound((factor - 1) * 100).toInt();
  return p == 0 ? 'same' : '${p > 0 ? '+' : ''}$p%';
}

/// An item's price as shown: "≈" when it's a national price scaled to here.
String _itemPrice(WalkInItem it) =>
    '${it.priceEstimated && !it.storePrice ? '≈' : ''}${_money(it.price)}';

sealed class _View {
  const _View();
}

class _Loading extends _View {
  const _Loading(this.message);
  final String message;
}

class _Picker extends _View {
  const _Picker(this.title, this.note);
  final String title;
  final String note;
}

class _PlaceList extends _View {
  const _PlaceList(this.title, this.kicker, this.places, this.note, {required this.inside});
  final String title;
  final String kicker;
  final List<Place> places;
  final String? note;

  /// The user is plausibly standing in one of these, so picking one keeps
  /// its address and distance for the "You're at" header.
  final bool inside;
}

class _Chain extends _View {
  const _Chain();
}

class _AreaView extends _View {
  const _AreaView();
}

class _PhotoView extends _View {
  const _PhotoView();
}

/// One photo, once read: its lines, our matches (which the user's "Yes"
/// and "No" change), and whether it was saved.
class _Photo {
  _Photo(this.read, this.matches, this.check);
  final PhotoRead read;
  final List<PhotoMatch> matches;
  final ReceiptCheck? check;
  bool sending = false;
  String? sent;
}

/// After a ZIP search: the chains around it, and their menus once loaded.
class _Near {
  _Near(this.zip, this.label, this.places);
  final String zip;
  final String label;
  final List<Place> places;
  List<WalkInItem>? items;
}

class WalkInScreen extends StatefulWidget {
  const WalkInScreen({
    super.key,
    this.service,
    this.initialBrandSlug,
    this.locateOnOpen = true,
    this.now,
  });

  /// Tests pass a fake.
  final WalkInService? service;

  /// Open straight to this chain's screen.
  final String? initialBrandSlug;

  /// Look up the user's location as soon as the screen opens. The screen
  /// is opened by tapping "At a restaurant", so asking right away is
  /// expected.
  final bool locateOnOpen;

  /// The clock, for tests.
  final DateTime Function()? now;

  @override
  State<WalkInScreen> createState() => _WalkInScreenState();
}

class _WalkInScreenState extends State<WalkInScreen> {
  late final WalkInService _service = widget.service ?? WalkInService();

  _View _view = const _Loading('Getting ready…');
  List<WalkInBrand> _brands = const [];
  WalkInGoal _goal = WalkInGoal.protein;
  int _budget = 10;
  String? _zip;
  late Daypart _daypart = defaultDaypart(_now());

  WalkInBrand? _brand;
  Place? _place;
  List<WalkInItem>? _items;
  PriceAdjust? _saved; // the user's own correction for this store
  Area? _area;
  PriceIndex? _index;
  _Near? _near;
  String? _error; // shown above a chain screen after a failed action
  List<StorePrice> _storePrices = const []; // photographed at this store
  PriceAccuracy? _accuracy;
  String? _clientId;
  _Photo? _photo;
  bool _fixOpen = false; // open the fix panel (after a photo fails)

  final _zipController = TextEditingController();
  final _fixPriceController = TextEditingController();
  WalkInItem? _fixItem;
  bool _fixNoDeals = false;
  String? _fixError;

  DateTime _now() => (widget.now ?? DateTime.now)();

  @override
  void initState() {
    super.initState();
    _start();
  }

  @override
  void dispose() {
    _zipController.dispose();
    _fixPriceController.dispose();
    super.dispose();
  }

  Future<void> _start() async {
    final results = await Future.wait([_service.brands(), _service.loadPrefs()]);
    if (!mounted) return;
    final prefs = results[1] as WalkInPrefs;
    setState(() {
      _brands = results[0] as List<WalkInBrand>;
      _goal = prefs.goal;
      _budget = prefs.budget;
      _zip = prefs.zip;
      _zipController.text = prefs.zip ?? '';
    });
    _service.clientId().then((id) => _clientId = id);
    _service.priceAccuracy().then((a) {
      if (mounted && a != null) setState(() => _accuracy = a);
    });
    final wanted = widget.initialBrandSlug;
    final brand = _brands.where((b) => b.slug == wanted || b.urlSlug == wanted).firstOrNull;
    if (brand != null) {
      await _openChain(brand, null);
    } else if (widget.locateOnOpen) {
      await _locate();
    } else {
      _show(const _Picker('Pick a chain', 'Where are you?'));
    }
  }

  void _show(_View view) {
    if (mounted) setState(() => _view = view);
  }

  void _savePrefs() => _service.savePrefs(WalkInPrefs(goal: _goal, budget: _budget, zip: _zip));

  // ── Finding the store ────────────────────────────────────────────────────

  Future<void> _locate() async {
    _show(const _Loading('Finding where you are…'));
    final Position pos;
    try {
      if (!await Geolocator.isLocationServiceEnabled()) {
        return _show(const _Picker('Pick a chain', 'Location is off'));
      }
      var permission = await Geolocator.checkPermission();
      if (permission == LocationPermission.denied) {
        permission = await Geolocator.requestPermission();
      }
      if (permission == LocationPermission.denied ||
          permission == LocationPermission.deniedForever) {
        return _show(const _Picker('Pick a chain', 'Location is off'));
      }
      pos = await Geolocator.getCurrentPosition(
        locationSettings: const LocationSettings(
          accuracy: LocationAccuracy.high,
          timeLimit: Duration(seconds: 8),
        ),
      );
    } catch (_) {
      return _show(const _Picker('Pick a chain', 'Location isn’t available here'));
    }

    _show(const _Loading('Checking what’s around you…'));
    try {
      final got = await Future.wait([
        _service.findNearby(pos.latitude, pos.longitude, 2000),
        _service.findArea(pos.latitude, pos.longitude),
        _service.priceIndex(),
      ]);
      final places = got[0] as List<Place>;
      _area = (got[1] as Area?) ?? _area;
      _index = got[2] as PriceIndex?;
      switch (detectPlace(places, pos.accuracy)) {
        case DetectedHere(:final place):
          await _openChain(_brandFor(place.slug), place);
        case DetectedAsk(:final options):
          _show(_PlaceList(
            options.length > 1 ? '${options.length} places nearby' : 'Is this it?',
            'Which one are you in?',
            options,
            'Your location is fuzzy indoors. Tap the place you’re in.',
            inside: true,
          ));
        case DetectedFar(:final options):
          _show(_PlaceList('Nearest places', 'Nothing right here', options, null, inside: false));
        case DetectedNone():
          _show(const _Picker('Pick a chain', 'We don’t have locations near you yet'));
      }
    } catch (_) {
      _show(const _Picker('Pick a chain', 'Couldn’t check nearby places'));
    }
  }

  WalkInBrand _brandFor(String slug) => _brands.firstWhere((b) => b.slug == slug);

  Future<void> _searchZip(String raw) async {
    final zip = raw.trim();
    if (!RegExp(r'^[0-9]{5}$').hasMatch(zip)) {
      return _show(const _Picker('Pick a chain', 'A ZIP code is 5 digits'));
    }
    _show(_Loading('Looking around $zip…'));
    try {
      final where = await _service.geocodeZip(zip);
      if (where == null) return _show(_Picker('Pick a chain', 'We couldn’t find ZIP $zip'));
      _zip = zip;
      _savePrefs();
      if (where.area != null) _area = where.area;
      final places = await _service.findNearby(where.lat, where.lng, 5000);
      if (places.isEmpty) {
        return _show(_Picker('Pick a chain', 'No chains we track within 3 miles of $zip'));
      }
      _near = _Near(zip, where.label, places);
      await _openArea();
    } catch (_) {
      _show(const _Picker('Pick a chain', 'Couldn’t look up that ZIP code'));
    }
  }

  Future<void> _openArea() async {
    final near = _near!;
    if (near.items != null) return _show(const _AreaView());
    _show(_Loading('Ranking every item near ${near.zip}…'));
    try {
      final slugs = {for (final p in near.places) p.slug}.toList();
      final got = await Future.wait([_service.menus(slugs), _service.priceIndex()]);
      near.items = got[0] as List<WalkInItem>;
      _index = (got[1] as PriceIndex?) ?? _index;
      _show(const _AreaView());
    } catch (_) {
      _show(_PlaceList(
        'Near ${near.label}',
        'Chains near ${near.zip}',
        near.places.take(8).toList(),
        'Couldn’t load the menus to rank them together. Pick a chain.',
        inside: false,
      ));
    }
  }

  Future<void> _openChain(WalkInBrand brand, Place? place) async {
    _brand = brand;
    _place = place;
    _items = null;
    _error = null;
    _fixItem = null;
    _fixError = null;
    _fixOpen = false;
    _photo = null;
    _storePrices = const [];
    _show(_Loading('Ranking the ${brand.name} menu…'));
    try {
      final got = await Future.wait([
        _service.menus([brand.slug]),
        _service.loadAdjust(WalkInService.adjustKey(brand.slug, place)),
        _service.storePrices(place, brand.slug),
        if (_area != null) _service.priceIndex(),
      ]);
      _items = got[0] as List<WalkInItem>;
      _saved = got[1] as PriceAdjust?;
      _storePrices = got[2] as List<StorePrice>;
      if (got.length > 3) _index = (got[3] as PriceIndex?) ?? _index;
      _fixNoDeals = _saved?.noDeals ?? false;
      _fixPriceController.text = _saved?.actual?.toString() ?? '';
      _show(const _Chain());
    } catch (_) {
      _show(const _Picker('Couldn’t load that menu', 'No connection'));
    }
  }

  /// How this store's prices differ: the user's own correction first, else
  /// the city's level, with deals off at airport stores.
  PriceAdjust? _currentAdjust() {
    if (_saved != null) return _saved;
    final local = localLevel(_index, _brand!.slug, _area);
    final airport = _place?.airport;
    if (local == null && airport == null) return null;
    return PriceAdjust(factor: local?.factor ?? 1, noDeals: airport != null, auto: true, local: local);
  }

  Future<void> _applyFix() async {
    final item = _fixItem;
    final typed = _fixPriceController.text.replaceAll(RegExp(r'[\$\s]'), '');
    if (item == null && typed.isNotEmpty) {
      return setState(() => _fixError = 'Pick the item whose price you typed.');
    }
    final factor = typed.isEmpty ? 1.0 : factorFrom(item, typed);
    if (factor == null) {
      return setState(() => _fixError = 'That doesn’t look like this item’s price. Check the number and try again.');
    }
    final adj = PriceAdjust(
      factor: factor,
      noDeals: _fixNoDeals,
      item: typed.isEmpty ? null : item!.title,
      actual: typed.isEmpty ? null : double.parse(typed),
      at: _now(),
    );
    await _service.saveAdjust(WalkInService.adjustKey(_brand!.slug, _place), adj);
    setState(() {
      _saved = adj;
      _fixError = null;
    });
  }

  Future<void> _resetFix() async {
    await _service.saveAdjust(WalkInService.adjustKey(_brand!.slug, _place), null);
    setState(() {
      _saved = null;
      _fixPriceController.clear();
      _fixNoDeals = false;
      _fixItem = null;
    });
  }

  // ── Layout ───────────────────────────────────────────────────────────────

  @override
  Widget build(BuildContext context) {
    final body = switch (_view) {
      _Loading(:final message) => _loading(message),
      _Picker(:final title, :final note) => _picker(title, note),
      final _PlaceList v => _placeList(v),
      _Chain() => _chainScreen(),
      _AreaView() => _areaScreen(),
      _PhotoView() => _photoScreen(),
    };
    return Scaffold(
      backgroundColor: AppColors.lilac,
      appBar: AppBar(
        backgroundColor: AppColors.lilac,
        surfaceTintColor: Colors.transparent,
        title: Text('At a restaurant', style: AppText.subhead),
      ),
      body: SafeArea(
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 640),
            child: body,
          ),
        ),
      ),
    );
  }

  Widget _scroll(List<Widget> children) => ListView(
    padding: const EdgeInsets.fromLTRB(AppSpacing.lg, AppSpacing.sm, AppSpacing.lg, AppSpacing.xxl),
    children: children,
  );

  Widget _loading(String message) => Center(
    child: Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        const CircularProgressIndicator(color: AppColors.coral),
        const SizedBox(height: AppSpacing.lg),
        Text(message, style: AppText.body, textAlign: TextAlign.center),
      ],
    ),
  );

  Widget _head(String kicker, String title, {String? sub, Widget? action}) => Padding(
    padding: const EdgeInsets.only(bottom: AppSpacing.lg),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(kicker.toUpperCase(), style: AppText.micro),
        const SizedBox(height: 4),
        Text(title, style: AppText.heading),
        if (sub != null && sub.isNotEmpty) ...[
          const SizedBox(height: 4),
          Text(sub, style: AppText.caption),
        ],
        if (action != null) action,
      ],
    ),
  );

  Widget _link(String label, VoidCallback onTap) => Align(
    alignment: Alignment.centerLeft,
    child: TextButton(
      onPressed: onTap,
      style: TextButton.styleFrom(padding: EdgeInsets.zero, foregroundColor: AppColors.ink),
      child: Text(label, style: AppText.bodyStrong.copyWith(decoration: TextDecoration.underline)),
    ),
  );

  Widget _note(String text, {bool good = false, Widget? trailing}) => Container(
    margin: const EdgeInsets.only(bottom: AppSpacing.md),
    padding: const EdgeInsets.all(AppSpacing.md),
    decoration: BoxDecoration(
      color: good ? AppColors.greenWash : AppColors.surface,
      borderRadius: AppRadius.blockBorder,
      border: Border.all(color: AppColors.hairline),
    ),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [Text(text, style: AppText.body), if (trailing != null) trailing],
    ),
  );

  Widget _sourceLine(String? asOf) => Padding(
    padding: const EdgeInsets.only(top: 4),
    child: InkWell(
      onTap: () => launchUrl(_dti),
      child: Text(
        'Source: Drive Thru Index${asOf != null ? ', prices checked $asOf' : ''}.',
        style: AppText.caption.copyWith(decoration: TextDecoration.underline),
      ),
    ),
  );

  String? get _indexAsOf {
    final s = _index?.asOf;
    final d = s == null ? null : DateTime.tryParse('${s}T12:00:00Z');
    return d == null ? null : _dayLabel(d);
  }

  Widget _row({
    required String title,
    String? trailing,
    VoidCallback? onTap,
    String? subtitle,
  }) => Padding(
    padding: const EdgeInsets.only(bottom: AppSpacing.sm),
    child: Material(
      color: AppColors.surface,
      borderRadius: AppRadius.blockBorder,
      child: InkWell(
        onTap: onTap,
        borderRadius: AppRadius.blockBorder,
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: AppSpacing.lg, vertical: 14),
          child: Row(
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(title, style: AppText.bodyStrong),
                    if (subtitle != null) Text(subtitle, style: AppText.caption),
                  ],
                ),
              ),
              if (trailing != null) Text(trailing, style: AppText.metric(14, color: AppColors.inkSecondary)),
              if (onTap != null) ...[
                const SizedBox(width: AppSpacing.sm),
                const Icon(Icons.chevron_right, color: AppColors.inkFaint),
              ],
            ],
          ),
        ),
      ),
    ),
  );

  Widget _zipForm() => Padding(
    padding: const EdgeInsets.only(bottom: AppSpacing.lg),
    child: Row(
      children: [
        Expanded(
          child: TextField(
            controller: _zipController,
            keyboardType: TextInputType.number,
            maxLength: 5,
            decoration: const InputDecoration(
              labelText: 'Or enter a ZIP code',
              hintText: '47906',
              counterText: '',
            ),
            onSubmitted: _searchZip,
          ),
        ),
        const SizedBox(width: AppSpacing.md),
        PillButton(label: 'Find', expand: false, onPressed: () => _searchZip(_zipController.text)),
      ],
    ),
  );

  List<Widget> _chainButtons() => [
    for (final b in _brands) _row(title: b.name, onTap: () => _openChain(b, null)),
  ];

  Widget _picker(String title, String note) => _scroll([
    _head(note, title),
    PillButton(label: 'Use my location', icon: Icons.my_location, onPressed: _locate),
    const SizedBox(height: AppSpacing.lg),
    _zipForm(),
    ..._chainButtons(),
  ]);

  Widget _placeList(_PlaceList v) => _scroll([
    _head(v.kicker, v.title),
    for (final p in v.places)
      _row(
        title: p.name,
        trailing: p.distance == null ? null : _dist(p.distance!),
        onTap: () => _openChain(_brandFor(p.slug), v.inside ? p : p.withoutPosition()),
      ),
    if (v.note != null) Text(v.note!, style: AppText.caption),
    _link('Check my location again', _locate),
    ExpansionTile(
      tilePadding: EdgeInsets.zero,
      title: Text('Somewhere else? ZIP code or all chains', style: AppText.bodyStrong),
      children: [_zipForm(), ..._chainButtons()],
    ),
  ]);

  Widget _chips<T>(List<T> values, T selected, String Function(T) label, void Function(T) onTap) => Padding(
    padding: const EdgeInsets.only(bottom: AppSpacing.sm),
    child: Wrap(
      spacing: AppSpacing.sm,
      runSpacing: AppSpacing.sm,
      children: [
        for (final v in values)
          ChoiceChip(
            label: Text(label(v)),
            selected: v == selected,
            onSelected: (_) => onTap(v),
          ),
      ],
    ),
  );

  Widget _goalChips() => _chips(WalkInGoal.values, _goal, (g) => g.label, (g) {
    setState(() => _goal = g);
    _savePrefs();
  });

  Widget _daypartChips() => _chips(
    Daypart.values,
    _daypart,
    (d) => d == Daypart.breakfast ? 'Breakfast' : 'Lunch & dinner',
    (d) => setState(() => _daypart = d),
  );

  Widget _itemRow(WalkInItem it, {String? tag, String? where, VoidCallback? onWhere}) => Padding(
    padding: const EdgeInsets.only(bottom: AppSpacing.sm),
    child: Container(
      padding: const EdgeInsets.symmetric(horizontal: AppSpacing.lg, vertical: 12),
      decoration: const BoxDecoration(color: AppColors.surface, borderRadius: AppRadius.blockBorder),
      child: Row(
        children: [
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(it.title, style: AppText.bodyStrong),
                if (where != null)
                  InkWell(onTap: onWhere, child: Text(where, style: AppText.caption.copyWith(color: AppColors.ink))),
                Text(
                  '${_itemPrice(it)} · ${jsRound(it.proteinG ?? 0).toInt()} g · '
                  '${jsRound(it.calories ?? 0).toInt()} cal${tag != null ? ' · $tag' : ''}',
                  style: AppText.caption,
                ),
              ],
            ),
          ),
          const SizedBox(width: AppSpacing.md),
          Text(_goal.show(it, it.price), style: AppText.metric(15)),
        ],
      ),
    ),
  );

  Widget _chainScreen() {
    final brand = _brand!;
    final now = _now();
    final adj = _currentAdjust();
    // Prices seen at this store beat any adjustment of typical ones.
    final items = applyStorePrices(adjustItems(_items!, adj), _storePrices);
    final seenHere = items.where((it) => it.storePrice).length;
    final newest = newestPrice(items);
    final basket = buildBasket(
      items,
      goal: _goal,
      budget: _budget.toDouble(),
      daypart: _daypart,
      brandSlug: brand.slug,
      now: now,
    );
    final place = _place;
    final atStore = place != null && place.distance != null;

    final children = <Widget>[
      _head(
        atStore ? 'You’re at' : 'Ordering at',
        brand.name,
        sub: place != null && place.distance != null
            ? '${place.address ?? ''} · ${_dist(place.distance!)} away'
            : null,
        action: _near?.items != null
            ? _link('Back to everything near ${_near!.zip}', _openArea)
            : _link('Not here? Change', () => _show(const _Picker('Pick a chain', 'Where are you?'))),
      ),
      if (_error != null) _note(_error!),
      if (place?.airport != null)
        _note(
          'Airport location (${place!.airport}). Airport stores charge more than typical prices and '
          'usually don’t take national deals'
          '${adj != null && !adj.auto && adj.factor != 1 ? '.' : '. Enter one price from the menu board below to correct the rest.'}',
        ),
      if (adj != null && adj.auto && adj.local != null)
        _note(
          'Prices adjusted for ${adj.local!.where}: '
          '${_pct(adj.local!.factor) == 'same' ? 'same as' : '${_pct(adj.local!.factor)} vs'} '
          'the typical price for ${brand.name}.${_accuracy?.note ?? ''}',
          good: true,
          trailing: _sourceLine(_indexAsOf),
        ),
      if (seenHere > 0)
        _note(
          '$seenHere ${seenHere == 1 ? 'price' : 'prices'} here came from menu and receipt photos '
          'taken at this store, marked “seen here.”',
          good: true,
        ),
      if (adj != null && !adj.auto)
        _note(
          'Prices adjusted to this store: '
          '${_pct(adj.factor) == 'same' ? 'same as the typical price' : '${_pct(adj.factor)} vs the typical price'}'
          '${adj.item != null && adj.actual != null ? ', from your ${_money(adj.actual!)} ${adj.item}' : ''}'
          '${adj.noDeals ? '. Deals off.' : '.'}',
          trailing: _link('Reset', _resetFix),
        ),
      _goalChips(),
      _chips(_budgets, _budget, (n) => '\$$n', (n) {
        setState(() => _budget = n);
        _savePrefs();
      }),
      if (basket.split) _daypartChips(),
      const SizedBox(height: AppSpacing.sm),
      _order(basket, items, now, newest, adj),
      const SizedBox(height: AppSpacing.md),
      _photoButtons(),
      const SizedBox(height: AppSpacing.md),
      _fixPanel(adj),
      const SizedBox(height: AppSpacing.md),
      Text('Top ${_goal.label.toLowerCase()} picks here', style: AppText.subhead),
      const SizedBox(height: AppSpacing.sm),
      ..._topPicks(items, basket.split, now, newest),
      const SizedBox(height: AppSpacing.md),
      Text(_footnote(newest, adj), style: AppText.caption),
    ];
    return _scroll(children);
  }

  Widget _order(Basket basket, List<WalkInItem> items, DateTime now, DateTime? newest, PriceAdjust? adj) {
    Widget card(List<Widget> children, {bool empty = false}) => Container(
      padding: const EdgeInsets.all(AppSpacing.lg),
      decoration: BoxDecoration(
        color: empty ? AppColors.surface : AppColors.coral,
        borderRadius: AppRadius.cardBorder,
      ),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: children),
    );
    const onCoral = Color(0xFF0A0A0A);

    if (basket.picks.isNotEmpty) {
      final headline = _goal == WalkInGoal.calories
          ? '${jsRound(basket.calories).toInt()} cal'
          : '${jsRound(basket.protein).toInt()} g protein';
      final estimated = basket.picks.any((p) => p.item.priceEstimated && !p.item.storePrice && !p.isDeal);
      return card([
        Text(
          'BEST ORDER UNDER \$$_budget FOR ${_goal.label.toUpperCase()}',
          style: AppText.micro.copyWith(color: onCoral),
        ),
        const SizedBox(height: 6),
        Text(
          '$headline · ${estimated ? '≈' : ''}${_money(basket.total)}',
          style: AppText.heading.copyWith(color: onCoral),
        ),
        const SizedBox(height: AppSpacing.md),
        for (final p in basket.picks)
          Padding(
            padding: const EdgeInsets.only(bottom: 6),
            child: Row(
              children: [
                Expanded(
                  child: Text(
                    '${p.item.title}${p.isDeal ? '  · deal' : ''}',
                    style: AppText.bodyStrong.copyWith(color: onCoral),
                  ),
                ),
                Text(
                  p.isDeal ? _money(p.price) : _itemPrice(p.item),
                  style: AppText.metric(15, color: onCoral),
                ),
              ],
            ),
          ),
        const SizedBox(height: 6),
        Text(
          '${jsRound(basket.protein).toInt()} g protein · ${jsRound(basket.calories).toInt()} cal · '
          'up to $maxItems items, one of each, ${adj != null && adj.noDeals ? 'no deals' : 'each deal used once'}',
          style: AppText.caption.copyWith(color: onCoral),
        ),
      ]);
    }
    if (!items.any((it) => it.price > 0 && !isStale(it, now, newest))) {
      final last = items.map((it) => it.priceObservedAt).whereType<DateTime>().fold<DateTime?>(
        null,
        (a, b) => a == null || b.isAfter(a) ? b : a,
      );
      return card(empty: true, [
        Text('Prices out of date', style: AppText.subhead),
        const SizedBox(height: 4),
        Text(
          'We last checked ${_brand!.name}’s prices in ${_monthLabel(last)}, so we won’t build an order '
          'from them. The ranking below uses those prices.',
          style: AppText.body,
        ),
      ]);
    }
    return card(empty: true, [
      Text('Nothing fits \$$_budget', style: AppText.subhead),
      const SizedBox(height: 4),
      Text(
        'No item with a current price fits this budget${basket.split ? ' on this menu' : ''}. Try a bigger budget.',
        style: AppText.body,
      ),
    ]);
  }

  List<Widget> _topPicks(List<WalkInItem> items, bool split, DateTime now, DateTime? newest) {
    final ranked = stableSorted(
      items.where((it) => it.isRankable && (!split || ((_daypart == Daypart.breakfast) == isBreakfast(it)))),
      (a, b) => _goal.score(b, b.price).compareTo(_goal.score(a, a.price)),
    ).take(12);
    return [
      for (final it in ranked)
        _itemRow(
          it,
          tag: it.storePrice
              ? 'seen here ${_shortDay(it.priceObservedAt)}'
              : it.priceIsDeal
              ? 'deal'
              : isStale(it, now, newest)
              ? 'price from ${_monthLabel(it.priceObservedAt)}'
              : null,
        ),
    ];
  }

  String _footnote(DateTime? newest, PriceAdjust? adj) {
    final scaled = adj != null && adj.auto && adj.local != null
        ? 'scaled to ${adj.local!.where} prices'
        : adj != null && !adj.auto
        ? 'scaled to the price you entered'
        : null;
    return 'Prices are typical US prices${newest != null ? ' as of ${_dayLabel(newest)}' : ''}'
        '${scaled != null ? ', $scaled' : ''}, plus current deals; your store may differ. '
        'An item priced over two months before the rest of the menu is marked and left out of the best order.';
  }

  Widget _fixPanel(PriceAdjust? adj) {
    final fixable = stableSorted(
      _items!.where((it) => it.price > 0),
      (a, b) => a.title.toLowerCase().compareTo(b.title.toLowerCase()),
    );
    final selected = fixable.where((it) => it.title == (_fixItem?.title ?? adj?.item)).firstOrNull;
    return Container(
      decoration: const BoxDecoration(color: AppColors.surface, borderRadius: AppRadius.blockBorder),
      child: ExpansionTile(
        // A new key reopens the panel when a photo fails and points here.
        key: ValueKey('fix-$_fixOpen'),
        initiallyExpanded: _fixOpen || (_place?.airport != null && (adj == null || adj.auto)),
        title: Text('Prices here different? Fix them', style: AppText.bodyStrong),
        childrenPadding: const EdgeInsets.fromLTRB(AppSpacing.lg, 0, AppSpacing.lg, AppSpacing.lg),
        expandedCrossAxisAlignment: CrossAxisAlignment.start,
        children: [
          DropdownButtonFormField<WalkInItem>(
            initialValue: selected,
            isExpanded: true,
            decoration: const InputDecoration(labelText: 'Pick any item on the menu board'),
            items: [
              for (final it in fixable)
                DropdownMenuItem(
                  value: it,
                  child: Text(
                    '${it.title} (typical price ${_money(it.regularOrPrice)})',
                    overflow: TextOverflow.ellipsis,
                  ),
                ),
            ],
            onChanged: (it) => setState(() => _fixItem = it),
          ),
          const SizedBox(height: AppSpacing.sm),
          TextField(
            controller: _fixPriceController,
            keyboardType: const TextInputType.numberWithOptions(decimal: true),
            decoration: const InputDecoration(labelText: 'What it costs here', hintText: '8.49'),
          ),
          CheckboxListTile(
            contentPadding: EdgeInsets.zero,
            controlAffinity: ListTileControlAffinity.leading,
            value: _fixNoDeals,
            onChanged: (v) => setState(() => _fixNoDeals = v ?? false),
            title: Text('This store doesn’t take national deals', style: AppText.body),
          ),
          if (_fixError != null)
            Padding(
              padding: const EdgeInsets.only(bottom: AppSpacing.sm),
              child: Text(_fixError!, style: AppText.caption.copyWith(color: AppColors.destructive)),
            ),
          PillButton(
            label: 'Update prices',
            expand: false,
            onPressed: () {
              _fixItem ??= selected;
              _applyFix();
            },
          ),
          const SizedBox(height: AppSpacing.sm),
          Text(
            'Every price at this store is scaled by the same amount. Saved on this device only.',
            style: AppText.caption,
          ),
        ],
      ),
    );
  }

  // ── Photos ───────────────────────────────────────────────────────────────

  /// The price we'd have shown for an item here: what a photographed price
  /// is checked against, and what get_price_accuracy compares with.
  double? _expectedPrice(WalkInItem item) => adjustItems([item], _currentAdjust())[0].regularOrPrice;

  Widget _photoButtons() => Container(
    padding: const EdgeInsets.all(AppSpacing.lg),
    decoration: const BoxDecoration(color: AppColors.surface, borderRadius: AppRadius.blockBorder),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text('Prices here look off?', style: AppText.bodyStrong),
        const SizedBox(height: AppSpacing.md),
        Wrap(
          spacing: AppSpacing.sm,
          runSpacing: AppSpacing.sm,
          children: [
            PillButton(
              label: 'Read the menu board',
              icon: Icons.photo_camera_outlined,
              expand: false,
              onPressed: () => _readPhoto('menu'),
            ),
            PillButton(
              label: 'Scan my receipt',
              icon: Icons.receipt_long_outlined,
              variant: PillVariant.tertiary,
              expand: false,
              onPressed: () => _readPhoto('receipt'),
            ),
          ],
        ),
        const SizedBox(height: AppSpacing.sm),
        Text(
          'An AI model reads the photo, then we rank what it found with this store’s real prices. '
          'The photo isn’t kept.',
          style: AppText.caption,
        ),
      ],
    ),
  );

  Future<void> _readPhoto(String kind) async {
    final brand = _brand!;
    final items = _items!;
    Uint8List? bytes;
    try {
      bytes = await _service.pickPhoto();
    } catch (_) {
      _photoFailed('Couldn’t open the camera.');
      return;
    }
    if (bytes == null || !mounted) return; // backed out
    _error = null;
    _show(_Loading(kind == 'menu' ? 'Reading the menu…' : 'Reading the receipt…'));
    try {
      final read = await _service.readPhoto(
        kind: kind,
        bytes: bytes,
        brandName: brand.name,
        menuNames: [for (final it in items) it.title],
      );
      if (!mounted || _brand != brand) return;
      _photo = _Photo(
        read,
        matchLines(read.lines, items, brand.slug),
        read.isMenu ? null : receiptCheck(read.subtotal, read.lines),
      );
      _show(const _PhotoView());
    } on PhotoError catch (e) {
      _photoFailed(e.message);
    } catch (_) {
      _photoFailed('Couldn’t read the photo. Check your signal and try again.');
    }
  }

  /// Back to the chain with the error on top and the fix panel open: one
  /// typed price still scales the whole menu, so the trip isn't wasted.
  void _photoFailed(String message) {
    if (!mounted) return;
    setState(() {
      _error = message.contains('below') ? message : '$message Or type one price from the board below.';
      _fixOpen = true;
      _view = const _Chain();
    });
  }

  Map<String, dynamic>? _submission(_Photo ph) => submission(
    kind: ph.read.kind,
    brandSlug: _brand!.slug,
    matches: ph.matches,
    expected: _expectedPrice,
    place: _place,
    area: _area,
    observedOn: ph.read.date,
    receiptOk: ph.check?.ok,
    clientId: _clientId,
  );

  Future<void> _sendPhoto() async {
    final ph = _photo;
    final sub = ph == null ? null : _submission(ph);
    if (ph == null || sub == null) return;
    setState(() => ph.sending = true);
    try {
      final r = await _service.submitPrices(sub);
      final accepted = (r['accepted'] as num?)?.toInt() ?? 0;
      final pending = (r['pending'] as num?)?.toInt() ?? 0;
      ph.sent = accepted > 0
          ? 'Saved $accepted ${accepted == 1 ? 'price' : 'prices'} for this store.'
                '${pending > 0 ? ' $pending more will show once someone else sees the same price.' : ''}'
          : 'Thanks. These prices will show once someone else sees the same ones.';
      _storePrices = await _service.storePrices(_place, _brand!.slug);
    } catch (_) {
      ph.sent = 'Couldn’t save the prices. Try again later.';
    }
    if (mounted) setState(() => ph.sending = false);
  }

  Widget _photoScreen() {
    final ph = _photo!;
    final brand = _brand!;
    final isMenu = ph.read.isMenu;
    final ranked = stableSorted(
      photoItems(ph.matches, _expectedPrice, _now().millisecondsSinceEpoch).where((it) => it.isRankable),
      (a, b) => _goal.score(b, b.price).compareTo(_goal.score(a, a.price)),
    );

    final fuzzy = <Widget>[];
    final misread = <PhotoMatch>[];
    final unknown = <PhotoMatch>[];
    for (final m in ph.matches) {
      if (m.price == null) continue; // discounts, unreadable prices
      if (m.item != null && m.method == 'fuzzy' && !m.confirmed) {
        fuzzy.add(_confirmRow(m));
      } else if (m.settled && !priceCheck(m.price, _expectedPrice(m.item!))) {
        misread.add(m);
      } else if (m.item == null || m.method == 'ambiguous') {
        unknown.add(m);
      }
    }

    final check = ph.check;
    final sub = _submission(ph);
    final saving = sub == null ? 0 : (sub['lines'] as List).length;
    final Widget? send = ph.sent != null
        ? _note(ph.sent!, good: true)
        : sub != null && _place?.key == null
        ? Text(
            'To save these prices for other people, open this screen with your location on so we know '
            'which store this is.',
            style: AppText.caption,
          )
        : sub != null
        ? Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              PillButton(
                label: 'Save $saving ${saving == 1 ? 'price' : 'prices'} for this store',
                loading: ph.sending,
                onPressed: _sendPhoto,
              ),
              const SizedBox(height: AppSpacing.sm),
              Text(
                'Everyone who opens ${brand.name} here sees them. Saved: item, price and store, nothing else.',
                style: AppText.caption,
              ),
            ],
          )
        : null;

    return _scroll([
      _head(
        isMenu ? 'From your menu photo' : 'From your receipt',
        brand.name,
        action: _link('Back to ${brand.name}', () => _show(const _Chain())),
      ),
      if (!ph.read.ok)
        _note('That doesn’t look like a ${isMenu ? 'menu' : 'receipt'}. Try another photo.')
      else if (check != null && check.ok)
        _note('The lines add up to the ${_money(check.subtotal)} subtotal, so the prices were read right.', good: true)
      else if (check != null)
        _note(
          'The lines add up to ${_money(check.sum)} but the subtotal says ${_money(check.subtotal)}, '
          'so a price may be misread. Check them before saving.',
        ),
      _goalChips(),
      ...fuzzy,
      const SizedBox(height: AppSpacing.sm),
      Text(ranked.isNotEmpty ? 'Ranked at these prices' : 'Nothing we could rank', style: AppText.subhead),
      const SizedBox(height: AppSpacing.sm),
      if (ranked.isEmpty)
        _note('We couldn’t match any priced item in the photo to our menu. Try a closer, straighter photo.')
      else
        for (final it in ranked) _itemRow(it, tag: 'from your photo'),
      if (misread.isNotEmpty)
        Padding(
          padding: const EdgeInsets.only(bottom: AppSpacing.md),
          child: Text(
            'Left out, price looks misread: '
            '${misread.map((m) => '${m.item!.title} ${_money(m.price!)}').join(', ')}.',
            style: AppText.caption,
          ),
        ),
      if (send != null) send,
      if (unknown.isNotEmpty) ...[
        const SizedBox(height: AppSpacing.md),
        Container(
          decoration: const BoxDecoration(color: AppColors.surface, borderRadius: AppRadius.blockBorder),
          child: ExpansionTile(
            title: Text(
              '${unknown.length} more ${unknown.length == 1 ? 'line' : 'lines'} we don’t have nutrition for',
              style: AppText.bodyStrong,
            ),
            childrenPadding: const EdgeInsets.fromLTRB(AppSpacing.lg, 0, AppSpacing.lg, AppSpacing.lg),
            expandedCrossAxisAlignment: CrossAxisAlignment.start,
            children: [
              for (final m in unknown)
                Padding(
                  padding: const EdgeInsets.only(bottom: 4),
                  child: Text(_unknownLine(m), style: AppText.body),
                ),
            ],
          ),
        ),
      ],
    ]);
  }

  /// "Spicy Deluxe · $6.49 · 450 cal · 69 cal/$": calories when the board
  /// prints them, since that's all we know about the line.
  String _unknownLine(PhotoMatch m) {
    final cal = m.line.calories;
    final price = m.price!;
    final extra = cal != null && cal > 0
        ? ' · ${jsRound(cal).toInt()} cal · ${jsRound(cal / price).toInt()} cal/\$'
        : '';
    return '${m.line.name} · ${_money(price)}$extra';
  }

  Widget _confirmRow(PhotoMatch m) => Container(
    margin: const EdgeInsets.only(bottom: AppSpacing.sm),
    padding: const EdgeInsets.fromLTRB(AppSpacing.lg, AppSpacing.sm, AppSpacing.sm, AppSpacing.sm),
    decoration: BoxDecoration(
      color: AppColors.surface,
      borderRadius: AppRadius.blockBorder,
      border: Border.all(color: AppColors.hairline),
    ),
    child: Row(
      children: [
        Expanded(
          child: Text.rich(
            TextSpan(
              style: AppText.body,
              children: [
                const TextSpan(text: 'Is '),
                TextSpan(text: m.line.name, style: AppText.bodyStrong),
                const TextSpan(text: ' our '),
                TextSpan(text: m.item!.title, style: AppText.bodyStrong),
                const TextSpan(text: '?'),
              ],
            ),
          ),
        ),
        TextButton(onPressed: () => setState(m.confirm), child: const Text('Yes')),
        TextButton(onPressed: () => setState(m.reject), child: const Text('No')),
      ],
    ),
  );

  Widget _areaScreen() {
    final near = _near!;
    final now = _now();
    final ranked = rankArea(
      near.items!,
      goal: _goal,
      places: near.places,
      index: _index,
      area: _area,
      daypart: _daypart,
      limit: 25,
    );
    final newestBy = <String, DateTime?>{};
    for (final slug in {for (final it in near.items!) it.brandSlug}) {
      newestBy[slug] = newestPrice(near.items!.where((it) => it.brandSlug == slug));
    }
    final seen = <String>{};
    final chains = [for (final p in near.places) if (seen.add(p.slug)) p];
    final scaled = [
      for (final p in chains)
        if (ranked.levels[p.slug] != null)
          '${p.name} ${_pct(ranked.levels[p.slug]!.factor)}'
              '${ranked.levels[p.slug]!.where == _area?.city ? '' : ' (${ranked.levels[p.slug]!.where})'}',
    ];
    final national = [for (final p in chains) if (ranked.levels[p.slug] == null) p.name];
    final where = _area?.city ?? _area?.stateName ?? 'local';

    return _scroll([
      _head(
        '${chains.length} chains within 3 miles of ${near.zip}',
        'Best near ${near.label}',
        action: _link('Somewhere else? Change', () => _show(const _Picker('Pick a chain', 'Where are you?'))),
      ),
      scaled.isNotEmpty
          ? _note(
              'Prices adjusted to $where levels vs the national typical price: ${scaled.join(', ')}.'
              '${national.isNotEmpty ? ' National prices for ${national.join(', ')}.' : ''}'
              ' City level where it has one, else the state.',
              good: true,
              trailing: _sourceLine(_indexAsOf),
            )
          : _note('Local price levels aren’t available here, so these are typical US prices.'),
      _goalChips(),
      if (ranked.split) _daypartChips(),
      const SizedBox(height: AppSpacing.sm),
      Text('Top ${_goal.label.toLowerCase()} picks nearby', style: AppText.subhead),
      const SizedBox(height: AppSpacing.sm),
      if (ranked.rows.isEmpty) Text('No ranked items at these chains yet.', style: AppText.body),
      for (final r in ranked.rows)
        _itemRow(
          r.item,
          where: '${r.place.name} · ${_dist(r.place.distance!)}',
          onWhere: () => _openChain(_brandFor(r.place.slug), r.place.withoutPosition()),
          tag: r.item.priceIsDeal
              ? 'deal'
              : isStale(r.item, now, newestBy[r.item.brandSlug])
              ? 'price from ${_monthLabel(r.item.priceObservedAt)}'
              : null,
        ),
      Text(
        '${ranked.total} items ranked across every chain we track near here. Distances are from the middle '
        'of the ZIP code. Tap a chain for its best order on a budget.',
        style: AppText.caption,
      ),
      const SizedBox(height: AppSpacing.lg),
      Text('Or order at one chain', style: AppText.subhead),
      const SizedBox(height: AppSpacing.sm),
      for (final p in chains)
        _row(
          title: p.name,
          trailing: _dist(p.distance!),
          onTap: () => _openChain(_brandFor(p.slug), p.withoutPosition()),
        ),
    ]);
  }
}
