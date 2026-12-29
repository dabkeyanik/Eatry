import 'package:flutter/material.dart';
import 'package:food_deals/routing.dart';
import 'package:food_deals/screens/deal_detail_screen.dart';
import 'package:food_deals/screens/more_hub_screen.dart';
import 'package:food_deals/screens/onboarding_screen.dart';
import 'package:food_deals/screens/saved_feed_screen.dart';
import 'package:food_deals/models/rank_mode.dart';
import 'package:food_deals/services/api_service.dart';
import 'package:food_deals/services/basket_builder.dart';
import 'package:food_deals/theme/tokens.dart';
import 'package:food_deals/widgets/controls.dart';
import 'package:food_deals/widgets/deal_card.dart' show MetricValue;
import 'package:food_deals/widgets/item_card.dart';
import 'package:food_deals/widgets/item_detail_sheet.dart';
import 'package:food_deals/widgets/responsive.dart';
import 'package:food_deals/walk_in/walk_in_screen.dart';
import 'package:food_deals/widgets/states.dart';
import 'package:geolocator/geolocator.dart';
import 'package:supabase_flutter/supabase_flutter.dart';
import 'package:url_launcher/url_launcher.dart';

/// A failed location or item fetch, shown inline rather than a full-page
/// [ErrorState] — the rest of the ranked list is still there and still
/// useful even when a location refresh fails.
class _InlineErrorNote extends StatelessWidget {
  const _InlineErrorNote({required this.message, required this.onRetry});

  final String message;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.fromLTRB(
        AppSpacing.lg,
        AppSpacing.sm,
        AppSpacing.sm,
        AppSpacing.sm,
      ),
      decoration: BoxDecoration(
        color: AppColors.surface,
        borderRadius: AppRadius.blockBorder,
        border: Border.all(color: AppColors.hairline),
      ),
      child: Row(
        children: [
          Expanded(
            child: Text(
              message,
              maxLines: 3,
              overflow: TextOverflow.ellipsis,
              style: AppText.caption,
            ),
          ),
          TextButton(onPressed: onRetry, child: const Text('Retry')),
        ],
      ),
    );
  }
}

class HomeScreen extends StatefulWidget {
  const HomeScreen({
    required this.accessToken,
    this.apiService,
    this.enableLocationLookup = true,
    this.initialTabIndex = 0,
    this.enableMap = true,
    this.initialMetric,
    super.key,
  });

  // Nullable: an anonymous, signed-out visitor reaches HomeScreen directly
  // (see main.dart's `_resolveInitialScreen`) since browsing needs no
  // account. Every call site below coerces to '' — no `ApiService` method
  // actually reads this parameter's content (all of them use the ambient
  // Supabase client session instead), so an empty string is inert for reads
  // and any write path already throws 'Not authenticated' client-side first.
  final String? accessToken;
  final ApiService? apiService;
  final bool enableLocationLookup;
  final int initialTabIndex;
  final bool enableMap;

  /// Override the default sort metric (e.g. from profile setup goal selection).
  final String? initialMetric;

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  late final ApiService _apiService = widget.apiService ?? ApiService();
  // Empty on purpose. A default query runs every deal through
  // rerankDealsForSearch, which drops anything scoring zero — so booting with
  // "burger" showed an empty screen unless the database happened to hold a
  // burger deal. No query means "rank everything", which is what the screen
  // says it is showing.
  final _searchController = TextEditingController();

  // Client-side filters for the ranked item list. `get_top_items` takes
  // p_max_price server-side but not a "has a deal" filter, so all three
  // narrow the already-ranked results rather than the query.
  double? _maxPrice;
  bool _dealsOnlyFilter = false;
  final Set<String> _brandFilter = {};

  // Basket builder: a second mode for the Search tab's hero card, alongside
  // the default ranked-browse view — not a separate tab (the roadmap already
  // consolidated away from a second tab once; see the old Map tab's removal).
  // Budget is required — see `_buildBasketFromBudget` — but the goal and
  // filters below all have safe defaults.
  bool _basketMode = false;
  final _budgetController = TextEditingController();
  BasketGoal _basketGoal = BasketGoal.protein;
  double? _basketMaxItemPrice;
  bool _basketDealsOnlyFilter = false;
  final Set<String> _basketBrandFilter = {};
  bool _isBasketLoading = false;
  String? _basketError;
  BasketResult? _basket;

  int _selectedTab = 0;
  bool _isItemsLoading = false;
  bool _isLocationLoading = false;
  String? _itemsError;
  String? _locationError;
  String _foodQuery = '';
  late String _metric = widget.initialMetric ?? 'lean_protein';
  int _savedFeedRefreshTick = 0;
  List<ItemSummary> _items = [];

  // Availability filter, not a location-specific price — see
  // `ItemNearestLocation`'s doc comment. Null until geolocation succeeds, at
  // which point every subsequent fetch is filtered/annotated by it.
  double? _latitude;
  double? _longitude;
  static const _defaultRadiusMeters = 8000;

  final List<String> _quickSearches = const [
    'burger',
    'chicken',
    'pizza',
    'breakfast',
    'fries',
    'wraps',
  ];

  @override
  void initState() {
    super.initState();
    _selectedTab = widget.initialTabIndex;
    _refreshData();
    if (widget.enableLocationLookup) {
      // Only if the browser or phone already allows it: asking for location
      // the moment the app opens, and showing "permission denied" to anyone
      // who hasn't said yes yet, was the first thing a visitor saw. The
      // location button asks.
      _loadLocationAndNearbyItems(userAsked: false);
    }
  }

  @override
  void dispose() {
    _searchController.dispose();
    _budgetController.dispose();
    super.dispose();
  }

  Future<void> _refreshData() async {
    await _fetchTopItems();
  }

  /// Upgrades the ranking to location-aware once geolocation succeeds. The
  /// unfiltered ranking from [_refreshData] is already on screen by the time
  /// this runs, so a denial or a failure here just means it stays as-is —
  /// there is no separate empty state to fall back to.
  ///
  /// [userAsked] false (on open): use location only if it's already
  /// allowed, and say nothing when it isn't.
  Future<void> _loadLocationAndNearbyItems({bool userAsked = true}) async {
    if (!userAsked) {
      try {
        final permission = await Geolocator.checkPermission();
        if (permission != LocationPermission.always &&
            permission != LocationPermission.whileInUse) {
          return;
        }
      } catch (_) {
        return;
      }
      if (!mounted) return;
    }

    setState(() {
      _isLocationLoading = true;
      _locationError = null;
    });

    try {
      final serviceEnabled = await Geolocator.isLocationServiceEnabled();
      if (!serviceEnabled) {
        throw Exception('Location service is disabled on your device.');
      }

      var permission = await Geolocator.checkPermission();
      if (permission == LocationPermission.denied) {
        permission = await Geolocator.requestPermission();
      }

      if (permission == LocationPermission.denied ||
          permission == LocationPermission.deniedForever) {
        throw Exception('Location permission denied.');
      }

      final position = await Geolocator.getCurrentPosition(
        locationSettings: const LocationSettings(
          accuracy: LocationAccuracy.medium,
        ),
      );

      if (!mounted) {
        return;
      }

      setState(() {
        _latitude = position.latitude;
        _longitude = position.longitude;
      });
      await _fetchTopItems();
    } catch (e) {
      if (!mounted) {
        return;
      }
      if (userAsked) {
        setState(() {
          _locationError = e.toString().replaceFirst('Exception: ', '');
        });
      }
    } finally {
      if (mounted) {
        setState(() {
          _isLocationLoading = false;
        });
      }
    }
  }

  Future<void> _logout() async {
    try {
      await Supabase.instance.client.auth.signOut();
    } catch (_) {
      // If Supabase is not initialized, still return user to onboarding.
    }

    if (!mounted) {
      return;
    }

    Navigator.pushAndRemoveUntil(
      context,
      MaterialPageRoute(builder: (context) => const OnboardingScreen()),
      (route) => false,
    );
  }

  /// Fetches the ranked item list — the whole screen's one source of truth.
  /// Once [_loadLocationAndNearbyItems] has succeeded, every call here is
  /// automatically location-filtered/annotated via `_latitude`/`_longitude`.
  Future<void> _fetchTopItems({
    String? brandSlug,
    String? foodOverride,
    int topN = 20,
  }) async {
    setState(() {
      _isItemsLoading = true;
      _itemsError = null;
    });

    try {
      final effectiveFood = foodOverride ?? _foodQuery;
      final items = await _apiService.getTopItems(
        accessToken: widget.accessToken ?? '',
        food: effectiveFood,
        metric: _metric,
        topN: topN,
        offset: 0,
        brandSlug: brandSlug,
        latitude: _latitude,
        longitude: _longitude,
        radiusMeters: _latitude != null ? _defaultRadiusMeters : null,
      );

      if (!mounted) {
        return;
      }

      setState(() {
        _items = items;
      });
    } catch (e) {
      if (!mounted) {
        return;
      }
      setState(() {
        _itemsError = e.toString().replaceFirst('Exception: ', '');
      });
    } finally {
      if (mounted) {
        setState(() {
          _isItemsLoading = false;
        });
      }
    }
  }

  int get _basketActiveFilterCount =>
      (_basketMaxItemPrice != null ? 1 : 0) +
      (_basketDealsOnlyFilter ? 1 : 0) +
      (_basketBrandFilter.isNotEmpty ? 1 : 0);

  /// Fetches a pool ranked by whichever metric [_basketGoal] maximizes —
  /// independent of whatever [_metric] Browse mode is currently sorting by
  /// — narrows it by the basket filter sheet's brand/deals-only choices,
  /// then greedily assembles it into a basket that fits
  /// [_budgetController]'s value. See `basket_builder.dart` for why the
  /// pick is greedy, not an exact knapsack, and why it never repeats an
  /// item. Budget is required — everything else here already has a safe
  /// default, so it's the only field with a validation failure mode.
  Future<void> _buildBasketFromBudget() async {
    final budget = double.tryParse(_budgetController.text.trim());
    if (budget == null || budget <= 0) {
      setState(() {
        _basketError = 'Enter a budget greater than \$0.';
        _basket = null;
      });
      return;
    }

    setState(() {
      _isBasketLoading = true;
      _basketError = null;
    });

    try {
      final candidates = await _apiService.getTopItems(
        accessToken: widget.accessToken ?? '',
        food: '',
        metric: _basketGoal == BasketGoal.protein ? 'protein' : 'calories',
        topN: 50,
        offset: 0,
        maxPrice: _basketMaxItemPrice,
        latitude: _latitude,
        longitude: _longitude,
        radiusMeters: _latitude != null ? _defaultRadiusMeters : null,
      );

      if (!mounted) {
        return;
      }

      // Brand and deals-only aren't `get_top_items` params (see
      // `_openFilterSheet`'s identical reasoning for Browse mode) — narrowed
      // here, before the solver ever sees the pool.
      final filteredCandidates = candidates.where((item) {
        if (_basketDealsOnlyFilter && item.deal == null) return false;
        if (_basketBrandFilter.isNotEmpty &&
            !_basketBrandFilter.contains(item.brandSlug)) {
          return false;
        }
        return true;
      }).toList();

      final basket = buildBasket(
        filteredCandidates,
        budget: budget,
        goal: _basketGoal,
      );
      setState(() {
        _basket = basket;
        _basketError = basket.isEmpty
            ? 'Nothing matches those filters yet.'
            : null;
      });
    } catch (e) {
      if (!mounted) {
        return;
      }
      setState(() {
        _basketError = e.toString().replaceFirst('Exception: ', '');
      });
    } finally {
      if (mounted) {
        setState(() {
          _isBasketLoading = false;
        });
      }
    }
  }

  /// Mirrors [_openFilterSheet] — same shape (max price / deals-only /
  /// brand chips), kept as its own sheet with its own state rather than
  /// reusing Browse's filters, so switching modes never silently changes
  /// the other one's results.
  Future<void> _openBasketFilterSheet() async {
    final brands = <String, String>{
      for (final item in _items)
        if (item.brandSlug.isNotEmpty) item.brandSlug: item.brandName,
    };

    await showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      builder: (sheetContext) => StatefulBuilder(
        builder: (sheetContext, setSheetState) {
          void update(VoidCallback change) {
            setSheetState(change);
            setState(change);
          }

          return SafeArea(
            child: Padding(
              padding: const EdgeInsets.all(AppSpacing.xl),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      // Expanded: with large text, title and "Clear all"
                      // overflowed a phone-width sheet.
                      Expanded(
                        child: Text(
                          'Basket filters',
                          style: AppText.subhead,
                          overflow: TextOverflow.ellipsis,
                        ),
                      ),
                      if (_basketActiveFilterCount > 0)
                        TextButton(
                          onPressed: () => update(() {
                            _basketMaxItemPrice = null;
                            _basketDealsOnlyFilter = false;
                            _basketBrandFilter.clear();
                          }),
                          child: const Text('Clear all'),
                        ),
                    ],
                  ),
                  const SizedBox(height: AppSpacing.lg),
                  Text('MAX PRICE PER ITEM', style: AppText.micro),
                  const SizedBox(height: AppSpacing.sm),
                  Wrap(
                    spacing: AppSpacing.sm,
                    children: [
                      for (final price in <double?>[null, 3, 5, 10])
                        ChoiceChip(
                          label: Text(
                            price == null
                                ? 'Any'
                                : '≤ \$${price.toStringAsFixed(0)}',
                          ),
                          selected: _basketMaxItemPrice == price,
                          onSelected: (_) =>
                              update(() => _basketMaxItemPrice = price),
                        ),
                    ],
                  ),
                  const SizedBox(height: AppSpacing.lg),
                  SwitchListTile.adaptive(
                    contentPadding: EdgeInsets.zero,
                    value: _basketDealsOnlyFilter,
                    onChanged: (value) =>
                        update(() => _basketDealsOnlyFilter = value),
                    title: Text('Only items with a deal', style: AppText.body),
                    subtitle: Text(
                      'Only consider items that are currently discounted',
                      style: AppText.caption,
                    ),
                  ),
                  if (brands.isNotEmpty) ...[
                    const SizedBox(height: AppSpacing.sm),
                    Text('BRANDS', style: AppText.micro),
                    const SizedBox(height: AppSpacing.sm),
                    ConstrainedBox(
                      constraints: const BoxConstraints(maxHeight: 180),
                      child: SingleChildScrollView(
                        child: Wrap(
                          spacing: AppSpacing.sm,
                          runSpacing: AppSpacing.sm,
                          children: [
                            for (final entry in brands.entries)
                              FilterChip(
                                label: Text(entry.value),
                                selected: _basketBrandFilter.contains(
                                  entry.key,
                                ),
                                onSelected: (selected) => update(() {
                                  if (selected) {
                                    _basketBrandFilter.add(entry.key);
                                  } else {
                                    _basketBrandFilter.remove(entry.key);
                                  }
                                }),
                              ),
                          ],
                        ),
                      ),
                    ),
                  ],
                  const SizedBox(height: AppSpacing.xl),
                  PillButton(
                    label: 'Done',
                    onPressed: () => Navigator.pop(sheetContext),
                  ),
                ],
              ),
            ),
          );
        },
      ),
    );
  }

  Future<void> _submitSearch(String value) async {
    final query = value.trim();
    if (query.isEmpty) {
      return;
    }

    _searchController.text = query;
    setState(() {
      _foodQuery = query;
    });

    await _fetchTopItems();
  }

  void _onSearchSubmitted(String value) {
    _submitSearch(value);
  }

  void _setMetric(String metric) {
    if (_metric == metric) {
      return;
    }
    setState(() {
      _metric = metric;
    });
    _fetchTopItems();
  }

  /// Items passing the client-side filters, in the order the API ranked them.
  List<ItemSummary> _visibleItems() {
    return _items.where((item) {
      if (_maxPrice != null && item.price > _maxPrice!) return false;
      if (_dealsOnlyFilter && item.deal == null) return false;
      if (_brandFilter.isNotEmpty && !_brandFilter.contains(item.brandSlug)) {
        return false;
      }
      return true;
    }).toList();
  }

  /// Opens an item: its deal detail if it has one right now, otherwise a
  /// lightweight nutrition/price sheet (shared with the brand page — see
  /// `widgets/item_detail_sheet.dart`). There is no standalone item detail
  /// screen yet (§2.5) — this is the minimum that does not dead-end a tap on
  /// an item without a deal, and offers a way into that item's brand page
  /// (§2.4).
  Future<void> _openItemDetail(ItemSummary item) async {
    final deal = item.toDealSummary();
    if (deal == null) {
      await showItemDetailSheet(
        context,
        item,
        accessToken: widget.accessToken ?? '',
        apiService: _apiService,
      );
      return;
    }
    await _openDealDetail(deal);
  }

  Future<void> _openDealDetail(DealSummary deal) async {
    await Navigator.push(
      context,
      MaterialPageRoute(
        // Naming the route puts `/deals/<id>` in the browser address bar, so
        // the URL of an open deal is the same link the share sheet hands out.
        settings: RouteSettings(name: dealPath(deal.dealId)),
        builder: (_) => DealDetailScreen(
          deal: deal,
          accessToken: widget.accessToken ?? '',
          metric: _metric,
          apiService: _apiService,
        ),
      ),
    );
    if (mounted) {
      setState(() {
        _savedFeedRefreshTick++;
      });
    }
    await _refreshData();
  }

  int get _activeFilterCount =>
      (_maxPrice != null ? 1 : 0) +
      (_dealsOnlyFilter ? 1 : 0) +
      (_brandFilter.isNotEmpty ? 1 : 0);

  RankMode get _rankMode => RankMode.fromApiMetric(_metric);

  /// Filters the Search tab's item list (Phase 2.2). Deal-only used to be
  /// "hide app-only deals" over `_deals`; now that the ranked unit is an item,
  /// "only items with a deal" is the direct read of the roadmap's "deals
  /// become ... a separate filter" (§2.2).
  Future<void> _openFilterSheet() async {
    // Brands come from what is actually loaded, so the sheet never offers a
    // filter that would empty the list.
    final brands = <String, String>{
      for (final item in _items)
        if (item.brandSlug.isNotEmpty) item.brandSlug: item.brandName,
    };

    await showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      builder: (sheetContext) => StatefulBuilder(
        builder: (sheetContext, setSheetState) {
          void update(VoidCallback change) {
            setSheetState(change);
            setState(change);
          }

          return SafeArea(
            child: Padding(
              padding: const EdgeInsets.all(AppSpacing.xl),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      // Expanded: with large text, title and "Clear all"
                      // overflowed a phone-width sheet.
                      Expanded(
                        child: Text(
                          'Filter',
                          style: AppText.subhead,
                          overflow: TextOverflow.ellipsis,
                        ),
                      ),
                      if (_activeFilterCount > 0)
                        TextButton(
                          onPressed: () => update(() {
                            _maxPrice = null;
                            _dealsOnlyFilter = false;
                            _brandFilter.clear();
                          }),
                          child: const Text('Clear all'),
                        ),
                    ],
                  ),
                  const SizedBox(height: AppSpacing.lg),
                  Text('MAX PRICE', style: AppText.micro),
                  const SizedBox(height: AppSpacing.sm),
                  Wrap(
                    spacing: AppSpacing.sm,
                    children: [
                      for (final price in <double?>[null, 3, 5, 10])
                        ChoiceChip(
                          label: Text(
                            price == null
                                ? 'Any'
                                : '≤ \$${price.toStringAsFixed(0)}',
                          ),
                          selected: _maxPrice == price,
                          onSelected: (_) => update(() => _maxPrice = price),
                        ),
                    ],
                  ),
                  const SizedBox(height: AppSpacing.lg),
                  SwitchListTile.adaptive(
                    contentPadding: EdgeInsets.zero,
                    value: _dealsOnlyFilter,
                    onChanged: (value) =>
                        update(() => _dealsOnlyFilter = value),
                    title: Text('Only items with a deal', style: AppText.body),
                    subtitle: Text(
                      'Hide items that are not currently discounted',
                      style: AppText.caption,
                    ),
                  ),
                  if (brands.isNotEmpty) ...[
                    const SizedBox(height: AppSpacing.sm),
                    Text('BRANDS', style: AppText.micro),
                    const SizedBox(height: AppSpacing.sm),
                    ConstrainedBox(
                      constraints: const BoxConstraints(maxHeight: 180),
                      child: SingleChildScrollView(
                        child: Wrap(
                          spacing: AppSpacing.sm,
                          runSpacing: AppSpacing.sm,
                          children: [
                            for (final entry in brands.entries)
                              FilterChip(
                                label: Text(entry.value),
                                selected: _brandFilter.contains(entry.key),
                                onSelected: (selected) => update(() {
                                  if (selected) {
                                    _brandFilter.add(entry.key);
                                  } else {
                                    _brandFilter.remove(entry.key);
                                  }
                                }),
                              ),
                          ],
                        ),
                      ),
                    ),
                  ],
                  const SizedBox(height: AppSpacing.xl),
                  PillButton(
                    label: 'Show results',
                    onPressed: () => Navigator.pop(sheetContext),
                  ),
                ],
              ),
            ),
          );
        },
      ),
    );
  }

  Widget _buildSearchHomePage() {
    final visible = _visibleItems();
    final gutter = pageGutter(MediaQuery.of(context).size.width);

    return SafeArea(
      child: ListView(
        padding: EdgeInsets.fromLTRB(
          gutter,
          AppSpacing.lg,
          gutter,
          AppSpacing.xl,
        ),
        children: [
          _searchHeader(),
          const SizedBox(height: AppSpacing.md),
          ChipTabs(
            labels: const ['Browse', 'Build a Basket'],
            selectedIndex: _basketMode ? 1 : 0,
            onChanged: (index) =>
                setState(() => _basketMode = index == 1),
          ),
          const SizedBox(height: AppSpacing.md),
          if (_basketMode) ...[
            _basketHeroCard(),
            const SizedBox(height: AppSpacing.lg),
            ..._basketResults(),
          ] else ...[
            _rankingHeroCard(),
            const SizedBox(height: AppSpacing.lg),
            _quickSearchRow(),
            const SizedBox(height: AppSpacing.lg),
            _resultsHeader(visible.length),
            const SizedBox(height: AppSpacing.md),
            ..._itemResults(visible),
          ],
        ],
      ),
    );
  }

  Widget _searchHeader() {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      mainAxisSize: MainAxisSize.min,
      children: [
        const _Wordmark(),
        const SizedBox(height: AppSpacing.md),
        Row(
          children: [
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                mainAxisSize: MainAxisSize.min,
                children: [
                  // No city name: the app has lat/lng but does not
                  // reverse-geocode, and the geocoding packages have poor
                  // browser support.
                  //
                  // Says ITEMS, not DEALS (Phase 2.2): in the live corpus 0 of
                  // 69 ranked items currently carry a deal, so a "Deals Near
                  // You" header over this list would be false almost every
                  // time.
                  Text('📍 TOP ITEMS NEAR YOU', style: AppText.micro),
                  const SizedBox(height: 2),
                  Text('Best Value Today', style: AppText.heading),
                ],
              ),
            ),
            _locationButton(),
            const SizedBox(width: AppSpacing.sm),
            // Doubles as the way into account settings, which is where Log
            // Out is.
            Semantics(
              button: true,
              label: 'Open account and settings',
              child: InkWell(
                onTap: () => setState(() => _selectedTab = 2),
                customBorder: const CircleBorder(),
                child: Container(
                  height: 40,
                  width: 40,
                  decoration: const BoxDecoration(
                    color: AppColors.coral,
                    shape: BoxShape.circle,
                  ),
                  alignment: Alignment.center,
                  child: Icon(Icons.person, size: 20, color: Colors.white),
                ),
              ),
            ),
          ],
        ),
        const SizedBox(height: AppSpacing.md),
        const _WalkInCard(),
        if (_locationError != null) ...[
          const SizedBox(height: AppSpacing.sm),
          _InlineErrorNote(
            message: _locationError!,
            onRetry: () => _loadLocationAndNearbyItems(),
          ),
        ],
      ],
    );
  }

  Widget _locationButton() {
    return Semantics(
      button: true,
      label: _latitude != null ? 'Refresh nearby items' : 'Use my location',
      child: InkWell(
        onTap: _isLocationLoading ? null : () => _loadLocationAndNearbyItems(),
        customBorder: const CircleBorder(),
        child: Container(
          height: 40,
          width: 40,
          decoration: BoxDecoration(
            color: AppColors.surface,
            shape: BoxShape.circle,
            border: Border.all(color: AppColors.hairline),
          ),
          alignment: Alignment.center,
          child: _isLocationLoading
              ? const SizedBox(
                  height: 16,
                  width: 16,
                  child: CircularProgressIndicator(strokeWidth: 2),
                )
              : Icon(
                  _latitude != null
                      ? Icons.my_location
                      : Icons.location_searching,
                  size: 18,
                  color: AppColors.inkSecondary,
                ),
        ),
      ),
    );
  }

  Widget _rankingHeroCard() {
    return Container(
      padding: const EdgeInsets.all(AppSpacing.lg),
      decoration: const BoxDecoration(
        color: AppColors.coral,
        borderRadius: AppRadius.cardBorder,
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        mainAxisSize: MainAxisSize.min,
        children: [
          Container(
            padding: const EdgeInsets.symmetric(horizontal: AppSpacing.lg),
            decoration: BoxDecoration(
              color: Colors.white.withValues(alpha: 0.2),
              borderRadius: AppRadius.blockBorder,
            ),
            child: Row(
              children: [
                Icon(
                  Icons.search,
                  size: 18,
                  color: Colors.white.withValues(alpha: 0.8),
                ),
                const SizedBox(width: AppSpacing.md),
                Expanded(
                  child: TextField(
                    controller: _searchController,
                    onSubmitted: _onSearchSubmitted,
                    textInputAction: TextInputAction.search,
                    style: AppText.body.copyWith(
                      color: Colors.white,
                      fontWeight: FontWeight.w500,
                    ),
                    cursorColor: Colors.white,
                    decoration: InputDecoration(
                      filled: false,
                      border: InputBorder.none,
                      enabledBorder: InputBorder.none,
                      focusedBorder: InputBorder.none,
                      contentPadding: const EdgeInsets.symmetric(vertical: 14),
                      hintText: 'Search restaurants or deals…',
                      hintStyle: AppText.body.copyWith(
                        color: Colors.white.withValues(alpha: 0.65),
                      ),
                    ),
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: AppSpacing.md),
          Text(
            'RANKING MODE',
            style: AppText.micro.copyWith(
              color: Colors.white.withValues(alpha: 0.7),
            ),
          ),
          const SizedBox(height: AppSpacing.sm),
          RankModeSelector(
            selected: _rankMode,
            onChanged: (mode) => _setMetric(mode.apiMetric),
            onDark: true,
          ),
        ],
      ),
    );
  }

  /// The "Build a Basket" hero: a budget instead of a search box, styled to
  /// match [_rankingHeroCard]'s coral card (same white-on-coral input
  /// treatment) since it's a sibling mode of the same hero, not a different
  /// screen.
  Widget _basketHeroCard() {
    return Container(
      padding: const EdgeInsets.all(AppSpacing.lg),
      decoration: const BoxDecoration(
        color: AppColors.coral,
        borderRadius: AppRadius.cardBorder,
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        mainAxisSize: MainAxisSize.min,
        children: [
          Text(
            'BUDGET',
            style: AppText.micro.copyWith(
              color: Colors.white.withValues(alpha: 0.7),
            ),
          ),
          const SizedBox(height: AppSpacing.sm),
          Container(
            padding: const EdgeInsets.symmetric(horizontal: AppSpacing.lg),
            decoration: BoxDecoration(
              color: Colors.white.withValues(alpha: 0.2),
              borderRadius: AppRadius.blockBorder,
            ),
            child: Row(
              children: [
                Text(
                  r'$',
                  style: AppText.body.copyWith(
                    color: Colors.white,
                    fontWeight: FontWeight.w700,
                  ),
                ),
                const SizedBox(width: AppSpacing.sm),
                Expanded(
                  child: TextField(
                    controller: _budgetController,
                    keyboardType: const TextInputType.numberWithOptions(
                      decimal: true,
                    ),
                    onSubmitted: (_) => _buildBasketFromBudget(),
                    style: AppText.body.copyWith(
                      color: Colors.white,
                      fontWeight: FontWeight.w500,
                    ),
                    cursorColor: Colors.white,
                    decoration: InputDecoration(
                      filled: false,
                      border: InputBorder.none,
                      enabledBorder: InputBorder.none,
                      focusedBorder: InputBorder.none,
                      contentPadding: const EdgeInsets.symmetric(vertical: 14),
                      hintText: 'e.g. 12',
                      hintStyle: AppText.body.copyWith(
                        color: Colors.white.withValues(alpha: 0.65),
                      ),
                    ),
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: AppSpacing.md),
          Text(
            'MAXIMIZE',
            style: AppText.micro.copyWith(
              color: Colors.white.withValues(alpha: 0.7),
            ),
          ),
          const SizedBox(height: AppSpacing.sm),
          Wrap(
            spacing: AppSpacing.sm,
            runSpacing: AppSpacing.sm,
            children: [
              for (final goal in BasketGoal.values) _basketGoalChip(goal),
            ],
          ),
          const SizedBox(height: AppSpacing.md),
          Text(
            _basketGoal == BasketGoal.protein
                ? 'The combination of items that gets you the most protein '
                    'for what you spend.'
                : 'The combination of items that gets you the most '
                    'calories for what you spend.',
            style: AppText.caption.copyWith(
              color: Colors.white.withValues(alpha: 0.85),
            ),
          ),
          const SizedBox(height: AppSpacing.md),
          Row(
            children: [
              Expanded(
                child: PillButton(
                  label: 'Build my basket',
                  variant: PillVariant.secondary,
                  loading: _isBasketLoading,
                  onPressed: _buildBasketFromBudget,
                ),
              ),
              const SizedBox(width: AppSpacing.sm),
              _basketFiltersButton(),
            ],
          ),
        ],
      ),
    );
  }

  /// One of [BasketGoal]'s two on-dark chips — the same visual language as
  /// [RankModeSelector]'s `onDark` chips, but for a two-value enum this app
  /// has no shared selector widget for yet (`RankModeSelector` is fixed to
  /// three [RankMode] values with item/deal-specific formatting it doesn't
  /// need here).
  Widget _basketGoalChip(BasketGoal goal) {
    final isSelected = goal == _basketGoal;
    return Material(
      color: isSelected ? Colors.white : Colors.white.withValues(alpha: 0.2),
      borderRadius: AppRadius.pill,
      child: InkWell(
        onTap: () => setState(() => _basketGoal = goal),
        borderRadius: AppRadius.pill,
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
          child: Text(
            goal.label,
            style: AppText.caption.copyWith(
              color: isSelected ? AppColors.coral : Colors.white,
              fontWeight: FontWeight.w700,
            ),
          ),
        ),
      ),
    );
  }

  /// Opens [_openBasketFilterSheet]. A plain icon button rather than an
  /// [ActionChip] like Browse's — this sits on the coral card next to a
  /// full-width [PillButton], not on the neutral page background.
  Widget _basketFiltersButton() {
    final active = _basketActiveFilterCount > 0;
    return Semantics(
      button: true,
      label: active
          ? 'Basket filters, $_basketActiveFilterCount active'
          : 'Basket filters',
      child: InkWell(
        onTap: _openBasketFilterSheet,
        customBorder: const CircleBorder(),
        child: Container(
          height: 52,
          width: 52,
          decoration: BoxDecoration(
            color: active
                ? Colors.white
                : Colors.white.withValues(alpha: 0.2),
            shape: BoxShape.circle,
          ),
          alignment: Alignment.center,
          child: Icon(
            Icons.tune,
            size: 20,
            color: active ? AppColors.coral : Colors.white,
          ),
        ),
      ),
    );
  }

  /// The headline number matches [_basketGoal] — whichever total the solver
  /// was actually maximizing — with the other total still shown as a macro
  /// chip below, same labeled-not-hidden approach [ItemCard] already uses.
  Widget _basketSummaryCard(BasketResult basket) {
    final headline = _basketGoal == BasketGoal.protein
        ? MetricValue(
            value: basket.totalProteinG.round().toString(),
            unit: 'g protein',
          )
        : MetricValue(
            value: basket.totalCalories.round().toString(),
            unit: 'kcal',
          );

    return Container(
      padding: const EdgeInsets.all(AppSpacing.lg),
      decoration: BoxDecoration(
        color: AppColors.surface,
        borderRadius: AppRadius.cardBorder,
        border: Border.all(color: AppColors.hairline),
        boxShadow: AppShadows.card,
      ),
      child: Row(
        children: [
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              mainAxisSize: MainAxisSize.min,
              children: [
                Text('YOUR BASKET', style: AppText.micro),
                const SizedBox(height: 4),
                Text(
                  '${basket.items.length} '
                  '${basket.items.length == 1 ? 'item' : 'items'} · '
                  '\$${basket.totalPrice.toStringAsFixed(2)}',
                  style: AppText.bodyStrong,
                ),
                const SizedBox(height: 4),
                Text(
                  _basketGoal == BasketGoal.protein
                      ? '${basket.totalCalories.round()} kcal total'
                      : '${basket.totalProteinG.round()}g protein total',
                  style: AppText.caption,
                ),
              ],
            ),
          ),
          headline,
        ],
      ),
    );
  }

  /// Mirrors [_itemResults]' loading/error/empty states, for the basket
  /// results instead of the ranked list.
  List<Widget> _basketResults() {
    if (_isBasketLoading && _basket == null) {
      return const [
        CardGrid(children: [SkeletonDealCard(), SkeletonDealCard()]),
      ];
    }

    final basket = _basket;

    if (basket == null || basket.isEmpty) {
      return [
        Padding(
          padding: const EdgeInsets.only(top: AppSpacing.xl),
          child: EmptyState(
            emoji: '🧺',
            title: basket == null ? 'Set a budget above' : 'No basket yet',
            subtitle: _basketError ??
                "We'll put together the combination of items that gets "
                    'you the most out of it.',
          ),
        ),
      ];
    }

    final basketMode = _basketGoal == BasketGoal.protein
        ? RankMode.proteinPerDollar
        : RankMode.caloriesPerDollar;

    return [
      _basketSummaryCard(basket),
      const SizedBox(height: AppSpacing.lg),
      CardGrid(
        children: [
          for (var i = 0; i < basket.items.length; i++)
            ItemCard(
              item: basket.items[i],
              rank: i + 1,
              mode: basketMode,
              onTap: () => _openItemDetail(basket.items[i]),
            ),
        ],
      ),
    ];
  }

  Widget _quickSearchRow() {
    return SizedBox(
      height: 34,
      child: ListView.separated(
        scrollDirection: Axis.horizontal,
        itemCount: _quickSearches.length,
        separatorBuilder: (_, _) => const SizedBox(width: AppSpacing.sm),
        itemBuilder: (context, index) {
          final query = _quickSearches[index];
          return ActionChip(
            onPressed: () => _submitSearch(query),
            backgroundColor: AppColors.surface,
            side: const BorderSide(color: AppColors.hairline),
            label: Text(
              query[0].toUpperCase() + query.substring(1),
              style: AppText.caption.copyWith(fontWeight: FontWeight.w600),
            ),
          );
        },
      ),
    );
  }

  Widget _resultsHeader(int count) {
    return Row(
      children: [
        Expanded(
          child: Text.rich(
            TextSpan(
              style: AppText.bodyStrong,
              children: [
                TextSpan(text: '$count ${count == 1 ? 'item' : 'items'} '),
                const TextSpan(text: 'ranked by '),
                TextSpan(
                  text: _rankMode.label,
                  style: const TextStyle(color: AppColors.coral),
                ),
              ],
            ),
          ),
        ),
        const SizedBox(width: AppSpacing.sm),
        ActionChip(
          onPressed: _items.isEmpty ? null : _openFilterSheet,
          backgroundColor: _activeFilterCount > 0
              ? AppColors.coral
              : AppColors.surface,
          side: const BorderSide(color: AppColors.hairline),
          avatar: Icon(
            Icons.filter_alt_outlined,
            size: 14,
            color: _activeFilterCount > 0 ? Colors.white : AppColors.ink,
          ),
          label: Text(
            _activeFilterCount > 0 ? 'Filter ($_activeFilterCount)' : 'Filter',
            style: AppText.caption.copyWith(
              fontWeight: FontWeight.w600,
              color: _activeFilterCount > 0 ? Colors.white : AppColors.ink,
            ),
          ),
        ),
      ],
    );
  }

  /// The ranked results — items, not deals (Phase 2.2). A deal, when one
  /// currently applies to an item, surfaces as a badge on its [ItemCard]
  /// rather than as a separate list.
  List<Widget> _itemResults(List<ItemSummary> visible) {
    if (_isItemsLoading && _items.isEmpty) {
      return const [
        CardGrid(
          children: [
            SkeletonDealCard(),
            SkeletonDealCard(),
            SkeletonDealCard(),
            SkeletonDealCard(),
          ],
        ),
      ];
    }

    if (_itemsError != null && _items.isEmpty) {
      return [
        Padding(
          padding: const EdgeInsets.only(top: AppSpacing.xl),
          child: ErrorState(
            message: _itemsError!,
            onRetry: () => _fetchTopItems(),
          ),
        ),
      ];
    }

    if (visible.isEmpty) {
      final filtered = _items.isNotEmpty;
      return [
        Padding(
          padding: const EdgeInsets.only(top: AppSpacing.xl),
          child: EmptyState(
            emoji: filtered ? '🔍' : '🍔',
            title: filtered ? 'No items match' : 'No items yet',
            subtitle: filtered
                ? 'Loosen the filters to see more of what is around.'
                : 'Search for a meal and we will rank what is available.',
            actionLabel: filtered ? 'Clear filters' : null,
            onAction: filtered
                ? () => setState(() {
                    _maxPrice = null;
                    _dealsOnlyFilter = false;
                    _brandFilter.clear();
                  })
                : null,
          ),
        ),
      ];
    }

    // Columns rather than wider rows: an ItemCard stretched across a monitor
    // puts its rank and its metric an arm's length apart.
    return [
      CardGrid(
        children: [
          for (var i = 0; i < visible.length; i++)
            ItemCard(
              item: visible[i],
              rank: i + 1,
              mode: _rankMode,
              onTap: () => _openItemDetail(visible[i]),
            ),
        ],
      ),
    ];
  }

  static const _destinations = [
    (icon: Icons.search, label: 'Search'),
    (icon: Icons.bookmark_border, label: 'Saved'),
    (icon: Icons.menu, label: 'More'),
  ];

  @override
  Widget build(BuildContext context) {
    final wide = isWideLayout(context);

    final content = IndexedStack(
      index: _selectedTab,
      children: [
        _buildSearchHomePage(),
        SavedFeedScreen(
          accessToken: widget.accessToken ?? '',
          apiService: _apiService,
          refreshToken: _savedFeedRefreshTick,
        ),
        MoreHubScreen(
          accessToken: widget.accessToken ?? '',
          apiService: _apiService,
          onLogout: _logout,
        ),
      ],
    );

    return Scaffold(
      backgroundColor: AppColors.lilac,
      // A bottom bar pinned across a monitor reads as a phone app. On desktop
      // the destinations move to a side rail, which is what a web app does.
      body: wide
          ? Row(
              children: [
                NavigationRail(
                  selectedIndex: _selectedTab,
                  onDestinationSelected: (index) =>
                      setState(() => _selectedTab = index),
                  backgroundColor: AppColors.surface,
                  indicatorColor: AppColors.peach,
                  labelType: NavigationRailLabelType.all,
                  destinations: [
                    for (final d in _destinations)
                      NavigationRailDestination(
                        icon: Icon(d.icon),
                        label: Text(d.label, style: AppText.micro),
                      ),
                  ],
                ),
                const VerticalDivider(width: 1),
                Expanded(child: content),
              ],
            )
          : content,
      bottomNavigationBar: wide
          ? null
          : NavigationBar(
              selectedIndex: _selectedTab,
              indicatorColor: AppColors.peach,
              onDestinationSelected: (index) =>
                  setState(() => _selectedTab = index),
              destinations: [
                for (final d in _destinations)
                  NavigationDestination(icon: Icon(d.icon), label: d.label),
              ],
            ),
    );
  }
}


/// The site's "eatry" wordmark ("ry" in coral ink), linking back to the
/// site: the app and the site are one product, and the site has the
/// write-ups the app doesn't.
class _Wordmark extends StatelessWidget {
  const _Wordmark();

  static final _site = Uri.parse('https://eatry-web.onrender.com/');

  /// The site's --coral-ink: coral dark enough to read as text.
  static const _coralInk = Color(0xFFAE4526);

  @override
  Widget build(BuildContext context) {
    final style = AppText.heading.copyWith(fontSize: 20, letterSpacing: -0.4);
    return Semantics(
      link: true,
      label: 'Eatry website',
      child: InkWell(
        onTap: () => launchUrl(_site, webOnlyWindowName: '_self'),
        borderRadius: AppRadius.pill,
        child: Padding(
          padding: const EdgeInsets.symmetric(vertical: 2),
          child: Text.rich(
            TextSpan(
              children: [
                TextSpan(text: 'eat', style: style),
                TextSpan(
                  text: 'ry',
                  style: style.copyWith(color: _coralInk),
                ),
              ],
            ),
            semanticsLabel: 'eatry',
          ),
        ),
      ),
    );
  }
}


/// The way into the walk-in screen: "I'm in a restaurant, what do I order?"
/// The site's homepage leads with the same question.
class _WalkInCard extends StatelessWidget {
  const _WalkInCard();

  @override
  Widget build(BuildContext context) {
    return Material(
      color: AppColors.ink,
      borderRadius: AppRadius.blockBorder,
      child: InkWell(
        borderRadius: AppRadius.blockBorder,
        onTap: () => Navigator.push(
          context,
          MaterialPageRoute<void>(builder: (_) => const WalkInScreen()),
        ),
        child: Padding(
          padding: const EdgeInsets.symmetric(
            horizontal: AppSpacing.lg,
            vertical: AppSpacing.md,
          ),
          child: Row(
            children: [
              const Icon(Icons.storefront_outlined, color: Colors.white),
              const SizedBox(width: AppSpacing.md),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      'At a restaurant?',
                      style: AppText.bodyStrong.copyWith(color: Colors.white),
                    ),
                    Text(
                      'Find the best order for your budget, at local prices',
                      style: AppText.caption.copyWith(color: Colors.white70),
                    ),
                  ],
                ),
              ),
              const Icon(Icons.chevron_right, color: Colors.white),
            ],
          ),
        ),
      ),
    );
  }
}
