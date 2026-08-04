import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:food_deals/routing.dart';
import 'package:food_deals/screens/deal_detail_screen.dart';
import 'package:food_deals/screens/more_hub_screen.dart';
import 'package:food_deals/screens/onboarding_screen.dart';
import 'package:food_deals/screens/saved_feed_screen.dart';
import 'package:food_deals/models/rank_mode.dart';
import 'package:food_deals/services/api_service.dart';
import 'package:food_deals/theme/tokens.dart';
import 'package:food_deals/widgets/controls.dart';
import 'package:food_deals/widgets/deal_card.dart';
import 'package:food_deals/widgets/item_card.dart';
import 'package:food_deals/widgets/responsive.dart';
import 'package:food_deals/widgets/states.dart';
import 'package:geolocator/geolocator.dart';
import 'package:supabase_flutter/supabase_flutter.dart';

class _MapPoint {
  const _MapPoint(this.latitude, this.longitude);

  final double latitude;
  final double longitude;
}

/// A failed deal fetch, inside the map's bottom sheet.
///
/// A note rather than a full-page [ErrorState]: the nearby restaurants and the
/// map itself are still there, so only the deal list is missing.
class _MapErrorNote extends StatelessWidget {
  const _MapErrorNote({required this.message, required this.onRetry});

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

class _RadarGridPainter extends CustomPainter {
  @override
  void paint(Canvas canvas, Size size) {
    final center = Offset(size.width / 2, size.height * 0.30);
    final ringPaint = Paint()
      ..color = Colors.white.withValues(alpha: 0.45)
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.5;
    final axisPaint = Paint()
      ..color = Colors.black.withValues(alpha: 0.05)
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1;

    for (final radius in [70.0, 140.0, 220.0, 310.0]) {
      canvas.drawCircle(center, radius, ringPaint);
    }

    canvas.drawLine(
      Offset(center.dx, 0),
      Offset(center.dx, size.height),
      axisPaint,
    );
    canvas.drawLine(
      Offset(0, center.dy),
      Offset(size.width, center.dy),
      axisPaint,
    );
  }

  @override
  bool shouldRepaint(covariant CustomPainter oldDelegate) => false;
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

  final String accessToken;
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
  final Set<String> _selectedDealTags = {};

  // Client-side filters for the ranked item list (Search tab). `get_top_items`
  // takes p_max_price server-side but not a "has a deal" filter, so all three
  // narrow the already-ranked results rather than the query.
  double? _maxPrice;
  bool _dealsOnlyFilter = false;
  final Set<String> _brandFilter = {};

  int _selectedTab = 0;
  bool _isDealsLoading = false;
  bool _isItemsLoading = false;
  bool _isLocationLoading = false;
  String? _itemsError;
  String? _mapError;
  String _foodQuery = '';
  late String _metric = widget.initialMetric ?? 'lean_protein';
  int _nearbyRadiusMeters = 4000;
  String _lastNearbyFetchKey = '';
  bool _isNearbyRefreshInFlight = false;
  int _savedFeedRefreshTick = 0;
  // Search tab (Phase 2.2): items are the ranked unit.
  List<ItemSummary> _items = [];
  // Map tab: still deal-ranked — see `#### What 2.2 left alone` in the
  // roadmap. Nearby-restaurant matching, sheet sort and save/claim/archive
  // all key off a deal, and none of that changes here.
  List<DealSummary> _deals = [];
  List<NearbyPlace> _nearbyRestaurants = [];
  List<BrandReference> _trackedBrands = [];
  Set<String> _archivedDealIds = {};
  _MapPoint _mapCenter = const _MapPoint(40.741, -73.989);
  final DraggableScrollableController _sheetController =
      DraggableScrollableController();
  NearbyPlace? _selectedPlace;
  String _sheetSort = 'distance';
  String? _restaurantFilter;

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
      _loadTrackedBrandsAndNearbyPlaces();
    } else {
      _loadTrackedBrands();
    }
  }

  @override
  void dispose() {
    _sheetController.dispose();
    _searchController.dispose();
    super.dispose();
  }

  Future<void> _refreshData() async {
    await _loadSocialState();
    await _fetchTopItems();
    await _fetchTopDeals();
  }

  Future<void> _loadSocialState() async {
    try {
      // The social feed used to be rendered on the search page. The redesign
      // moves it to the Saved screen's Activity tab, which fetches its own, so
      // this no longer pulls it.
      final archived = await _apiService.getArchivedDeals(
        accessToken: widget.accessToken,
      );
      if (!mounted) return;
      setState(() {
        _archivedDealIds = archived
            .map((deal) => deal.dealId.toString())
            .toSet();
      });
    } catch (_) {
      if (!mounted) return;
      setState(() {
        _archivedDealIds = {};
      });
    }
  }

  Future<void> _loadTrackedBrandsAndNearbyPlaces() async {
    await _loadTrackedBrands();
    await _loadLocationAndNearbyPlaces();
  }

  Future<void> _loadTrackedBrands() async {
    try {
      final brands = await _apiService.getBrands(
        accessToken: widget.accessToken,
      );
      if (mounted) {
        setState(() {
          _trackedBrands = brands;
        });
      }
    } catch (_) {
      // Nearby lookup falls back to backend defaults if brand fetch fails.
    }
  }

  Future<void> _loadLocationAndNearbyPlaces() async {
    setState(() {
      _isLocationLoading = true;
      _mapError = null;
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

      final center = _MapPoint(position.latitude, position.longitude);
      const initialZoom = 11.5;
      final radiusMeters = _radiusFromZoom(
        zoom: initialZoom,
        latitude: center.latitude,
      );

      final places = await _apiService.getNearbyRestaurants(
        latitude: position.latitude,
        longitude: position.longitude,
        accessToken: widget.accessToken,
        radiusMeters: radiusMeters,
        keyword: _foodQuery,
        brands: _trackedBrands.map((brand) => brand.slug).toList(),
      );

      if (!mounted) {
        return;
      }

      setState(() {
        _mapCenter = center;
        _nearbyRadiusMeters = radiusMeters;
        _lastNearbyFetchKey = _nearbyFetchKey(center, radiusMeters);
        _nearbyRestaurants = places;
        if (_selectedPlace != null) {
          final stillExists = places.any(
            (p) =>
                p.latitude == _selectedPlace!.latitude &&
                p.longitude == _selectedPlace!.longitude,
          );
          if (!stillExists) {
            _selectedPlace = null;
          }
        }
      });
    } catch (e) {
      if (!mounted) {
        return;
      }
      setState(() {
        _mapError = e.toString().replaceFirst('Exception: ', '');
      });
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

  Future<void> _fetchTopDeals({
    String? brandSlug,
    String? foodOverride,
    int topN = 20,
  }) async {
    setState(() {
      _isDealsLoading = true;
      _mapError = null;
    });

    try {
      final effectiveFood = foodOverride ?? _foodQuery;
      final deals = await _apiService.getTopDeals(
        accessToken: widget.accessToken,
        food: effectiveFood,
        metric: _metric,
        topN: topN,
        offset: 0,
        brandSlug: brandSlug,
      );

      if (!mounted) {
        return;
      }

      setState(() {
        _deals = deals;
      });
    } catch (e) {
      if (!mounted) {
        return;
      }
      // `_mapError`'s note already has a retry wired to this method (see
      // `_buildMapListPage`) — it just never fired, because this used to set
      // a field (`_searchError`) that fed the Search tab instead of the Map
      // tab. Phase 2.2 moved the Search tab to items, which orphaned that
      // field entirely; fixing the mismatch here rather than leaving it a
      // second unread error string.
      setState(() {
        _mapError = e.toString().replaceFirst('Exception: ', '');
      });
    } finally {
      if (mounted) {
        setState(() {
          _isDealsLoading = false;
        });
      }
    }
  }

  /// Fetches the ranked item list for the Search tab (Phase 2.2).
  ///
  /// Parallels [_fetchTopDeals], which stays exactly as it was for the Map
  /// tab. `foodOverride`/`brandSlug` are accepted for symmetry with
  /// [_fetchTopDeals], but the Search tab only ever calls this with defaults —
  /// selecting a map pin narrows deals, not items.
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
        accessToken: widget.accessToken,
        food: effectiveFood,
        metric: _metric,
        topN: topN,
        offset: 0,
        brandSlug: brandSlug,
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

  Future<void> _submitSearch(String value, {bool routeToMap = true}) async {
    final query = value.trim();
    if (query.isEmpty) {
      return;
    }

    _searchController.text = query;
    setState(() {
      _foodQuery = query;
      _selectedPlace = null;
      _restaurantFilter = null;
      _selectedDealTags.clear();
      if (routeToMap && widget.enableMap) {
        _selectedTab = 1;
      }
    });

    await _fetchTopItems();
    await _fetchTopDeals();
    await _refreshNearbyForCamera(force: true);

    if (_sheetController.isAttached) {
      await _sheetController.animateTo(
        0.58,
        duration: const Duration(milliseconds: 240),
        curve: Curves.easeOutCubic,
      );
    }
  }

  void _onSearchSubmitted(String value) {
    _submitSearch(value);
  }

  int _radiusFromZoom({required double zoom, required double latitude}) {
    final widthPx = MediaQuery.of(context).size.width;
    final metersPerPixel =
        156543.03392 * math.cos(latitude * math.pi / 180) / math.pow(2, zoom);
    final estimated = (metersPerPixel * widthPx * 0.65).round();
    return estimated.clamp(4000, 20000);
  }

  String _nearbyFetchKey(_MapPoint center, int radiusMeters) {
    return '${center.latitude.toStringAsFixed(4)}|${center.longitude.toStringAsFixed(4)}|$radiusMeters|${_foodQuery.toLowerCase()}';
  }

  Future<void> _refreshNearbyForCamera({bool force = false}) async {
    if (!mounted || _isNearbyRefreshInFlight) {
      return;
    }

    var center = _mapCenter;
    final radiusMeters = _nearbyRadiusMeters;

    final fetchKey = _nearbyFetchKey(center, radiusMeters);
    if (!force && fetchKey == _lastNearbyFetchKey) {
      return;
    }

    _isNearbyRefreshInFlight = true;
    try {
      final places = await _apiService.getNearbyRestaurants(
        latitude: center.latitude,
        longitude: center.longitude,
        accessToken: widget.accessToken,
        radiusMeters: radiusMeters,
        keyword: _foodQuery,
        brands: _trackedBrands.map((brand) => brand.slug).toList(),
      );

      if (!mounted) {
        return;
      }

      setState(() {
        _mapCenter = center;
        _nearbyRadiusMeters = radiusMeters;
        _lastNearbyFetchKey = fetchKey;
        _mapError = null;
        _nearbyRestaurants = places;
        if (_selectedPlace != null) {
          final stillExists = places.any(
            (p) =>
                p.latitude == _selectedPlace!.latitude &&
                p.longitude == _selectedPlace!.longitude,
          );
          if (!stillExists) {
            _selectedPlace = null;
          }
        }
      });
    } catch (e) {
      if (!mounted) {
        return;
      }
      setState(() {
        _mapError = e.toString().replaceFirst('Exception: ', '');
      });
    } finally {
      _isNearbyRefreshInFlight = false;
    }
  }

  void _setMetric(String metric) {
    final mappedSort = _sheetSortForMetric(metric);
    if (_metric == metric && (mappedSort == null || _sheetSort == mappedSort)) {
      return;
    }
    setState(() {
      _metric = metric;
      if (mappedSort != null) {
        _sheetSort = mappedSort;
      }
    });
    // Metric is set from the Search tab's hero card, so items must re-rank.
    // Deals re-rank too, so the map's cached list stays consistent with
    // whatever the user last picked, even though its own sort control
    // (`_sheetSort`) is what actually orders the sheet.
    _fetchTopItems();
    _fetchTopDeals();
  }

  String? _sheetSortForMetric(String metric) {
    switch (metric) {
      case 'protein':
        return 'protein_per_dollar';
      case 'lean_protein':
        return 'protein_per_calorie';
      default:
        return null;
    }
  }

  String? _metricForSheetSort(String sort) {
    switch (sort) {
      case 'protein_per_dollar':
        return 'protein';
      case 'protein_per_calorie':
        return 'lean_protein';
      default:
        return null;
    }
  }

  void _setSheetSort(String sort) {
    final mappedMetric = _metricForSheetSort(sort);
    final shouldRefreshDeals = mappedMetric != null && mappedMetric != _metric;
    setState(() {
      _sheetSort = sort;
      if (mappedMetric != null) {
        _metric = mappedMetric;
      }
    });
    if (shouldRefreshDeals) {
      _fetchTopDeals(
        brandSlug: _selectedPlace != null
            ? _brandSlugForPlace(_selectedPlace!)
            : null,
      );
    }
  }

  String? _brandSlugForPlace(NearbyPlace place) {
    final nearbySlug = place.brandSlug?.trim();
    if (nearbySlug != null && nearbySlug.isNotEmpty) {
      return nearbySlug;
    }

    final brandName = place.brand.trim();
    for (final brand in _trackedBrands) {
      if (brand.name.toLowerCase() == brandName.toLowerCase()) {
        return brand.slug;
      }
    }
    return null;
  }

  Future<void> _onMarkerSelected(NearbyPlace place) async {
    setState(() {
      _selectedPlace = place;
      _restaurantFilter = place.brand.isNotEmpty ? place.brand : place.name;
      _selectedDealTags.clear();
    });

    if (_sheetController.isAttached && _sheetController.size < 0.5) {
      await _sheetController.animateTo(
        0.58,
        duration: const Duration(milliseconds: 220),
        curve: Curves.easeOutCubic,
      );
    }

    await _fetchTopDeals(
      brandSlug: _brandSlugForPlace(place),
      foodOverride: _foodQuery,
    );

    if (mounted && _deals.isEmpty) {
      await _fetchTopDeals(foodOverride: '', topN: 50);
    }
  }

  void _clearSelectedPlace() {
    if (_selectedPlace == null) {
      return;
    }
    setState(() {
      _selectedPlace = null;
      _restaurantFilter = null;
    });
    _fetchTopDeals();
  }

  List<DealSummary> _mapDeals() {
    final activeDeals = _deals
        .where((deal) => !_archivedDealIds.contains(deal.dealId.toString()))
        .toList();

    if (_selectedPlace != null) {
      return activeDeals;
    }

    if (_nearbyRestaurants.isEmpty) {
      return activeDeals;
    }

    final nearbyWithDeals = _nearbyRestaurants
        .where((p) => p.hasDeals)
        .toList();

    if (nearbyWithDeals.isEmpty) {
      return activeDeals;
    }

    final nearbyBrandsOrNames = nearbyWithDeals
        .map((p) => (p.brand.isNotEmpty ? p.brand : p.name).toLowerCase())
        .toList();

    final matched = activeDeals.where((deal) {
      final restaurant = deal.restaurant.toLowerCase();
      return nearbyBrandsOrNames.any(
        (name) => restaurant.contains(name) || name.contains(restaurant),
      );
    }).toList();

    return matched.isNotEmpty ? matched : activeDeals;
  }

  /// Items passing the client-side filters, in the order the API ranked
  /// them. The Search tab's ranked list (Phase 2.2); the Map tab filters
  /// `_deals` on its own, in [_mapDeals]/[_filteredMapDeals].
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
  /// lightweight nutrition/price sheet. There is no standalone item detail
  /// screen yet (§2.4/§2.5) — this is the minimum that does not dead-end a
  /// tap on an item without a deal.
  Future<void> _openItemDetail(ItemSummary item) async {
    final deal = item.toDealSummary();
    if (deal == null) {
      await _showItemDetailSheet(item);
      return;
    }
    await _openDealDetail(deal);
  }

  Future<void> _showItemDetailSheet(ItemSummary item) {
    return showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      builder: (sheetContext) => SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(AppSpacing.xl),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(item.brandName.toUpperCase(), style: AppText.micro),
              const SizedBox(height: 4),
              Text(item.title, style: AppText.heading),
              const SizedBox(height: AppSpacing.md),
              Text(
                item.priceIsEstimated
                    ? '\$${item.price.toStringAsFixed(2)} (estimated)'
                    : '\$${item.price.toStringAsFixed(2)}',
                style: AppText.subhead,
              ),
              const SizedBox(height: AppSpacing.lg),
              Wrap(
                spacing: AppSpacing.md,
                runSpacing: AppSpacing.sm,
                children: [
                  if (item.calories != null)
                    _itemStatChip('${item.calories!.round()} kcal'),
                  if (item.proteinG != null)
                    _itemStatChip('${item.proteinG!.round()}g protein'),
                  if (item.carbsG != null)
                    _itemStatChip('${item.carbsG!.round()}g carbs'),
                  if (item.fatG != null)
                    _itemStatChip('${item.fatG!.round()}g fat'),
                ],
              ),
              if (item.nutritionSourceName?.isNotEmpty == true) ...[
                const SizedBox(height: AppSpacing.lg),
                Text(
                  'Nutrition from ${item.nutritionSourceName}',
                  style: AppText.caption,
                ),
              ],
              const SizedBox(height: AppSpacing.lg),
              Text(
                'No active deal for this item right now.',
                style: AppText.caption.copyWith(
                  color: AppColors.inkSecondary,
                ),
              ),
              SizedBox(
                height: MediaQuery.of(sheetContext).padding.bottom +
                    AppSpacing.md,
              ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _itemStatChip(String label) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
      decoration: BoxDecoration(
        color: AppColors.lilac,
        borderRadius: AppRadius.pill,
      ),
      child: Text(
        label,
        style: AppText.caption.copyWith(fontWeight: FontWeight.w600),
      ),
    );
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
          accessToken: widget.accessToken,
          metric: _metric,
          apiService: _apiService,
        ),
      ),
    );
    await _loadSocialState();
    if (mounted) {
      setState(() {
        _savedFeedRefreshTick++;
      });
    }
    await _refreshData();
  }

  List<String> _dealTagsForDeal(DealSummary deal) {
    final haystack = [
      deal.title,
      deal.subtitle,
      deal.restaurant,
      deal.dealType,
    ].join(' ').toLowerCase();

    final tags = <String>[];
    final keywordMap = <String, List<String>>{
      'burger': ['burger', 'whopper', 'cheeseburger', 'mcdouble'],
      'chicken': ['chicken', 'nugget', 'tender', 'crispy'],
      'pizza': ['pizza', 'slice', 'pie'],
      'breakfast': ['breakfast', 'biscuit', 'hash brown', 'croissant'],
      'fries': ['fries', 'fry', 'hash brown'],
      'drink': ['drink', 'soda', 'coke', 'coffee', 'float', 'tea'],
      'dessert': ['dessert', 'shake', 'frosty', 'ice cream', 'soft serve'],
      'wrap': ['wrap', 'burrito'],
      'combo': ['meal', 'combo', 'bundle'],
      'freebie': ['free', 'bogo', 'buy one'],
    };

    keywordMap.forEach((tag, keywords) {
      if (keywords.any(haystack.contains)) {
        tags.add(tag);
      }
    });

    if (deal.requiresApp) tags.add('app');
    if (deal.requiresLoyalty) tags.add('rewards');

    return tags.toSet().toList()..sort();
  }

  List<String> _availableDealTags(List<DealSummary> deals) {
    final tags = <String>{};
    for (final deal in deals) {
      tags.addAll(_dealTagsForDeal(deal));
    }
    final sorted = tags.toList()..sort();
    return sorted;
  }

  bool _dealMatchesTagFilters(DealSummary deal) {
    if (_selectedDealTags.isEmpty) {
      return true;
    }
    final tags = _dealTagsForDeal(deal).toSet();
    return _selectedDealTags.every(tags.contains);
  }

  bool _dealMatchesSelectedPlace(DealSummary deal) {
    final place = _selectedPlace;
    if (place == null) {
      return true;
    }

    final placeSlug = _brandSlugForPlace(place)?.toLowerCase();
    if (placeSlug != null &&
        placeSlug.isNotEmpty &&
        deal.brandSlug.toLowerCase() == placeSlug) {
      return true;
    }

    final placeName = (place.brand.isNotEmpty ? place.brand : place.name)
        .toLowerCase();
    final restaurant = deal.restaurant.toLowerCase();
    return restaurant.contains(placeName) || placeName.contains(restaurant);
  }

  bool _dealMatchesRestaurantFilter(DealSummary deal) {
    if (_selectedPlace != null) {
      return _dealMatchesSelectedPlace(deal);
    }
    final filter = _restaurantFilter?.trim();
    if (filter == null || filter.isEmpty) {
      return true;
    }
    final restaurant = deal.restaurant.toLowerCase();
    final title = deal.title.toLowerCase();
    final target = filter.toLowerCase();
    return restaurant.contains(target) ||
        target.contains(restaurant) ||
        title.contains(target);
  }

  bool _hasRealNearbyPlaces([List<NearbyPlace>? places]) {
    final candidates = places ?? _nearbyRestaurants;
    return candidates.any((place) => !place.isPlaceholder);
  }

  List<NearbyPlace> _prioritizedNearbyPlaces([List<NearbyPlace>? places]) {
    final candidates = List<NearbyPlace>.from(places ?? _nearbyRestaurants);
    final livePlaces = candidates
        .where((place) => !place.isPlaceholder)
        .toList();
    return livePlaces.isNotEmpty ? livePlaces : candidates;
  }

  double? _distanceMetersForPlace(NearbyPlace place) {
    return Geolocator.distanceBetween(
      _mapCenter.latitude,
      _mapCenter.longitude,
      place.latitude,
      place.longitude,
    );
  }

  double? _distanceMetersForDeal(DealSummary deal) {
    final matchingPlaces = _nearbyRestaurants.where((place) {
      final brand = (place.brand.isNotEmpty ? place.brand : place.name)
          .toLowerCase();
      final restaurant = deal.restaurant.toLowerCase();
      return restaurant.contains(brand) || brand.contains(restaurant);
    }).toList();

    if (matchingPlaces.isEmpty) {
      return null;
    }

    final distances = matchingPlaces
        .map(_distanceMetersForPlace)
        .whereType<double>()
        .toList();
    if (distances.isEmpty) {
      return null;
    }
    distances.sort();
    return distances.first;
  }

  List<NearbyPlace> _filteredNearbyPlaces() {
    final filtered = _nearbyRestaurants.where((place) {
      final filter = _restaurantFilter?.trim();
      if (filter == null || filter.isEmpty) {
        return true;
      }
      final target = filter.toLowerCase();
      final haystack = '${place.brand} ${place.name} ${place.address ?? ''}'
          .toLowerCase();
      return haystack.contains(target);
    }).toList();

    filtered.sort((a, b) {
      switch (_sheetSort) {
        case 'name':
          return (a.brand.isNotEmpty ? a.brand : a.name).compareTo(
            b.brand.isNotEmpty ? b.brand : b.name,
          );
        case 'distance':
        default:
          final aDistance = _distanceMetersForPlace(a) ?? double.infinity;
          final bDistance = _distanceMetersForPlace(b) ?? double.infinity;
          return aDistance.compareTo(bDistance);
      }
    });

    return filtered;
  }

  List<DealSummary> _filteredMapDeals() {
    final deals = _mapDeals().where((deal) {
      return _dealMatchesTagFilters(deal) && _dealMatchesRestaurantFilter(deal);
    }).toList();

    deals.sort((a, b) {
      switch (_sheetSort) {
        case 'protein_per_dollar':
          return (b.proteinPerDollar ?? -1).compareTo(a.proteinPerDollar ?? -1);
        case 'protein_per_calorie':
          return (b.proteinPerCalorie ?? -1).compareTo(
            a.proteinPerCalorie ?? -1,
          );
        case 'value':
          return (b.valueScore ?? -1).compareTo(a.valueScore ?? -1);
        case 'price':
          return a.price.compareTo(b.price);
        case 'distance':
        default:
          final aDistance = _distanceMetersForDeal(a) ?? double.infinity;
          final bDistance = _distanceMetersForDeal(b) ?? double.infinity;
          return aDistance.compareTo(bDistance);
      }
    });

    return deals;
  }

  List<String> _restaurantFilterOptions() {
    final names =
        _nearbyRestaurants
            .map((place) => place.brand.isNotEmpty ? place.brand : place.name)
            .where((name) => name.trim().isNotEmpty)
            .toSet()
            .toList()
          ..sort();
    return names;
  }

  String _sheetSortLabel(String sort) {
    switch (sort) {
      case 'protein_per_dollar':
        return r'Protein/$';
      case 'protein_per_calorie':
        return 'Lean protein';
      case 'value':
        return 'Value';
      case 'price':
        return 'Price';
      case 'distance':
      default:
        return 'Distance';
    }
  }

  Widget _activeContextPill({
    required String label,
    VoidCallback? onTap,
    bool highlighted = false,
  }) {
    final tint = highlighted ? AppColors.coral : AppColors.inkSecondary;
    return Padding(
      padding: const EdgeInsets.only(right: AppSpacing.sm, bottom: 6),
      child: Material(
        color: tint.withValues(alpha: 0.12),
        borderRadius: AppRadius.pill,
        child: InkWell(
          borderRadius: AppRadius.pill,
          onTap: onTap,
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 7),
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                Text(
                  label,
                  style: AppText.caption.copyWith(
                    color: tint,
                    fontWeight: FontWeight.w700,
                  ),
                ),
                if (onTap != null) ...[
                  const SizedBox(width: 6),
                  Icon(Icons.close_rounded, size: 14, color: tint),
                ],
              ],
            ),
          ),
        ),
      ),
    );
  }

  /// What is currently narrowing the sheet's list, each removable.
  ///
  /// Was a card of explanatory prose above the same pills. The header line
  /// already says how many restaurants and deals are in range and what the
  /// list is sorted by, so this shows only what the header cannot: which
  /// filters are on, and how to take them off.
  Widget _activeMapFilters() {
    final query = _foodQuery.trim();
    final restaurantFilter = _restaurantFilter?.trim() ?? '';
    final hasRestaurantFilter = restaurantFilter.isNotEmpty;
    final selectedName = _selectedPlace == null
        ? null
        : (_selectedPlace!.brand.isNotEmpty
              ? _selectedPlace!.brand
              : _selectedPlace!.name);

    final hasAny =
        query.isNotEmpty ||
        _selectedDealTags.isNotEmpty ||
        hasRestaurantFilter ||
        selectedName != null;
    if (!hasAny) return const SizedBox.shrink();

    return Padding(
      padding: const EdgeInsets.fromLTRB(
        AppSpacing.lg,
        0,
        AppSpacing.lg,
        AppSpacing.sm,
      ),
      child: Wrap(
        crossAxisAlignment: WrapCrossAlignment.center,
        children: [
          if (query.isNotEmpty)
            _activeContextPill(
              label: '“$query”',
              highlighted: true,
              onTap: () => _submitSearch(''),
            ),
          if (selectedName != null)
            _activeContextPill(
              label: selectedName,
              onTap: _clearSelectedPlace,
            ),
          if (hasRestaurantFilter && selectedName == null)
            _activeContextPill(
              label: restaurantFilter,
              onTap: () => setState(() => _restaurantFilter = null),
            ),
          for (final tag in _selectedDealTags)
            _activeContextPill(
              label: tag,
              onTap: () => setState(() => _selectedDealTags.remove(tag)),
            ),
          TextButton(
            onPressed: () {
              setState(() {
                _selectedPlace = null;
                _restaurantFilter = null;
                _selectedDealTags.clear();
              });
              _fetchTopDeals();
            },
            child: Text(
              'Clear all',
              style: AppText.caption.copyWith(
                color: AppColors.coral,
                fontWeight: FontWeight.w700,
              ),
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildTopSearchBar() {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: AppSpacing.md),
      decoration: BoxDecoration(
        color: AppColors.surface,
        borderRadius: AppRadius.blockBorder,
        boxShadow: AppShadows.raised,
      ),
      child: TextField(
        controller: _searchController,
        onSubmitted: _onSearchSubmitted,
        textInputAction: TextInputAction.search,
        style: AppText.body.copyWith(fontWeight: FontWeight.w500),
        decoration: InputDecoration(
          filled: false,
          border: InputBorder.none,
          enabledBorder: InputBorder.none,
          focusedBorder: InputBorder.none,
          icon: const Icon(
            Icons.search,
            size: 18,
            color: AppColors.inkTertiary,
          ),
          hintText: 'Search restaurants or deals…',
          hintStyle: AppText.body.copyWith(color: AppColors.inkFaint),
          suffixIcon: IconButton(
            onPressed: () => _submitSearch(_searchController.text),
            icon: const Icon(Icons.arrow_forward_rounded, size: 18),
          ),
        ),
      ),
    );
  }

  Widget _sheetControlChip({
    required String label,
    required bool selected,
    required VoidCallback onTap,
  }) {
    return Padding(
      padding: const EdgeInsets.only(right: AppSpacing.sm),
      child: Material(
        color: selected ? AppColors.coral : AppColors.surface,
        borderRadius: AppRadius.pill,
        child: InkWell(
          onTap: onTap,
          borderRadius: AppRadius.pill,
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
            child: Text(
              label,
              style: AppText.caption.copyWith(
                fontWeight: FontWeight.w700,
                color: selected ? Colors.white : AppColors.inkSecondary,
              ),
            ),
          ),
        ),
      ),
    );
  }

  Widget _restaurantRow(NearbyPlace place) {
    final distanceMeters = _distanceMetersForPlace(place);
    final distanceLabel = distanceMeters == null
        ? null
        : distanceMeters >= 1000
        ? '${(distanceMeters / 1000).toStringAsFixed(1)} km away'
        : '${distanceMeters.round()} m away';

    return ListTile(
      onTap: () => _onMarkerSelected(place),
      contentPadding: EdgeInsets.zero,
      leading: Container(
        width: 42,
        height: 42,
        decoration: BoxDecoration(
          color: AppColors.coral.withValues(alpha: 0.12),
          borderRadius: AppRadius.blockBorder,
        ),
        child: const Icon(
          Icons.storefront_rounded,
          size: 20,
          color: AppColors.coral,
        ),
      ),
      title: Text(
        place.brand.isNotEmpty ? '${place.brand} • ${place.name}' : place.name,
        style: AppText.bodyStrong,
        maxLines: 1,
        overflow: TextOverflow.ellipsis,
      ),
      subtitle: Text(
        [
          if (place.address != null && place.address!.trim().isNotEmpty)
            place.address!,
          if (distanceLabel != null) distanceLabel,
        ].join(' • '),
        style: AppText.caption,
        maxLines: 1,
        overflow: TextOverflow.ellipsis,
      ),
      trailing: place.isPlaceholder
          ? _placeTag('Syncing', AppColors.amber)
          : place.hasDeals
          ? _placeTag('Deals', AppColors.green)
          : null,
    );
  }

  Widget _placeTag(String label, Color tint) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
      decoration: BoxDecoration(
        color: tint.withValues(alpha: 0.12),
        borderRadius: AppRadius.pill,
      ),
      child: Text(
        label,
        style: AppText.caption.copyWith(
          color: tint,
          fontWeight: FontWeight.w700,
        ),
      ),
    );
  }

  /// The best position a place's deals hold in the sheet's current ordering.
  ///
  /// Pins carry it so the map answers the same question the list does — which
  /// of these places has the best deal right now — rather than just marking
  /// where restaurants are.
  int? _pinRank(NearbyPlace place, List<DealSummary> rankedDeals) {
    final name = (place.brand.isNotEmpty ? place.brand : place.name)
        .trim()
        .toLowerCase();
    if (name.isEmpty) return null;

    for (var i = 0; i < rankedDeals.length; i++) {
      final restaurant = rankedDeals[i].restaurant.trim().toLowerCase();
      if (restaurant.isEmpty) continue;
      if (restaurant.contains(name) || name.contains(restaurant)) return i + 1;
    }
    return null;
  }

  Widget _buildDealRadar(List<NearbyPlace> places) {
    final visiblePlaces = _prioritizedNearbyPlaces(
      places.isNotEmpty ? places : _nearbyRestaurants,
    );
    final hasRealNearbyPlaces = _hasRealNearbyPlaces(visiblePlaces);
    final rankedDeals = _filteredMapDeals();
    final placesWithDeals = visiblePlaces
        .where((place) => place.hasDeals)
        .length;
    return Container(
      decoration: const BoxDecoration(
        gradient: LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: [Color(0xFFEAF7EF), Color(0xFFF9E6DA), Color(0xFFF7F3FB)],
        ),
      ),
      child: Stack(
        children: [
          Positioned.fill(child: CustomPaint(painter: _RadarGridPainter())),
          Positioned(
            left: 18,
            right: 18,
            top: MediaQuery.of(context).padding.top + 78,
            child: Container(
              padding: const EdgeInsets.all(AppSpacing.lg),
              decoration: BoxDecoration(
                color: AppColors.surface.withValues(alpha: 0.9),
                borderRadius: AppRadius.cardBorder,
                border: Border.all(color: AppColors.hairline),
                boxShadow: AppShadows.card,
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Icon(
                        hasRealNearbyPlaces
                            ? Icons.store_mall_directory_rounded
                            : Icons.radar_rounded,
                        size: 18,
                        color: AppColors.coral,
                      ),
                      const SizedBox(width: AppSpacing.sm),
                      Expanded(
                        child: Text(
                          hasRealNearbyPlaces
                              ? 'Nearby stores loaded'
                              : 'Nearby lookup is warming up',
                          style: AppText.bodyStrong,
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: AppSpacing.xs),
                  Text(
                    hasRealNearbyPlaces
                        ? '$placesWithDeals of ${visiblePlaces.length} nearby stops have deals. Tap a pin to see them.'
                        : 'Temporary pins are showing while nearby locations sync for this area.',
                    style: AppText.caption,
                  ),
                ],
              ),
            ),
          ),
          ...visiblePlaces.take(8).map((place) {
            final offset = _radarOffsetForPlace(place);
            final selected = _selectedPlace == place;
            final rank = _pinRank(place, rankedDeals);
            return Positioned(
              left: offset.dx,
              top: offset.dy,
              child: GestureDetector(
                onTap: () => _onMarkerSelected(place),
                child: AnimatedContainer(
                  duration: const Duration(milliseconds: 180),
                  padding: const EdgeInsets.symmetric(
                    horizontal: 10,
                    vertical: 7,
                  ),
                  decoration: BoxDecoration(
                    color: selected ? AppColors.coral : AppColors.surface,
                    borderRadius: AppRadius.pill,
                    border: Border.all(
                      color: selected ? AppColors.coral : AppColors.hairline,
                    ),
                    boxShadow: AppShadows.raised,
                  ),
                  child: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      if (rank != null)
                        Text(
                          '#$rank',
                          style: AppText.metric(
                            13,
                            weight: 800,
                            color: selected
                                ? Colors.white
                                : AppColors.forRank(rank),
                          ),
                        )
                      else
                        Icon(
                          Icons.storefront_rounded,
                          size: 14,
                          color: selected
                              ? Colors.white
                              : AppColors.inkTertiary,
                        ),
                      const SizedBox(width: 6),
                      Text(
                        place.brand.isNotEmpty ? place.brand : place.name,
                        style: AppText.caption.copyWith(
                          color: selected ? Colors.white : AppColors.ink,
                          fontWeight: FontWeight.w700,
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            );
          }),
        ],
      ),
    );
  }

  Offset _radarOffsetForPlace(NearbyPlace place) {
    final size = MediaQuery.of(context).size;
    final dxMeters = Geolocator.distanceBetween(
      _mapCenter.latitude,
      _mapCenter.longitude,
      _mapCenter.latitude,
      place.longitude,
    );
    final dyMeters = Geolocator.distanceBetween(
      _mapCenter.latitude,
      _mapCenter.longitude,
      place.latitude,
      _mapCenter.longitude,
    );
    final xSign = place.longitude >= _mapCenter.longitude ? 1 : -1;
    final ySign = place.latitude >= _mapCenter.latitude ? -1 : 1;
    final scale = math.max(_nearbyRadiusMeters, 4000) / 120;
    final x = size.width / 2 + (dxMeters * xSign / scale);
    final y = size.height * 0.28 + (dyMeters * ySign / scale);
    return Offset(
      x.clamp(24, size.width - 150).toDouble(),
      y
          .clamp(MediaQuery.of(context).padding.top + 140, size.height * 0.54)
          .toDouble(),
    );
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
                      Text('Filter', style: AppText.subhead),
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
          _rankingHeroCard(),
          const SizedBox(height: AppSpacing.lg),
          _quickSearchRow(),
          const SizedBox(height: AppSpacing.lg),
          _resultsHeader(visible.length),
          const SizedBox(height: AppSpacing.md),
          ..._itemResults(visible),
        ],
      ),
    );
  }

  Widget _searchHeader() {
    return Row(
      children: [
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            mainAxisSize: MainAxisSize.min,
            children: [
              // No city name: the app has lat/lng but does not reverse-geocode,
              // and the geocoding packages have poor browser support.
              //
              // Says ITEMS, not DEALS (Phase 2.2): in the live corpus 0 of 69
              // ranked items currently carry a deal, so a "Deals Near You"
              // header over this list would be false almost every time.
              Text('📍 TOP ITEMS NEAR YOU', style: AppText.micro),
              const SizedBox(height: 2),
              Text('Best Value Today', style: AppText.heading),
            ],
          ),
        ),
        // Doubles as the way into account settings, which is where Log Out is.
        Semantics(
          button: true,
          label: 'Open account and settings',
          child: InkWell(
            onTap: () => setState(() => _selectedTab = 3),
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

  /// The Search tab's ranked results (Phase 2.2) — items, not deals. The Map
  /// tab's deal grid is built separately, further down, in
  /// `_buildMapListPage`.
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

  Widget _buildMapListPage() {
    final topInset = MediaQuery.of(context).padding.top;
    final filteredPlaces = _filteredNearbyPlaces();
    final displayedPlaces = _prioritizedNearbyPlaces(filteredPlaces);
    final hasRealNearbyPlaces = _hasRealNearbyPlaces(filteredPlaces);
    final mapDeals = _filteredMapDeals();
    final availableTags = _availableDealTags(_mapDeals());
    final restaurantOptions = _restaurantFilterOptions();

    return Stack(
      children: [
        Positioned.fill(child: _buildDealRadar(displayedPlaces)),
        Positioned(
          left: 16,
          right: 64,
          top: topInset + 8,
          child: _buildTopSearchBar(),
        ),
        Positioned(
          right: 16,
          bottom: 340,
          child: FloatingActionButton.small(
            heroTag: 'recenter-map-btn',
            backgroundColor: AppColors.surface,
            elevation: 2,
            onPressed: _loadLocationAndNearbyPlaces,
            child: const Icon(Icons.my_location, size: 18, color: AppColors.ink),
          ),
        ),
        DraggableScrollableSheet(
          controller: _sheetController,
          initialChildSize: 0.38,
          minChildSize: 0.12,
          maxChildSize: 0.78,
          snap: true,
          snapSizes: const [0.12, 0.38, 0.78],
          builder: (context, scrollController) {
            return ClipRRect(
              borderRadius: const BorderRadius.vertical(
                top: Radius.circular(24),
              ),
              child: Material(
                color: AppColors.lilac,
                child: CustomScrollView(
                  controller: scrollController,
                  slivers: [
                    SliverToBoxAdapter(
                      child: Column(
                        children: [
                          const SizedBox(height: 10),
                          Container(
                            width: 44,
                            height: 5,
                            decoration: const BoxDecoration(
                              color: AppColors.chip,
                              borderRadius: AppRadius.pill,
                            ),
                          ),
                          Padding(
                            padding: const EdgeInsets.fromLTRB(
                              AppSpacing.lg,
                              AppSpacing.md,
                              AppSpacing.lg,
                              0,
                            ),
                            child: Row(
                              children: [
                                Expanded(
                                  child: Text(
                                    _selectedPlace == null
                                        ? 'Nearby deals'
                                        : 'Deals for ${_selectedPlace!.brand}',
                                    style: AppText.subhead,
                                    maxLines: 1,
                                    overflow: TextOverflow.ellipsis,
                                  ),
                                ),
                                if (_selectedPlace != null)
                                  TextButton(
                                    onPressed: _clearSelectedPlace,
                                    child: Text(
                                      'Show all',
                                      style: AppText.caption.copyWith(
                                        color: AppColors.coral,
                                        fontWeight: FontWeight.w700,
                                      ),
                                    ),
                                  ),
                              ],
                            ),
                          ),
                          Padding(
                            padding: const EdgeInsets.fromLTRB(
                              AppSpacing.lg,
                              AppSpacing.xs,
                              AppSpacing.lg,
                              AppSpacing.sm,
                            ),
                            child: Align(
                              alignment: Alignment.centerLeft,
                              child: Text(
                                _isLocationLoading
                                    ? 'Finding your location and nearby restaurants…'
                                    : _selectedPlace == null
                                    ? hasRealNearbyPlaces
                                          ? '${displayedPlaces.length} restaurants and ${mapDeals.length} deals within ${(_nearbyRadiusMeters / 1000).toStringAsFixed(1)} km'
                                          : '${displayedPlaces.length} temporary pins while nearby locations sync'
                                    : hasRealNearbyPlaces
                                    ? 'Showing offers for the selected nearby restaurant'
                                    : 'Showing offers for the selected map pin',
                                style: AppText.caption,
                              ),
                            ),
                          ),
                          _activeMapFilters(),
                          Padding(
                            padding: const EdgeInsets.fromLTRB(16, 0, 16, 10),
                            child: Align(
                              alignment: Alignment.centerLeft,
                              child: SingleChildScrollView(
                                scrollDirection: Axis.horizontal,
                                child: Row(
                                  children: [
                                    _sheetControlChip(
                                      label: 'Distance',
                                      selected: _sheetSort == 'distance',
                                      onTap: () => _setSheetSort('distance'),
                                    ),
                                    _sheetControlChip(
                                      label: r'Protein/$',
                                      selected:
                                          _sheetSort == 'protein_per_dollar',
                                      onTap: () =>
                                          _setSheetSort('protein_per_dollar'),
                                    ),
                                    _sheetControlChip(
                                      label: 'Lean protein',
                                      selected:
                                          _sheetSort == 'protein_per_calorie',
                                      onTap: () =>
                                          _setSheetSort('protein_per_calorie'),
                                    ),
                                    _sheetControlChip(
                                      label: 'Value',
                                      selected: _sheetSort == 'value',
                                      onTap: () => _setSheetSort('value'),
                                    ),
                                    _sheetControlChip(
                                      label: 'Price',
                                      selected: _sheetSort == 'price',
                                      onTap: () => _setSheetSort('price'),
                                    ),
                                  ],
                                ),
                              ),
                            ),
                          ),
                          if (restaurantOptions.isNotEmpty)
                            Padding(
                              padding: const EdgeInsets.fromLTRB(16, 0, 16, 10),
                              child: SizedBox(
                                height: 38,
                                child: ListView(
                                  scrollDirection: Axis.horizontal,
                                  children: [
                                    _sheetControlChip(
                                      label: 'All restaurants',
                                      selected: _restaurantFilter == null,
                                      onTap: () => setState(() {
                                        _restaurantFilter = null;
                                        _selectedPlace = null;
                                      }),
                                    ),
                                    ...restaurantOptions.map(
                                      (restaurant) => _sheetControlChip(
                                        label: restaurant,
                                        selected:
                                            _restaurantFilter == restaurant,
                                        onTap: () => setState(() {
                                          _restaurantFilter = restaurant;
                                        }),
                                      ),
                                    ),
                                  ],
                                ),
                              ),
                            ),
                          if (availableTags.isNotEmpty)
                            Padding(
                              padding: const EdgeInsets.fromLTRB(
                                AppSpacing.lg,
                                0,
                                AppSpacing.lg,
                                AppSpacing.sm,
                              ),
                              child: Align(
                                alignment: Alignment.centerLeft,
                                child: Wrap(
                                  spacing: AppSpacing.sm,
                                  runSpacing: AppSpacing.sm,
                                  children: [
                                    for (final tag in availableTags)
                                      _sheetControlChip(
                                        label: tag,
                                        selected: _selectedDealTags.contains(
                                          tag,
                                        ),
                                        onTap: () => setState(() {
                                          if (!_selectedDealTags.remove(tag)) {
                                            _selectedDealTags.add(tag);
                                          }
                                        }),
                                      ),
                                  ],
                                ),
                              ),
                            ),
                          if (_isDealsLoading)
                            const Padding(
                              padding: EdgeInsets.symmetric(
                                horizontal: AppSpacing.lg,
                              ),
                              child: SkeletonDealCard(),
                            ),
                          if (_mapError != null)
                            Padding(
                              padding: const EdgeInsets.fromLTRB(
                                AppSpacing.lg,
                                AppSpacing.xs,
                                AppSpacing.lg,
                                0,
                              ),
                              child: _MapErrorNote(
                                message: _mapError!,
                                onRetry: () => _fetchTopDeals(),
                              ),
                            ),
                        ],
                      ),
                    ),
                    if (displayedPlaces.isEmpty && mapDeals.isEmpty)
                      SliverFillRemaining(
                        hasScrollBody: false,
                        child: EmptyState(
                          emoji: '🗺️',
                          title: 'Nothing here yet',
                          subtitle:
                              'No restaurants or deals matched inside this radius.',
                        ),
                      )
                    else
                      SliverToBoxAdapter(
                        child: Padding(
                          padding: const EdgeInsets.fromLTRB(16, 6, 16, 24),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              if (_selectedPlace == null &&
                                  displayedPlaces.isNotEmpty) ...[
                                Text(
                                  hasRealNearbyPlaces
                                      ? 'NEARBY RESTAURANTS'
                                      : 'RESTAURANT PINS',
                                  style: AppText.micro,
                                ),
                                const SizedBox(height: AppSpacing.sm),
                                ...displayedPlaces
                                    .take(8)
                                    .map((place) => _restaurantRow(place)),
                                const Divider(height: AppSpacing.xl),
                              ],
                              if (mapDeals.isEmpty)
                                Padding(
                                  padding: const EdgeInsets.only(
                                    top: AppSpacing.md,
                                  ),
                                  child: Text(
                                    _selectedPlace != null
                                        ? 'No deals matched this restaurant with the current filters.'
                                        : 'No deals matched your current nearby filters yet.',
                                    style: AppText.body.copyWith(
                                      color: AppColors.inkSecondary,
                                    ),
                                  ),
                                )
                              else ...[
                                // The numeral is a position in this list, so
                                // say what ordered it.
                                Text(
                                  '${mapDeals.length} deal${mapDeals.length == 1 ? '' : 's'} · sorted by ${_sheetSortLabel(_sheetSort).toLowerCase()}',
                                  style: AppText.caption,
                                ),
                                const SizedBox(height: AppSpacing.md),
                                CardGrid(
                                  children: [
                                    for (var i = 0; i < mapDeals.length; i++)
                                      DealCard(
                                        deal: mapDeals[i],
                                        rank: i + 1,
                                        mode: _rankMode,
                                        compact: true,
                                        onTap: () =>
                                            _openDealDetail(mapDeals[i]),
                                      ),
                                  ],
                                ),
                              ],
                              SizedBox(
                                height:
                                    MediaQuery.of(context).padding.bottom + 8,
                              ),
                            ],
                          ),
                        ),
                      ),
                  ],
                ),
              ),
            );
          },
        ),
      ],
    );
  }

  static const _destinations = [
    (icon: Icons.search, label: 'Search'),
    (icon: Icons.location_on, label: 'Map'),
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
        widget.enableMap
            ? _buildMapListPage()
            : const Center(child: Text('Map disabled for tests')),
        SavedFeedScreen(
          accessToken: widget.accessToken,
          apiService: _apiService,
          refreshToken: _savedFeedRefreshTick,
        ),
        MoreHubScreen(
          accessToken: widget.accessToken,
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
