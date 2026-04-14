import 'dart:convert';
import 'dart:io';
import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;
import 'package:supabase_flutter/supabase_flutter.dart';
import 'package:url_launcher/url_launcher.dart';

class DealResult {
  DealResult({
    required this.rank,
    required this.item,
    required this.restaurant,
    required this.app,
    required this.price,
    required this.calories,
    required this.proteinG,
    required this.valueScore,
    required this.costPerProteinG,
  });

  final int rank;
  final String item;
  final String restaurant;
  final String app;
  final double price;
  final double? calories;
  final double? proteinG;
  final double valueScore;
  final double? costPerProteinG;

  factory DealResult.fromJson(Map<String, dynamic> json) {
    final restaurantName = (json['restaurant'] ?? json['brand'] ?? '')
        .toString();
    return DealResult(
      rank: (json['rank'] as num?)?.toInt() ?? 0,
      item: (json['item'] ?? '').toString(),
      restaurant: restaurantName,
      app: (json['app'] ?? '').toString(),
      price: (json['price'] as num?)?.toDouble() ?? 0,
      calories: (json['calories'] as num?)?.toDouble(),
      proteinG: (json['protein_g'] as num?)?.toDouble(),
      valueScore: (json['value_score'] as num?)?.toDouble() ?? 0,
      costPerProteinG: (json['cost_per_protein_g'] as num?)?.toDouble(),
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
    final uri = Uri.parse('$_baseUrl/restaurants');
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

    return results;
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
}
