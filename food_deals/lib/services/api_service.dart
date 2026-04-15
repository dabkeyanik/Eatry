import 'dart:convert';
import 'dart:io';
import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;
import 'package:supabase_flutter/supabase_flutter.dart';
import 'package:url_launcher/url_launcher.dart';

class DealResult {
  DealResult({
    required this.dealId,
    required this.optionId,
    required this.title,
    required this.brandSlug,
    required this.restaurant,
    required this.dealType,
    required this.requiresApp,
    required this.requiresLoyalty,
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
    if (proteinPerDollar == null || proteinPerDollar == 0) {
      return null;
    }
    return price / proteinG!;
  }

  factory DealResult.fromJson(Map<String, dynamic> json) {
    final brand = (json['brand'] as Map<String, dynamic>? ?? const {});
    final metrics = (json['metrics'] as Map<String, dynamic>? ?? const {});
    final ranks = (json['ranks'] as Map<String, dynamic>? ?? const {});
    return DealResult(
      dealId: (json['deal_id'] ?? '').toString(),
      optionId: (json['option_id'] ?? '').toString(),
      title: (json['title'] ?? json['raw_title'] ?? '').toString(),
      brandSlug: (brand['slug'] ?? '').toString(),
      restaurant: (brand['name'] ?? '').toString(),
      dealType: (json['deal_type'] ?? '').toString(),
      requiresApp: json['requires_app'] == true,
      requiresLoyalty: json['requires_loyalty'] == true,
      price: (json['out_of_pocket'] as num?)?.toDouble() ?? 0,
      regularPrice: (json['regular_price'] as num?)?.toDouble(),
      savings: (json['savings'] as num?)?.toDouble(),
      calories: (json['total_calories'] as num?)?.toDouble(),
      proteinG: (json['total_protein_g'] as num?)?.toDouble(),
      valueScore:
          (json['savings'] as num?) != null &&
              (json['out_of_pocket'] as num?) != null &&
              (json['out_of_pocket'] as num).toDouble() > 0
          ? ((json['savings'] as num).toDouble() /
                (json['out_of_pocket'] as num).toDouble())
          : null,
      proteinPerDollar: (metrics['protein_per_dollar'] as num?)?.toDouble(),
      proteinPerCalorie: (metrics['protein_per_calorie'] as num?)?.toDouble(),
      caloriesPerDollar: (metrics['calories_per_dollar'] as num?)?.toDouble(),
      overallRank: (ranks['overall'] as num?)?.toInt() ?? 0,
      brandRank: (ranks['brand'] as num?)?.toInt() ?? 0,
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

class NearbyPlace {
  NearbyPlace({
    required this.name,
    required this.brand,
    required this.hasDeals,
    required this.latitude,
    required this.longitude,
  });

  final String name;
  final String brand;
  final bool hasDeals;
  final double latitude;
  final double longitude;
}

class ApiService {
  ApiService({String? baseUrl}) : _baseUrl = baseUrl ?? _defaultBaseUrl;

  final String _baseUrl;
  static const _googleCallbackUrl = 'com.foodeals.app://login-callback/';

  static String _ts() => DateTime.now().toIso8601String();

  static String get _defaultBaseUrl {
    const fromEnv = String.fromEnvironment('API_BASE_URL');
    if (fromEnv.isNotEmpty) {
      return fromEnv;
    }

    if (Platform.isAndroid) {
      return 'http://100.100.163.125:8000';
    }
    return 'http://100.100.163.125:8000';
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
        completer.complete(session.accessToken);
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

  Future<List<String>> getRestaurants({required String accessToken}) async {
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
        .map((restaurant) => (restaurant['name'] ?? '').toString())
        .where((name) => name.isNotEmpty)
        .toList();
  }

  Future<List<String>> getDealsTextLines({
    required String accessToken,
    required String food,
    required String metric,
    required int topN,
    required int offset,
  }) async {
    final metricKey = _mapMetric(metric);
    final uri = Uri.parse('$_baseUrl/v2/deals/top').replace(
      queryParameters: {
        'metric': metricKey,
        'top_n': '$topN',
        'offset': '$offset',
      },
    );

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
        .toList();

    if (results.isEmpty) {
      return ['No deals returned.'];
    }

    return results.map((deal) {
      final rank = deal['rank'];
      final item = deal['item'];
      final restaurant = deal['restaurant'];
      final app = deal['app'];
      final price = deal['price'];
      final value = deal['value_score'];
      return '#$rank | $item | $restaurant | $app | \$$price | score=$value';
    }).toList();
  }

  Future<List<DealResult>> getDeals({
    required String accessToken,
    required String food,
    required String metric,
    required int topN,
    required int offset,
  }) async {
    final uri = Uri.parse('$_baseUrl/deals').replace(
      queryParameters: {
        'food': food,
        'metric': metric,
        'top_n': '$topN',
        'offset': '$offset',
      },
    );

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
        .map(DealResult.fromJson)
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
  }) async {
    final uri = Uri.parse('$_baseUrl/nearby-restaurants').replace(
      queryParameters: {
        'latitude': '$latitude',
        'longitude': '$longitude',
        'radius_m': '$radiusMeters',
        'limit': '$limit',
      },
    );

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
        hasDeals: element['has_deals'] == true,
        latitude: (element['latitude'] as num?)?.toDouble() ?? latitude,
        longitude: (element['longitude'] as num?)?.toDouble() ?? longitude,
      );
    }).toList();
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
