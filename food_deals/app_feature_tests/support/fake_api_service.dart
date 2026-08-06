import 'dart:convert';

import 'package:food_deals/services/api_service.dart';

import 'fixture_loader.dart';

class FakeApiService extends ApiService {
  FakeApiService({
    this.loginToken = 'test-access-token',
    this.failLogin = false,
    this.failSignup = false,
    this.failTopDeals = false,
    this.failDetail = false,
    this.failBrands = false,
    this.failNearby = false,
    this.failTopItems = false,
    this.overrideTopDeals,
    this.overrideTopItems,
  }) : super(baseUrl: 'http://test.local');

  final String loginToken;
  final bool failLogin;
  final bool failSignup;
  final bool failTopDeals;
  final bool failDetail;
  final bool failBrands;
  final bool failNearby;
  final bool failTopItems;
  final List<DealSummary>? overrideTopDeals;
  final List<ItemSummary>? overrideTopItems;

  @override
  Future<String> login({
    required String email,
    required String password,
  }) async {
    if (failLogin) {
      throw Exception('Invalid login');
    }
    return loginToken;
  }

  @override
  Future<String?> signup({
    required String email,
    required String password,
  }) async {
    if (failSignup) {
      throw Exception('Signup failed');
    }
    return null;
  }

  @override
  Future<String> signInWithGoogle() async {
    return loginToken;
  }

  @override
  Future<List<BrandReference>> getBrands({required String accessToken}) async {
    if (failBrands) {
      throw Exception('Brands unavailable');
    }
    return (loadFixtureList(
      'brands.json',
    )).whereType<Map<String, dynamic>>().map(BrandReference.fromJson).toList();
  }

  @override
  Future<List<DealSummary>> getTopDeals({
    required String accessToken,
    required String food,
    required String metric,
    required int topN,
    required int offset,
    String? brandSlug,
  }) async {
    if (failTopDeals) {
      throw Exception('Deals unavailable');
    }
    if (overrideTopDeals != null) {
      return overrideTopDeals!;
    }
    final data = loadFixtureMap('top_deals.json');
    var deals = (data['results'] as List<dynamic>)
        .whereType<Map<String, dynamic>>()
        .map(DealSummary.fromJson)
        .toList();

    if (brandSlug != null && brandSlug.isNotEmpty) {
      deals = deals.where((deal) => deal.brandSlug == brandSlug).toList();
    }

    final loweredFood = food.trim().toLowerCase();
    if (loweredFood.isNotEmpty) {
      deals = deals.where((deal) {
        final haystack = [
          deal.title,
          deal.subtitle,
          deal.restaurant,
          deal.dealType,
        ].join(' ').toLowerCase();
        return haystack.contains(loweredFood);
      }).toList();
    }

    return deals;
  }

  @override
  Future<List<ItemSummary>> getTopItems({
    required String accessToken,
    required String food,
    required String metric,
    required int topN,
    required int offset,
    String? brandSlug,
    double? maxPrice,
    double? latitude,
    double? longitude,
    int? radiusMeters,
  }) async {
    if (failTopItems) {
      throw Exception('Items unavailable');
    }
    if (overrideTopItems != null) {
      return overrideTopItems!;
    }
    final data = loadFixtureMap('top_items.json');
    var items = (data['results'] as List<dynamic>)
        .whereType<Map<String, dynamic>>()
        .map(ItemSummary.fromJson)
        .toList();

    if (brandSlug != null && brandSlug.isNotEmpty) {
      items = items.where((item) => item.brandSlug == brandSlug).toList();
    }
    if (maxPrice != null) {
      items = items.where((item) => item.price <= maxPrice).toList();
    }

    final loweredFood = food.trim().toLowerCase();
    if (loweredFood.isNotEmpty) {
      items = items.where((item) {
        final haystack = [
          item.title,
          item.brandName,
          item.category ?? '',
          item.itemKind ?? '',
        ].join(' ').toLowerCase();
        return haystack.contains(loweredFood);
      }).toList();
    }

    return items;
  }

  @override
  Future<DealDetailResult> getDealDetail({
    required String accessToken,
    required String dealId,
    required String metric,
  }) async {
    if (failDetail) {
      throw Exception('Detail unavailable');
    }
    final data =
        jsonDecode(loadFixture('deal_detail.json')) as Map<String, dynamic>;
    return DealDetailResult.fromJson(data);
  }

  @override
  Future<List<NearbyPlace>> getNearbyRestaurants({
    required double latitude,
    required double longitude,
    required String accessToken,
    int radiusMeters = 4000,
    int limit = 25,
    String? keyword,
    List<String> brands = const [],
  }) async {
    if (failNearby) {
      throw Exception('Nearby unavailable');
    }
    final data = loadFixtureMap('nearby_restaurants.json');
    return (data['restaurants'] as List<dynamic>)
        .whereType<Map<String, dynamic>>()
        .map(
          (element) => NearbyPlace(
            name: (element['name'] ?? '').toString(),
            brand: (element['brand'] ?? '').toString(),
            brandSlug: (element['brand_slug'] as String?)?.trim(),
            hasDeals: element['has_deals'] == true,
            isPlaceholder: false,
            address: (element['address'] as String?)?.trim(),
            latitude: (element['latitude'] as num?)?.toDouble() ?? latitude,
            longitude: (element['longitude'] as num?)?.toDouble() ?? longitude,
          ),
        )
        .toList();
  }

  @override
  Future<UserProfile?> getMyProfile({required String accessToken}) async {
    return UserProfile(
      userId: 'user-1',
      username: 'aadit',
      displayName: 'Aadit',
      foodPreferences: const ['burger', 'chicken'],
      goal: 'high_protein',
      shareClaimedMeals: true,
    );
  }

  @override
  Future<List<Friendship>> getFriends({required String accessToken}) async {
    return const [];
  }

  @override
  Future<List<Friendship>> getFriendRequests({
    required String accessToken,
  }) async {
    return const [];
  }

  @override
  Future<List<SavedDeal>> getSavedDeals({
    required String accessToken,
    int limit = 50,
  }) async {
    return const [];
  }

  @override
  Future<List<FeedEvent>> getSocialFeed({
    required String accessToken,
    int limit = 50,
  }) async {
    return const [];
  }

  @override
  Future<List<ArchivedDeal>> getArchivedDeals({
    required String accessToken,
    int limit = 200,
  }) async {
    return const [];
  }
}
