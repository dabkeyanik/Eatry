import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';
import 'package:food_deals/constants.dart';
import 'package:food_deals/screens/deal_detail_screen.dart';
import 'package:food_deals/screens/onboarding_screen.dart';
import 'package:food_deals/services/delivery_app_linker.dart';
import 'package:food_deals/services/api_service.dart';
import 'package:geolocator/geolocator.dart';
import 'package:supabase_flutter/supabase_flutter.dart';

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
  final _searchController = TextEditingController(text: 'burger');

  int _selectedTab = 0;
  bool _isDealsLoading = false;
  bool _isLocationLoading = false;
  bool _hasLocationPermission = false;
  String? _searchError;
  String? _mapError;
  String _foodQuery = 'burger';
  late String _metric = widget.initialMetric ?? 'lean_protein';
  double _mapZoom = 13.2;
  int _nearbyRadiusMeters = 4000;
  String _lastNearbyFetchKey = '';
  bool _isNearbyRefreshInFlight = false;
  List<DealSummary> _deals = [];
  List<NearbyPlace> _nearbyRestaurants = [];
  List<BrandReference> _trackedBrands = [];
  LatLng _mapCenter = const LatLng(40.741, -73.989);
  int _heroIndex = 1;
  GoogleMapController? _mapController;
  final DraggableScrollableController _sheetController =
      DraggableScrollableController();
  NearbyPlace? _selectedPlace;

  final List<String> _heroImages = const ['assets/food.jpg'];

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
    await _fetchTopDeals();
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
      _hasLocationPermission = false;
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

      final hasPermission =
          permission == LocationPermission.whileInUse ||
          permission == LocationPermission.always;

      final position = await Geolocator.getCurrentPosition(
        locationSettings: const LocationSettings(
          accuracy: LocationAccuracy.medium,
        ),
      );

      final center = LatLng(position.latitude, position.longitude);
      const initialZoom = 11.5;
      final radiusMeters = _radiusFromZoom(
        zoom: initialZoom,
        latitude: center.latitude,
      );
      _mapZoom = initialZoom;

      final places = await _apiService.getNearbyRestaurants(
        latitude: position.latitude,
        longitude: position.longitude,
        accessToken: widget.accessToken,
        radiusMeters: radiusMeters,
        keyword: _foodQuery,
        brands: _trackedBrands.map((brand) => brand.name).toList(),
      );

      if (!mounted) {
        return;
      }

      setState(() {
        _hasLocationPermission = hasPermission;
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

      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (!mounted || _mapController == null) {
          return;
        }
        _mapController!.animateCamera(
          CameraUpdate.newCameraPosition(
            CameraPosition(target: center, zoom: initialZoom),
          ),
        );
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

  Future<void> _fetchTopDeals({String? brandSlug, String? foodOverride}) async {
    setState(() {
      _isDealsLoading = true;
      _searchError = null;
    });

    try {
      final effectiveFood = foodOverride ?? _foodQuery;
      final deals = await _apiService.getTopDeals(
        accessToken: widget.accessToken,
        food: effectiveFood,
        metric: _metric,
        topN: 20,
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
      setState(() {
        _searchError = e.toString().replaceFirst('Exception: ', '');
      });
    } finally {
      if (mounted) {
        setState(() {
          _isDealsLoading = false;
        });
      }
    }
  }

  void _onSearchSubmitted(String value) {
    final query = value.trim();
    if (query.isEmpty) {
      return;
    }
    setState(() {
      _foodQuery = query;
      _selectedPlace = null;
    });
    _fetchTopDeals();
    _refreshNearbyForCamera(force: true);
  }

  int _radiusFromZoom({required double zoom, required double latitude}) {
    final widthPx = MediaQuery.of(context).size.width;
    final metersPerPixel =
        156543.03392 * math.cos(latitude * math.pi / 180) / math.pow(2, zoom);
    final estimated = (metersPerPixel * widthPx * 0.65).round();
    return estimated.clamp(4000, 20000);
  }

  String _nearbyFetchKey(LatLng center, int radiusMeters) {
    return '${center.latitude.toStringAsFixed(4)}|${center.longitude.toStringAsFixed(4)}|$radiusMeters|${_foodQuery.toLowerCase()}';
  }

  LatLng _boundsCenter(LatLngBounds bounds) {
    final ne = bounds.northeast;
    final sw = bounds.southwest;
    return LatLng(
      (ne.latitude + sw.latitude) / 2,
      (ne.longitude + sw.longitude) / 2,
    );
  }

  int _radiusFromBounds(LatLng center, LatLngBounds bounds) {
    final ne = bounds.northeast;
    final meters = Geolocator.distanceBetween(
      center.latitude,
      center.longitude,
      ne.latitude,
      ne.longitude,
    );
    return meters.round().clamp(4000, 20000);
  }

  Future<void> _refreshNearbyForCamera({bool force = false}) async {
    if (!mounted || _isNearbyRefreshInFlight) {
      return;
    }

    var center = _mapCenter;
    var radiusMeters = _radiusFromZoom(
      zoom: _mapZoom,
      latitude: _mapCenter.latitude,
    );

    if (_mapController != null) {
      try {
        final bounds = await _mapController!.getVisibleRegion();
        center = _boundsCenter(bounds);
        radiusMeters = _radiusFromBounds(center, bounds);
      } catch (_) {
        // Fall back to camera target math if visible region lookup fails.
      }
    }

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
        brands: _trackedBrands.map((brand) => brand.name).toList(),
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
    if (_metric == metric) {
      return;
    }
    setState(() {
      _metric = metric;
    });
    _fetchTopDeals();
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
    });

    if (_sheetController.isAttached && _sheetController.size < 0.5) {
      await _sheetController.animateTo(
        0.58,
        duration: const Duration(milliseconds: 220),
        curve: Curves.easeOutCubic,
      );
    }

    final brandOrName = place.brand.isNotEmpty ? place.brand : place.name;
    await _fetchTopDeals(
      brandSlug: _brandSlugForPlace(place),
      foodOverride: brandOrName,
    );
  }

  void _clearSelectedPlace() {
    if (_selectedPlace == null) {
      return;
    }
    setState(() {
      _selectedPlace = null;
    });
    _fetchTopDeals();
  }

  String? _platformForDeal(DealSummary deal) {
    final platformSlug = (deal.platformSlug ?? '').toLowerCase();
    if (platformSlug.contains('doordash')) {
      return 'doordash';
    }
    if (platformSlug.contains('uber')) {
      return 'ubereats';
    }

    final app = deal.app.toLowerCase();
    if (app.contains('door')) {
      return 'doordash';
    }
    if (app.contains('uber')) {
      return 'ubereats';
    }
    return null;
  }

  String _slugifyStoreName(String name) {
    return name
        .toLowerCase()
        .replaceAll(RegExp(r'[^a-z0-9\s-]'), '')
        .trim()
        .replaceAll(RegExp(r'\s+'), '-');
  }

  Future<void> _openDealFromFeed(DealSummary deal) async {
    final platform = _platformForDeal(deal);
    if (platform == null) {
      if (!mounted) {
        return;
      }
      Navigator.push(
        context,
        MaterialPageRoute(
          builder: (_) => DealDetailScreen(
            deal: deal,
            accessToken: widget.accessToken,
            metric: _metric,
            apiService: _apiService,
          ),
        ),
      );
      return;
    }

    final storeData = <String, dynamic>{
      'listingUrl': deal.listingUrl,
      'storeUuid': deal.storeExternalId,
      'storeSlug': _slugifyStoreName(deal.restaurant),
      'itemSlug': _slugifyStoreName(deal.title),
    };

    final launched = await DeliveryAppLinker.openStore(
      platform: platform,
      storeData: storeData,
    );

    if (!mounted) {
      return;
    }

    if (!launched) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text(
            'Could not open provider app/link for this deal. Showing details instead.',
          ),
        ),
      );
      Navigator.push(
        context,
        MaterialPageRoute(
          builder: (_) => DealDetailScreen(
            deal: deal,
            accessToken: widget.accessToken,
            metric: _metric,
            apiService: _apiService,
          ),
        ),
      );
    }
  }

  List<DealSummary> _mapDeals() {
    if (_selectedPlace != null) {
      return _deals;
    }

    if (_nearbyRestaurants.isEmpty) {
      return _deals;
    }

    final nearbyWithDeals = _nearbyRestaurants
        .where((p) => p.hasDeals)
        .toList();

    if (nearbyWithDeals.isEmpty) {
      return _deals;
    }

    final nearbyBrandsOrNames = nearbyWithDeals
        .map((p) => (p.brand.isNotEmpty ? p.brand : p.name).toLowerCase())
        .toList();

    final matched = _deals.where((deal) {
      final restaurant = deal.restaurant.toLowerCase();
      return nearbyBrandsOrNames.any(
        (name) => restaurant.contains(name) || name.contains(restaurant),
      );
    }).toList();

    return matched.isNotEmpty ? matched : _deals;
  }

  Widget _buildTopSearchBar() {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 2),
      decoration: BoxDecoration(
        color: white,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: textfieldColor, width: 1.6),
      ),
      child: TextField(
        controller: _searchController,
        onSubmitted: _onSearchSubmitted,
        decoration: const InputDecoration(
          icon: Icon(Icons.search),
          hintText: 'Search burger, chicken...',
          border: InputBorder.none,
        ),
      ),
    );
  }

  Widget _buildYelpStyleFilterStrip() {
    Widget filterChip(
      String label, {
      bool selected = false,
      VoidCallback? onTap,
    }) {
      return Container(
        margin: const EdgeInsets.only(right: 8),
        child: InkWell(
          onTap: onTap,
          borderRadius: BorderRadius.circular(18),
          child: Container(
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
            decoration: BoxDecoration(
              color: selected ? primary.withValues(alpha: 0.18) : white,
              borderRadius: BorderRadius.circular(18),
              border: Border.all(color: textfieldColor, width: 1.2),
            ),
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                if (selected)
                  Padding(
                    padding: const EdgeInsets.only(right: 6),
                    child: Icon(Icons.check, size: 16, color: primary),
                  ),
                Text(
                  label,
                  style: body.copyWith(
                    fontSize: 13,
                    fontWeight: FontWeight.w600,
                    color: selected ? primary : Colors.black87,
                  ),
                ),
              ],
            ),
          ),
        ),
      );
    }

    return SingleChildScrollView(
      scrollDirection: Axis.horizontal,
      child: Row(
        children: [
          filterChip('Sort'),
          filterChip('Nearby', selected: true),
          filterChip(
            'Value',
            selected: _metric == 'protein',
            onTap: () => _setMetric('protein'),
          ),
          filterChip(
            r'Protein/$',
            selected: _metric == 'protein',
            onTap: () => _setMetric('protein'),
          ),
          filterChip(
            'Protein/Cal',
            selected: _metric == 'lean_protein',
            onTap: () => _setMetric('lean_protein'),
          ),
          filterChip(
            r'Calories/$',
            selected: _metric == 'calories',
            onTap: () => _setMetric('calories'),
          ),
        ],
      ),
    );
  }

  Widget _buildDealCard(DealSummary deal, {VoidCallback? onTap}) {
    final calorieText = deal.calories != null
        ? deal.calories!.toStringAsFixed(0)
        : '--';
    final proteinText = deal.proteinG != null
        ? '${deal.proteinG!.toStringAsFixed(0)}g'
        : '--';
    final costPerCal =
        deal.caloriesPerDollar != null && deal.caloriesPerDollar! > 0
        ? (1 / deal.caloriesPerDollar!).toStringAsFixed(3)
        : '--';
    final costPerProtein = deal.costPerProteinG != null
        ? deal.costPerProteinG!.toStringAsFixed(2)
        : '--';
    final regularPrice = deal.regularPrice ?? (deal.price * 1.25);
    final badges = <Widget>[
      Chip(
        label: Text(
          '#${deal.overallRank} overall',
          style: body.copyWith(color: const Color(0xFF7E22CE)),
        ),
        side: const BorderSide(color: Color(0xFFE9D5FF)),
        backgroundColor: const Color(0xFFF5F3FF),
      ),
    ];
    if (deal.requiresApp) {
      badges.add(
        Chip(
          label: Text(
            'App required',
            style: body.copyWith(color: Colors.black87),
          ),
          backgroundColor: const Color(0xFFECECEC),
        ),
      );
    }
    if (deal.requiresLoyalty) {
      badges.add(
        Chip(
          label: Text('Rewards', style: body.copyWith(color: Colors.black87)),
          backgroundColor: const Color(0xFFECECEC),
        ),
      );
    }

    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(20),
      child: Container(
        margin: const EdgeInsets.only(bottom: 14),
        padding: const EdgeInsets.all(16),
        decoration: BoxDecoration(
          color: const Color(0xFFF7F7F7),
          borderRadius: BorderRadius.circular(20),
          border: Border.all(color: const Color(0xFFE1E1E1), width: 1.2),
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Container(
                  height: 58,
                  width: 58,
                  decoration: BoxDecoration(
                    color: textfieldColor.withValues(alpha: 0.45),
                    borderRadius: BorderRadius.circular(16),
                  ),
                  alignment: Alignment.center,
                  child: const Text('🍔', style: TextStyle(fontSize: 28)),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        deal.restaurant,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: h2.copyWith(fontSize: 22, color: Colors.black87),
                      ),
                      const SizedBox(height: 2),
                      Text(
                        '#${deal.brandRank} in ${deal.restaurant}',
                        style: body.copyWith(
                          color: Colors.green.shade700,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                    ],
                  ),
                ),
                Column(
                  crossAxisAlignment: CrossAxisAlignment.end,
                  children: [
                    Text(
                      '\$${deal.price.toStringAsFixed(2)}',
                      style: h2.copyWith(
                        fontSize: 20,
                        color: const Color(0xFFF97316),
                      ),
                    ),
                    Text(
                      '\$${regularPrice.toStringAsFixed(2)}',
                      style: body.copyWith(
                        color: Colors.black45,
                        decoration: TextDecoration.lineThrough,
                      ),
                    ),
                  ],
                ),
              ],
            ),
            const SizedBox(height: 12),
            Text(
              deal.title,
              maxLines: 2,
              overflow: TextOverflow.ellipsis,
              style: h2.copyWith(fontSize: 18, color: Colors.black87),
            ),
            const SizedBox(height: 6),
            if (deal.subtitle != deal.title)
              Padding(
                padding: const EdgeInsets.only(bottom: 8),
                child: Text(
                  deal.subtitle,
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                  style: body.copyWith(color: Colors.black54),
                ),
              ),
            Wrap(spacing: 8, children: badges),
            const SizedBox(height: 10),
            const Divider(height: 1),
            const SizedBox(height: 10),
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                _stat('Calories', calorieText),
                _stat('Protein', proteinText),
                _stat('\$/Cal', costPerCal == '--' ? '--' : '$costPerCal¢'),
                _stat(
                  '\$/Protein',
                  costPerProtein == '--' ? '--' : '$costPerProtein¢',
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildFeedCard({
    required String userName,
    required String message,
    VoidCallback? onTap,
  }) {
    return Container(
      margin: const EdgeInsets.only(bottom: 10),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: white,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: textfieldColor, width: 1.2),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const CircleAvatar(
                radius: 16,
                child: Icon(Icons.person, size: 18),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  '$userName $message',
                  style: body.copyWith(fontWeight: FontWeight.w600),
                ),
              ),
            ],
          ),
          const SizedBox(height: 10),
          Row(
            children: [
              Container(
                height: 76,
                width: 96,
                alignment: Alignment.center,
                decoration: BoxDecoration(
                  color: textfieldColor.withValues(alpha: 0.25),
                  borderRadius: BorderRadius.circular(8),
                  border: Border.all(color: textfieldColor),
                ),
                child: Text(
                  'Deal Image',
                  style: body.copyWith(fontWeight: FontWeight.w700),
                ),
              ),
              const SizedBox(width: 12),
              TextButton(
                onPressed: onTap,
                child: Text(
                  'Go to Deal',
                  style: body.copyWith(
                    fontSize: 16,
                    color: Colors.black87,
                    fontWeight: FontWeight.w700,
                  ),
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }

  Widget _stat(String label, String value) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(label, style: body.copyWith(color: Colors.black54)),
        const SizedBox(height: 2),
        Text(value, style: h2.copyWith(fontSize: 16, color: Colors.black87)),
      ],
    );
  }

  Widget _buildSearchHomePage() {
    return SafeArea(
      child: Column(
        children: [
          SizedBox(
            height: 250,
            child: Stack(
              clipBehavior: Clip.none,
              children: [
                Positioned.fill(
                  child: PageView.builder(
                    itemCount: _heroImages.length,
                    onPageChanged: (index) {
                      setState(() {
                        _heroIndex = index;
                      });
                    },
                    itemBuilder: (context, index) {
                      return Stack(
                        fit: StackFit.expand,
                        children: [
                          Image.asset(_heroImages[index], fit: BoxFit.cover),
                          Container(
                            decoration: BoxDecoration(
                              gradient: LinearGradient(
                                begin: Alignment.topCenter,
                                end: Alignment.bottomCenter,
                                colors: [
                                  Colors.black.withValues(alpha: 0.25),
                                  Colors.black.withValues(alpha: 0.45),
                                ],
                              ),
                            ),
                          ),
                        ],
                      );
                    },
                  ),
                ),
                Positioned(
                  left: 16,
                  top: 10,
                  child: Text(
                    'Net\nFood',
                    style: h2.copyWith(fontSize: 18, color: white, height: 1),
                  ),
                ),
                Positioned(
                  right: 10,
                  top: 6,
                  child: IconButton(
                    onPressed: _logout,
                    icon: const Icon(Icons.logout, color: white),
                  ),
                ),
                Positioned.fill(
                  child: Column(
                    mainAxisAlignment: MainAxisAlignment.center,
                    children: [
                      Text(
                        'top deals',
                        style: h2.copyWith(fontSize: 56, color: white),
                      ),
                      const SizedBox(height: 12),
                      Row(
                        mainAxisAlignment: MainAxisAlignment.center,
                        children: [
                          Icon(
                            _heroIndex == 0
                                ? Icons.circle
                                : Icons.circle_outlined,
                            size: 10,
                            color: white,
                          ),
                          const SizedBox(width: 8),
                          Icon(
                            _heroIndex == 1
                                ? Icons.circle
                                : Icons.circle_outlined,
                            size: 10,
                            color: white,
                          ),
                          const SizedBox(width: 8),
                          const Icon(
                            Icons.circle_outlined,
                            size: 10,
                            color: white,
                          ),
                        ],
                      ),
                    ],
                  ),
                ),
                Positioned(
                  left: 16,
                  right: 16,
                  bottom: -28,
                  child: _buildTopSearchBar(),
                ),
              ],
            ),
          ),
          Expanded(
            child: ListView(
              padding: const EdgeInsets.fromLTRB(16, 38, 16, 8),
              children: [
                Text(
                  'Sort by',
                  style: h2.copyWith(fontSize: 30, color: Colors.black87),
                ),
                const SizedBox(height: 8),
                _buildYelpStyleFilterStrip(),
                const SizedBox(height: 12),
                Row(
                  children: [
                    Text(
                      'Friends',
                      style: h2.copyWith(fontSize: 22, color: Colors.black87),
                    ),
                    const SizedBox(width: 14),
                    Text(
                      'Feed',
                      style: h2.copyWith(fontSize: 22, color: Colors.black54),
                    ),
                  ],
                ),
                const SizedBox(height: 8),
                _buildFeedCard(
                  userName: 'Dave',
                  message: 'saved \$5 at McD\'s',
                  onTap: _deals.isNotEmpty
                      ? () => _openDealFromFeed(_deals.first)
                      : null,
                ),
                _buildFeedCard(
                  userName: 'Mina',
                  message: 'shared a new burger deal near SoHo',
                  onTap: _deals.length > 1
                      ? () => _openDealFromFeed(_deals[1])
                      : null,
                ),
                const SizedBox(height: 10),
                if (_searchError != null)
                  Padding(
                    padding: const EdgeInsets.only(bottom: 8),
                    child: Text(
                      _searchError!,
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                      style: body.copyWith(color: Colors.red),
                    ),
                  ),
                if (_isDealsLoading)
                  const Padding(
                    padding: EdgeInsets.only(bottom: 10),
                    child: LinearProgressIndicator(color: primary),
                  ),
                if (_deals.isEmpty)
                  Padding(
                    padding: const EdgeInsets.symmetric(vertical: 16),
                    child: Center(
                      child: Text(
                        'Social feed placeholder is ready. Deals will connect to feed interactions later.',
                        style: body.copyWith(color: Colors.black54),
                        textAlign: TextAlign.center,
                      ),
                    ),
                  ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildMapListPage() {
    final topInset = MediaQuery.of(context).padding.top;

    final markers = <Marker>{
      ..._nearbyRestaurants.map((place) {
        final markerId = 'place-${place.latitude}-${place.longitude}';
        return Marker(
          markerId: MarkerId(markerId),
          position: LatLng(place.latitude, place.longitude),
          infoWindow: InfoWindow(
            title: place.brand.isNotEmpty ? place.brand : place.name,
            snippet:
                place.address ??
                '${place.latitude.toStringAsFixed(4)}, ${place.longitude.toStringAsFixed(4)}',
          ),
          onTap: () => _onMarkerSelected(place),
        );
      }).toSet(),
    };

    return Stack(
      children: [
        Positioned.fill(
          child: GoogleMap(
            onMapCreated: (controller) {
              _mapController = controller;
            },
            initialCameraPosition: CameraPosition(
              target: LatLng(_mapCenter.latitude, _mapCenter.longitude),
              zoom: 11.5,
            ),
            markers: markers,
            myLocationEnabled: _hasLocationPermission,
            myLocationButtonEnabled: _hasLocationPermission,
            onCameraMove: (position) {
              final nextCenter = LatLng(
                position.target.latitude,
                position.target.longitude,
              );
              final nextZoom = position.zoom;
              if (nextCenter.latitude != _mapCenter.latitude ||
                  nextCenter.longitude != _mapCenter.longitude ||
                  nextZoom != _mapZoom) {
                _mapCenter = nextCenter;
                _mapZoom = nextZoom;
              }
            },
            onCameraIdle: () {
              _refreshNearbyForCamera();
            },
            mapType: MapType.normal,
          ),
        ),
        Positioned(
          left: 16,
          right: 64,
          top: topInset + 8,
          child: _buildTopSearchBar(),
        ),
        Positioned(
          right: 16,
          bottom: 420,
          child: FloatingActionButton.small(
            heroTag: 'recenter-map-btn',
            backgroundColor: white,
            onPressed: _loadLocationAndNearbyPlaces,
            child: const Icon(Icons.my_location, color: Colors.black87),
          ),
        ),
        DraggableScrollableSheet(
          controller: _sheetController,
          initialChildSize: 0.52,
          minChildSize: 0.1,
          maxChildSize: 0.95,
          snap: true,
          snapSizes: const [0.1, 0.52, 0.95],
          builder: (context, scrollController) {
            final mapDeals = _mapDeals();
            return Container(
              decoration: const BoxDecoration(
                color: Color(0xFFF7F3FB),
                borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
              ),
              child: Column(
                children: [
                  const SizedBox(height: 10),
                  Container(
                    width: 52,
                    height: 5,
                    decoration: BoxDecoration(
                      color: Colors.black26,
                      borderRadius: BorderRadius.circular(10),
                    ),
                  ),
                  Padding(
                    padding: const EdgeInsets.fromLTRB(16, 10, 16, 0),
                    child: Row(
                      children: [
                        Text(
                          _selectedPlace == null
                              ? 'Restaurants Nearby'
                              : 'Deals for ${_selectedPlace!.brand}',
                          style: body.copyWith(fontWeight: FontWeight.w700),
                        ),
                        const SizedBox(width: 8),
                        Expanded(
                          child: Container(height: 2, color: Colors.black26),
                        ),
                        if (_selectedPlace != null)
                          TextButton(
                            onPressed: _clearSelectedPlace,
                            child: Text(
                              'Show all',
                              style: body.copyWith(
                                color: Colors.black87,
                                fontWeight: FontWeight.w700,
                              ),
                            ),
                          ),
                      ],
                    ),
                  ),
                  Padding(
                    padding: const EdgeInsets.fromLTRB(16, 8, 16, 8),
                    child: Align(
                      alignment: Alignment.centerLeft,
                      child: Text(
                        _isLocationLoading
                            ? 'Finding your location and nearby restaurants...'
                            : _selectedPlace == null
                            ? '${_nearbyRestaurants.length} nearby restaurants found within ${(_nearbyRadiusMeters / 1000).toStringAsFixed(1)} km'
                            : 'Showing offers for the selected map pin',
                        style: body.copyWith(color: Colors.black54),
                      ),
                    ),
                  ),
                  if (_isDealsLoading)
                    const Padding(
                      padding: EdgeInsets.symmetric(horizontal: 16),
                      child: LinearProgressIndicator(color: primary),
                    ),
                  if (_mapError != null)
                    Padding(
                      padding: const EdgeInsets.fromLTRB(16, 6, 16, 0),
                      child: Text(
                        _mapError!,
                        maxLines: 3,
                        overflow: TextOverflow.ellipsis,
                        style: body.copyWith(color: Colors.red),
                      ),
                    ),
                  Expanded(
                    child: (_nearbyRestaurants.isEmpty && mapDeals.isEmpty)
                        ? Center(
                            child: Padding(
                              padding: const EdgeInsets.symmetric(
                                horizontal: 24,
                              ),
                              child: Text(
                                'No matching restaurants or deals found here yet.',
                                style: body.copyWith(color: Colors.black54),
                                textAlign: TextAlign.center,
                              ),
                            ),
                          )
                        : ListView(
                            controller: scrollController,
                            padding: const EdgeInsets.fromLTRB(16, 6, 16, 30),
                            children: [
                              if (_selectedPlace == null &&
                                  _nearbyRestaurants.isNotEmpty)
                                ..._nearbyRestaurants
                                    .take(8)
                                    .map(
                                      (place) => ListTile(
                                        onTap: () => _onMarkerSelected(place),
                                        contentPadding: EdgeInsets.zero,
                                        leading: const Icon(
                                          Icons.fastfood,
                                          color: primary,
                                        ),
                                        title: Text(
                                          place.brand.isNotEmpty
                                              ? '${place.brand} • ${place.name}'
                                              : place.name,
                                          style: body.copyWith(
                                            fontWeight: FontWeight.w700,
                                          ),
                                        ),
                                        subtitle: Text(
                                          (place.address != null &&
                                                  place.address!
                                                      .trim()
                                                      .isNotEmpty)
                                              ? place.address!
                                              : '${place.latitude.toStringAsFixed(4)}, ${place.longitude.toStringAsFixed(4)}',
                                          style: body.copyWith(
                                            color: Colors.black54,
                                          ),
                                        ),
                                      ),
                                    ),
                              if (_selectedPlace == null &&
                                  _nearbyRestaurants.isNotEmpty)
                                const Divider(height: 24),
                              if (_selectedPlace != null)
                                Padding(
                                  padding: const EdgeInsets.only(bottom: 8),
                                  child: Text(
                                    'Selected: ${_selectedPlace!.name}',
                                    style: body.copyWith(
                                      fontWeight: FontWeight.w700,
                                      color: Colors.black87,
                                    ),
                                  ),
                                ),
                              if (mapDeals.isEmpty)
                                Padding(
                                  padding: const EdgeInsets.only(top: 12),
                                  child: Text(
                                    'No deals found for this restaurant yet.',
                                    style: body.copyWith(color: Colors.black54),
                                  ),
                                ),
                              ...mapDeals.map(
                                (deal) => _buildDealCard(
                                  deal,
                                  onTap: () {
                                    Navigator.push(
                                      context,
                                      MaterialPageRoute(
                                        builder: (_) => DealDetailScreen(
                                          deal: deal,
                                          accessToken: widget.accessToken,
                                          metric: _metric,
                                        ),
                                      ),
                                    );
                                  },
                                ),
                              ),
                            ],
                          ),
                  ),
                ],
              ),
            );
          },
        ),
      ],
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: const Color(0xFFF7F3FB),
      body: IndexedStack(
        index: _selectedTab,
        children: [
          _buildSearchHomePage(),
          widget.enableMap
              ? _buildMapListPage()
              : const Center(child: Text('Map disabled for tests')),
          const Center(child: Text('Saved (placeholder)')),
          const Center(child: Text('More (placeholder)')),
        ],
      ),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _selectedTab,
        indicatorColor: primary.withValues(alpha: 0.2),
        onDestinationSelected: (index) {
          setState(() {
            _selectedTab = index;
          });
        },
        destinations: const [
          NavigationDestination(icon: Icon(Icons.search), label: 'Search'),
          NavigationDestination(icon: Icon(Icons.location_on), label: 'Map'),
          NavigationDestination(
            icon: Icon(Icons.bookmark_border),
            label: 'Saved',
          ),
          NavigationDestination(icon: Icon(Icons.menu), label: 'More'),
        ],
      ),
    );
  }
}
