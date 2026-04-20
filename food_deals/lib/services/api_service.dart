import 'dart:async';
import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;
import 'package:supabase_flutter/supabase_flutter.dart';
import 'package:url_launcher/url_launcher.dart';

class DealSummary {
  DealSummary({
    required this.dealId,
    required this.optionId,
    required this.title,
    required this.brandSlug,
    required this.restaurant,
    required this.dealType,
    required this.requiresApp,
    required this.requiresLoyalty,
    required this.app,
    required this.platformSlug,
    required this.storeExternalId,
    required this.listingUrl,
    required this.price,
    required this.regularPrice,
    required this.savings,
    required this.calories,
    required this.proteinG,
    required this.valueScore,
    required this.proteinPerDollar,
    required this.proteinPerCalorie,
    required this.caloriesPerDollar,
    required this.overallRank,
    required this.brandRank,
    required this.optionLabel,
  });

  final String dealId;
  final String optionId;
  final String title;
  final String brandSlug;
  final String restaurant;
  final String dealType;
  final bool requiresApp;
  final bool requiresLoyalty;
  final String app;
  final String? platformSlug;
  final String? storeExternalId;
  final String? listingUrl;
  final double price;
  final double? regularPrice;
  final double? savings;
  final double? calories;
  final double? proteinG;
  final double? valueScore;
  final double? proteinPerDollar;
  final double? proteinPerCalorie;
  final double? caloriesPerDollar;
  final int overallRank;
  final int brandRank;
  final String? optionLabel;

  String get subtitle =>
      optionLabel?.trim().isNotEmpty == true ? optionLabel! : title;

  double? get costPerProteinG {
    if (proteinPerDollar == null || proteinG == null || proteinG == 0) {
      return null;
    }
    return price / proteinG!;
  }

  factory DealSummary.fromJson(Map<String, dynamic> json) {
    final brand = (json['brand'] as Map<String, dynamic>? ?? const {});
    final metrics = (json['metrics'] as Map<String, dynamic>? ?? const {});
    final ranks = (json['ranks'] as Map<String, dynamic>? ?? const {});
    final dealId = (json['deal_id'] ?? json['id'] ?? json['rank'] ?? '')
        .toString();
    final optionId = (json['option_id'] ?? json['optionId'] ?? dealId)
        .toString();
    final title = (json['title'] ?? json['raw_title'] ?? json['item'] ?? '')
        .toString();
    final brandSlug = (brand['slug'] ?? json['brand_slug'] ?? '').toString();
    final restaurant =
        (brand['name'] ?? json['restaurant'] ?? json['brand'] ?? '').toString();
    final dealType = (json['deal_type'] ?? '').toString();
    final app = (json['app'] ?? '').toString();
    final platformSlug = (json['platform_slug'] ?? json['platformSlug'])
        ?.toString()
        .trim();
    final storeExternalId =
        (json['store_external_id'] ?? json['storeExternalId'])
            ?.toString()
            .trim();
    final listingUrl = (json['listing_url'] ?? json['listingUrl'])
        ?.toString()
        .trim();

    final price =
        (json['price'] as num?)?.toDouble() ??
        (json['out_of_pocket'] as num?)?.toDouble() ??
        0;
    final regularPrice = (json['regular_price'] as num?)?.toDouble();
    final savings = (json['savings'] as num?)?.toDouble();
    final calories =
        (json['calories'] as num?)?.toDouble() ??
        (json['total_calories'] as num?)?.toDouble();
    final proteinG =
        (json['protein_g'] as num?)?.toDouble() ??
        (json['total_protein_g'] as num?)?.toDouble();

    double? valueScore = (json['value_score'] as num?)?.toDouble();
    if (valueScore == null && savings != null && price > 0) {
      valueScore = savings / price;
    }

    return DealSummary(
      dealId: dealId,
      optionId: optionId,
      title: title,
      brandSlug: brandSlug,
      restaurant: restaurant,
      dealType: dealType,
      requiresApp: json['requires_app'] == true,
      requiresLoyalty: json['requires_loyalty'] == true,
      app: app,
      platformSlug: platformSlug?.isNotEmpty == true ? platformSlug : null,
      storeExternalId: storeExternalId?.isNotEmpty == true
          ? storeExternalId
          : null,
      listingUrl: listingUrl?.isNotEmpty == true ? listingUrl : null,
      price: price,
      regularPrice: regularPrice,
      savings: savings,
      calories: calories,
      proteinG: proteinG,
      valueScore: valueScore,
      proteinPerDollar:
          (metrics['protein_per_dollar'] as num?)?.toDouble() ??
          (json['protein_per_dollar'] as num?)?.toDouble(),
      proteinPerCalorie:
          (metrics['protein_per_calorie'] as num?)?.toDouble() ??
          (json['protein_per_calorie'] as num?)?.toDouble(),
      caloriesPerDollar:
          (metrics['calories_per_dollar'] as num?)?.toDouble() ??
          (json['calories_per_dollar'] as num?)?.toDouble(),
      overallRank:
          (ranks['overall'] as num?)?.toInt() ??
          (json['overall_rank'] as num?)?.toInt() ??
          (json['rank'] as num?)?.toInt() ??
          0,
      brandRank:
          (ranks['brand'] as num?)?.toInt() ??
          (json['brand_rank'] as num?)?.toInt() ??
          0,
      optionLabel: (json['option_label'] as String?)?.trim(),
    );
  }
}

class DealOptionResult {
  DealOptionResult({
    required this.optionId,
    required this.optionLabel,
    required this.price,
    required this.regularPrice,
    required this.savings,
    required this.calories,
    required this.proteinG,
    required this.proteinPerDollar,
    required this.proteinPerCalorie,
    required this.caloriesPerDollar,
    required this.overallRank,
    required this.brandRank,
    required this.items,
  });

  final String optionId;
  final String? optionLabel;
  final double? price;
  final double? regularPrice;
  final double? savings;
  final double? calories;
  final double? proteinG;
  final double? proteinPerDollar;
  final double? proteinPerCalorie;
  final double? caloriesPerDollar;
  final int overallRank;
  final int brandRank;
  final List<DealOptionItem> items;

  factory DealOptionResult.fromJson(Map<String, dynamic> json) {
    final metrics = (json['metrics'] as Map<String, dynamic>? ?? const {});
    final ranks = (json['ranks'] as Map<String, dynamic>? ?? const {});
    return DealOptionResult(
      optionId: (json['option_id'] ?? '').toString(),
      optionLabel: (json['option_label'] as String?)?.trim(),
      price: (json['out_of_pocket'] as num?)?.toDouble(),
      regularPrice: (json['regular_price'] as num?)?.toDouble(),
      savings: (json['savings'] as num?)?.toDouble(),
      calories: (json['total_calories'] as num?)?.toDouble(),
      proteinG: (json['total_protein_g'] as num?)?.toDouble(),
      proteinPerDollar: (metrics['protein_per_dollar'] as num?)?.toDouble(),
      proteinPerCalorie: (metrics['protein_per_calorie'] as num?)?.toDouble(),
      caloriesPerDollar: (metrics['calories_per_dollar'] as num?)?.toDouble(),
      overallRank: (ranks['overall'] as num?)?.toInt() ?? 0,
      brandRank: (ranks['brand'] as num?)?.toInt() ?? 0,
      items: (json['items'] as List<dynamic>? ?? [])
          .whereType<Map<String, dynamic>>()
          .map(DealOptionItem.fromJson)
          .toList(),
    );
  }
}

class DealOptionItem {
  DealOptionItem({
    required this.name,
    required this.role,
    required this.quantity,
    required this.unitPrice,
    required this.calories,
    required this.proteinG,
  });

  final String name;
  final String role;
  final int quantity;
  final double? unitPrice;
  final double? calories;
  final double? proteinG;

  factory DealOptionItem.fromJson(Map<String, dynamic> json) {
    return DealOptionItem(
      name: (json['name'] ?? '').toString(),
      role: (json['role'] ?? '').toString(),
      quantity: (json['quantity'] as num?)?.toInt() ?? 1,
      unitPrice: (json['unit_price'] as num?)?.toDouble(),
      calories: (json['calories'] as num?)?.toDouble(),
      proteinG: (json['protein_g'] as num?)?.toDouble(),
    );
  }
}

class DealDetailResult {
  DealDetailResult({
    required this.dealId,
    required this.title,
    required this.rawTitle,
    required this.brandName,
    required this.brandSlug,
    required this.dealType,
    required this.requiresApp,
    required this.requiresLoyalty,
    required this.minPurchaseAmount,
    required this.summary,
    required this.options,
  });

  final String dealId;
  final String title;
  final String rawTitle;
  final String brandName;
  final String brandSlug;
  final String dealType;
  final bool requiresApp;
  final bool requiresLoyalty;
  final double? minPurchaseAmount;
  final String? summary;
  final List<DealOptionResult> options;

  factory DealDetailResult.fromJson(Map<String, dynamic> json) {
    final brand = (json['brand'] as Map<String, dynamic>? ?? const {});
    return DealDetailResult(
      dealId: (json['deal_id'] ?? '').toString(),
      title: (json['title'] ?? '').toString(),
      rawTitle: (json['raw_title'] ?? '').toString(),
      brandName: (brand['name'] ?? '').toString(),
      brandSlug: (brand['slug'] ?? '').toString(),
      dealType: (json['deal_type'] ?? '').toString(),
      requiresApp: json['requires_app'] == true,
      requiresLoyalty: json['requires_loyalty'] == true,
      minPurchaseAmount: (json['min_purchase_amount'] as num?)?.toDouble(),
      summary: json['summary']?.toString(),
      options: (json['options'] as List<dynamic>? ?? [])
          .whereType<Map<String, dynamic>>()
          .map(DealOptionResult.fromJson)
          .toList(),
    );
  }
}

class BrandReference {
  BrandReference({required this.slug, required this.name});

  final String slug;
  final String name;

  factory BrandReference.fromJson(Map<String, dynamic> json) {
    return BrandReference(
      slug: (json['slug'] ?? '').toString().trim(),
      name: (json['name'] ?? '').toString().trim(),
    );
  }
}

class NearbyPlace {
  NearbyPlace({
    required this.name,
    required this.brand,
    required this.brandSlug,
    required this.hasDeals,
    required this.latitude,
    required this.longitude,
    required this.address,
  });

  final String name;
  final String brand;
  final String? brandSlug;
  final bool hasDeals;
  final String? address;
  final double latitude;
  final double longitude;
}

class UserProfile {
  UserProfile({
    required this.userId,
    required this.username,
    required this.displayName,
    this.avatarUrl,
    this.bio,
    this.foodPreferences = const [],
    this.goal,
  });

  final String userId;
  final String username;
  final String displayName;
  final String? avatarUrl;
  final String? bio;
  /// Food tag IDs selected during onboarding (e.g. ['burger', 'chicken']).
  final List<String> foodPreferences;
  /// Goal ID selected during onboarding (e.g. 'high_protein').
  final String? goal;

  factory UserProfile.fromJson(Map<String, dynamic> json) {
    return UserProfile(
      userId: (json['user_id'] ?? '').toString(),
      username: (json['username'] ?? '').toString(),
      displayName: (json['display_name'] ?? '').toString(),
      avatarUrl: json['avatar_url'] as String?,
      bio: json['bio'] as String?,
      foodPreferences: (json['food_preferences'] as List<dynamic>? ?? [])
          .map((e) => e.toString())
          .toList(),
      goal: json['goal'] as String?,
    );
  }
}

class ApiService {
  ApiService({String? baseUrl})
    : _baseUrl = _normalizeBaseUrl(baseUrl ?? _defaultBaseUrl);

  final String _baseUrl;
  static const _googleCallbackUrl = 'com.foodeals.app://login-callback/';

  static String _ts() => DateTime.now().toIso8601String();

  static String _normalizeBaseUrl(String value) {
    return value.endsWith('/') ? value.substring(0, value.length - 1) : value;
  }

  static String get _defaultBaseUrl {
    const fromEnv = String.fromEnvironment('API_BASE_URL');
    if (fromEnv.isEmpty) {
      throw StateError(
        'API_BASE_URL is not set. Pass it with --dart-define-from-file=.env.',
      );
    }
    return fromEnv;
  }

  Future<String> login({
    required String email,
    required String password,
  }) async {
    final uri = Uri.parse('$_baseUrl/auth/login');
    final response = await http.post(
      uri,
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode({'email': email, 'password': password}),
    );

    if (response.statusCode != 200) {
      throw Exception(_extractError(response));
    }

    final data = jsonDecode(response.body) as Map<String, dynamic>;
    final token = data['access_token'] as String?;
    if (token == null || token.isEmpty) {
      throw Exception('Login succeeded but no access token was returned.');
    }

    return token;
  }

  Future<void> signup({required String email, required String password}) async {
    final uri = Uri.parse('$_baseUrl/auth/signup');
    final response = await http.post(
      uri,
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode({'email': email, 'password': password}),
    );

    if (response.statusCode != 201 && response.statusCode != 200) {
      throw Exception(_extractError(response));
    }
  }

  Future<String> signInWithGoogle() async {
    debugPrint('[${_ts()}] [GoogleOAuth] signInWithGoogle() invoked');

    final GoTrueClient auth;
    try {
      auth = Supabase.instance.client.auth;
    } catch (_) {
      debugPrint('[${_ts()}] [GoogleOAuth] Supabase auth client not available');
      throw Exception(
        'Google OAuth is not configured. Run with SUPABASE_URL and SUPABASE_ANON_KEY dart-defines.',
      );
    }

    final existingSession = auth.currentSession;
    if (existingSession != null) {
      debugPrint(
        '[${_ts()}] [GoogleOAuth] existing session found before launch user=${existingSession.user.id}',
      );
      return existingSession.accessToken;
    }

    debugPrint(
      '[${_ts()}] [GoogleOAuth] launching provider=google redirectTo=$_googleCallbackUrl',
    );
    final launched = await auth.signInWithOAuth(
      OAuthProvider.google,
      redirectTo: _googleCallbackUrl,
      authScreenLaunchMode: LaunchMode.inAppWebView,
    );

    debugPrint('[${_ts()}] [GoogleOAuth] launch result=$launched');

    if (!launched) {
      throw Exception('Could not launch Google sign-in flow.');
    }

    final completer = Completer<String>();
    late final StreamSubscription<AuthState> sub;

    sub = auth.onAuthStateChange.listen((authState) {
      final event = authState.event;
      final session = authState.session;
      debugPrint(
        '[${_ts()}] [GoogleOAuth] auth event=${event.name} session=${session != null} user=${session?.user.id}',
      );

      if (event == AuthChangeEvent.signedIn && session != null) {
        debugPrint(
          '[${_ts()}] [GoogleOAuth] signedIn received, completing flow',
        );
        if (!completer.isCompleted) {
          completer.complete(session.accessToken);
        }
      }
    });

    try {
      final token = await completer.future.timeout(
        const Duration(minutes: 2),
        onTimeout: () {
          debugPrint('[${_ts()}] [GoogleOAuth] timeout waiting for signedIn');
          throw Exception('Google sign-in timed out.');
        },
      );
      debugPrint(
        '[${_ts()}] [GoogleOAuth] completed successfully tokenLength=${token.length}',
      );
      if (token.length > 20) {
        try {
          await closeInAppWebView();
          debugPrint('[${_ts()}] [GoogleOAuth] requested in-app webview close');
        } catch (e) {
          debugPrint('[${_ts()}] [GoogleOAuth] webview close call failed: $e');
        }
      }
      return token;
    } finally {
      await sub.cancel();
      debugPrint('[${_ts()}] [GoogleOAuth] auth listener canceled');
    }
  }

  Future<List<BrandReference>> getBrands({required String accessToken}) async {
    final uri = Uri.parse('$_baseUrl/v2/brands');
    final response = await http.get(
      uri,
      headers: {'Authorization': 'Bearer $accessToken'},
    );

    if (response.statusCode != 200) {
      throw Exception(_extractError(response));
    }

    final data = jsonDecode(response.body) as List<dynamic>;
    return data
        .whereType<Map<String, dynamic>>()
        .map(BrandReference.fromJson)
        .where((brand) => brand.name.isNotEmpty && brand.slug.isNotEmpty)
        .toList();
  }

  Future<List<DealSummary>> getTopDeals({
    required String accessToken,
    required String food,
    required String metric,
    required int topN,
    required int offset,
    String? brandSlug,
  }) async {
    final params = <String, String>{
      'metric': _mapMetric(metric),
      'top_n': '$topN',
      'offset': '$offset',
    };
    if (brandSlug != null && brandSlug.trim().isNotEmpty) {
      params['brand_slugs'] = brandSlug.trim();
    }

    final uri = Uri.parse(
      '$_baseUrl/v2/deals/top',
    ).replace(queryParameters: params);

    final response = await http.get(
      uri,
      headers: {'Authorization': 'Bearer $accessToken'},
    );

    if (response.statusCode != 200) {
      throw Exception(_extractError(response));
    }

    final data = jsonDecode(response.body) as Map<String, dynamic>;
    final results = (data['results'] as List<dynamic>? ?? [])
        .whereType<Map<String, dynamic>>()
        .map(DealSummary.fromJson)
        .toList();

    final loweredFood = food.trim().toLowerCase();
    if (loweredFood.isEmpty) {
      return results;
    }

    return results.where((deal) {
      final haystack = [
        deal.title,
        deal.subtitle,
        deal.restaurant,
        deal.dealType,
      ].join(' ').toLowerCase();
      return haystack.contains(loweredFood);
    }).toList();
  }

  Future<DealDetailResult> getDealDetail({
    required String accessToken,
    required String dealId,
    required String metric,
  }) async {
    final uri = Uri.parse(
      '$_baseUrl/v2/deals/$dealId',
    ).replace(queryParameters: {'metric': _mapMetric(metric)});

    final response = await http.get(
      uri,
      headers: {'Authorization': 'Bearer $accessToken'},
    );

    if (response.statusCode != 200) {
      throw Exception(_extractError(response));
    }

    final data = jsonDecode(response.body) as Map<String, dynamic>;
    return DealDetailResult.fromJson(data);
  }

  Future<List<NearbyPlace>> getNearbyRestaurants({
    required double latitude,
    required double longitude,
    required String accessToken,
    int radiusMeters = 4000,
    int limit = 25,
    String? keyword,
    List<String> brands = const [],
  }) async {
    final params = <String, String>{
      'latitude': '$latitude',
      'longitude': '$longitude',
      'radius_m': '$radiusMeters',
      'limit': '$limit',
    };

    final searchKeyword = keyword?.trim();
    if (searchKeyword != null && searchKeyword.isNotEmpty) {
      params['keyword'] = searchKeyword;
    }

    final compactBrands = brands
        .map((b) => b.trim())
        .where((b) => b.isNotEmpty);
    if (compactBrands.isNotEmpty) {
      params['brands_csv'] = compactBrands.join(',');
    }

    final uri = Uri.parse(
      '$_baseUrl/nearby-restaurants',
    ).replace(queryParameters: params);

    final response = await http.get(
      uri,
      headers: {'Authorization': 'Bearer $accessToken'},
    );

    if (response.statusCode != 200) {
      throw Exception(_extractError(response));
    }

    final data = jsonDecode(response.body) as Map<String, dynamic>;
    final elements = (data['restaurants'] as List<dynamic>? ?? [])
        .whereType<Map<String, dynamic>>()
        .toList();

    return elements.map((element) {
      return NearbyPlace(
        name: (element['name'] ?? '').toString(),
        brand: (element['brand'] ?? '').toString(),
        brandSlug: (element['brand_slug'] as String?)?.trim(),
        hasDeals: element['has_deals'] == true,
        address: (element['address'] as String?)?.trim(),
        latitude: (element['latitude'] as num?)?.toDouble() ?? latitude,
        longitude: (element['longitude'] as num?)?.toDouble() ?? longitude,
      );
    }).toList();
  }

  // ── Social / Profile ────────────────────────────────────────────────────────

  /// Create a profile for a newly signed-up user.
  /// Idempotent — returns the existing profile if one already exists.
  Future<UserProfile> createProfile({
    required String accessToken,
    required String username,
    required String displayName,
    List<String> foodPreferences = const [],
    String? goal,
  }) async {
    final uri = Uri.parse('$_baseUrl/v2/social/me/profile');
    final response = await http.post(
      uri,
      headers: {
        'Authorization': 'Bearer $accessToken',
        'Content-Type': 'application/json',
      },
      body: jsonEncode({
        'username': username.trim().toLowerCase(),
        'display_name': displayName.trim(),
        'food_preferences': foodPreferences,
        if (goal != null) 'goal': goal,
      }),
    );

    // 201 = created, 200 = already exists (idempotent)
    if (response.statusCode != 201 && response.statusCode != 200) {
      throw Exception(_extractError(response));
    }

    return UserProfile.fromJson(
      jsonDecode(response.body) as Map<String, dynamic>,
    );
  }

  /// Fetch the current user's profile (returns null if not yet created).
  Future<UserProfile?> getMyProfile({required String accessToken}) async {
    final uri = Uri.parse('$_baseUrl/v2/social/me/profile');
    final response = await http.get(
      uri,
      headers: {'Authorization': 'Bearer $accessToken'},
    );

    if (response.statusCode == 404) return null;
    if (response.statusCode != 200) throw Exception(_extractError(response));

    return UserProfile.fromJson(
      jsonDecode(response.body) as Map<String, dynamic>,
    );
  }

  /// Update one or more profile fields.
  Future<UserProfile> updateProfile({
    required String accessToken,
    String? username,
    String? displayName,
    String? bio,
    List<String>? foodPreferences,
    String? goal,
  }) async {
    final uri = Uri.parse('$_baseUrl/v2/social/me/profile');
    final body = <String, dynamic>{};
    if (username != null) body['username'] = username.trim().toLowerCase();
    if (displayName != null) body['display_name'] = displayName.trim();
    if (bio != null) body['bio'] = bio.trim();
    if (foodPreferences != null) body['food_preferences'] = foodPreferences;
    if (goal != null) body['goal'] = goal;

    final response = await http.put(
      uri,
      headers: {
        'Authorization': 'Bearer $accessToken',
        'Content-Type': 'application/json',
      },
      body: jsonEncode(body),
    );

    if (response.statusCode != 200) throw Exception(_extractError(response));

    return UserProfile.fromJson(
      jsonDecode(response.body) as Map<String, dynamic>,
    );
  }

  String _extractError(http.Response response) {
    try {
      final decoded = jsonDecode(response.body);
      if (decoded is Map<String, dynamic>) {
        final detail = decoded['detail'] ?? decoded['msg'] ?? decoded['error'];
        if (detail != null) {
          return detail.toString();
        }
      }
    } catch (_) {
      // Fallback to generic message when response is not JSON.
    }

    return 'Request failed with status ${response.statusCode}';
  }

  String _mapMetric(String metric) {
    switch (metric) {
      case 'protein':
        return 'protein_per_dollar';
      case 'lean_protein':
        return 'protein_per_calorie';
      case 'calories':
        return 'calories_per_dollar';
      default:
        return 'protein_per_dollar';
    }
  }
}
