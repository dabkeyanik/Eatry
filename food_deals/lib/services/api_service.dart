import 'dart:async';
import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;
import 'package:supabase_flutter/supabase_flutter.dart';
import 'package:url_launcher/url_launcher.dart';

class CouponLinks {
  CouponLinks({
    required this.code,
    required this.imageUrl,
    required this.pdfUrl,
    required this.galleryUrl,
    required this.claimUrl,
    required this.detailUrlCandidate,
  });

  final String? code;
  final String? imageUrl;
  final String? pdfUrl;
  final String? galleryUrl;
  final String? claimUrl;
  final String? detailUrlCandidate;

  factory CouponLinks.fromJson(Map<String, dynamic> json) {
    return CouponLinks(
      code: json['code']?.toString().trim(),
      imageUrl: json['image_url']?.toString().trim(),
      pdfUrl: json['pdf_url']?.toString().trim(),
      galleryUrl: json['gallery_url']?.toString().trim(),
      claimUrl: json['claim_url']?.toString().trim(),
      detailUrlCandidate: json['detail_url_candidate']?.toString().trim(),
    );
  }
}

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
    required this.couponLinks,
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
  final CouponLinks? couponLinks;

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
    final couponLinks = json['coupon_links'] is Map<String, dynamic>
        ? CouponLinks.fromJson(json['coupon_links'] as Map<String, dynamic>)
        : null;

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
      couponLinks: couponLinks,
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
    required this.couponLinks,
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
  final CouponLinks? couponLinks;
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
      couponLinks: json['coupon_links'] is Map<String, dynamic>
          ? CouponLinks.fromJson(json['coupon_links'] as Map<String, dynamic>)
          : null,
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
    this.shareClaimedMeals = true,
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
  final bool shareClaimedMeals;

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
      shareClaimedMeals: json['share_claimed_meals'] != false,
    );
  }
}

class ClaimedDeal {
  ClaimedDeal({
    required this.id,
    required this.dealId,
    required this.dealTitle,
    required this.brandName,
    required this.brandSlug,
    required this.rating,
    required this.sharedWithFriends,
    required this.claimedAt,
    required this.archivedAt,
  });

  final String id;
  final int dealId;
  final String dealTitle;
  final String brandName;
  final String brandSlug;
  final int? rating;
  final bool sharedWithFriends;
  final DateTime? claimedAt;
  final DateTime? archivedAt;

  factory ClaimedDeal.fromJson(Map<String, dynamic> json) {
    return ClaimedDeal(
      id: (json['id'] ?? '').toString(),
      dealId: (json['deal_id'] as num?)?.toInt() ?? 0,
      dealTitle: (json['deal_title'] ?? '').toString(),
      brandName: (json['brand_name'] ?? '').toString(),
      brandSlug: (json['brand_slug'] ?? '').toString(),
      rating: (json['rating'] as num?)?.toInt(),
      sharedWithFriends: json['shared_with_friends'] != false,
      claimedAt: DateTime.tryParse((json['claimed_at'] ?? '').toString()),
      archivedAt: DateTime.tryParse((json['archived_at'] ?? '').toString()),
    );
  }
}

class ArchivedDeal {
  ArchivedDeal({
    required this.id,
    required this.dealId,
    required this.dealTitle,
    required this.brandName,
    required this.brandSlug,
    required this.reason,
    required this.archivedAt,
  });

  final String id;
  final int dealId;
  final String dealTitle;
  final String brandName;
  final String brandSlug;
  final String reason;
  final DateTime? archivedAt;

  factory ArchivedDeal.fromJson(Map<String, dynamic> json) {
    return ArchivedDeal(
      id: (json['id'] ?? '').toString(),
      dealId: (json['deal_id'] as num?)?.toInt() ?? 0,
      dealTitle: (json['deal_title'] ?? '').toString(),
      brandName: (json['brand_name'] ?? '').toString(),
      brandSlug: (json['brand_slug'] ?? '').toString(),
      reason: (json['reason'] ?? '').toString(),
      archivedAt: DateTime.tryParse((json['archived_at'] ?? '').toString()),
    );
  }
}

class Friendship {
  Friendship({
    required this.id,
    required this.otherUserId,
    required this.otherUsername,
    required this.otherDisplayName,
    required this.otherAvatarUrl,
    required this.status,
    required this.createdAt,
  });

  final String id;
  final String otherUserId;
  final String otherUsername;
  final String otherDisplayName;
  final String? otherAvatarUrl;
  final String status;
  final DateTime? createdAt;

  factory Friendship.fromJson(Map<String, dynamic> json) {
    return Friendship(
      id: (json['id'] ?? '').toString(),
      otherUserId: (json['other_user_id'] ?? '').toString(),
      otherUsername: (json['other_username'] ?? '').toString(),
      otherDisplayName: (json['other_display_name'] ?? '').toString(),
      otherAvatarUrl: json['other_avatar_url'] as String?,
      status: (json['status'] ?? '').toString(),
      createdAt: DateTime.tryParse((json['created_at'] ?? '').toString()),
    );
  }
}

class SavedDeal {
  SavedDeal({
    required this.id,
    required this.dealId,
    required this.dealTitle,
    required this.brandName,
    required this.brandSlug,
    required this.savedAt,
  });

  final String id;
  final int dealId;
  final String dealTitle;
  final String brandName;
  final String brandSlug;
  final DateTime? savedAt;

  factory SavedDeal.fromJson(Map<String, dynamic> json) {
    return SavedDeal(
      id: (json['id'] ?? '').toString(),
      dealId: (json['deal_id'] as num?)?.toInt() ?? 0,
      dealTitle: (json['deal_title'] ?? '').toString(),
      brandName: (json['brand_name'] ?? '').toString(),
      brandSlug: (json['brand_slug'] ?? '').toString(),
      savedAt: DateTime.tryParse((json['saved_at'] ?? '').toString()),
    );
  }
}

class FeedEvent {
  FeedEvent({
    required this.eventId,
    required this.actorId,
    required this.actorUsername,
    required this.actorDisplayName,
    required this.actorAvatarUrl,
    required this.eventType,
    required this.dealId,
    required this.dealTitle,
    required this.brandName,
    required this.brandSlug,
    required this.dealPrice,
    required this.proteinPerDollar,
    required this.dealRating,
    required this.targetUsername,
    required this.targetDisplayName,
    required this.createdAt,
  });

  final String eventId;
  final String actorId;
  final String actorUsername;
  final String actorDisplayName;
  final String? actorAvatarUrl;
  final String eventType;
  final int? dealId;
  final String? dealTitle;
  final String? brandName;
  final String? brandSlug;
  final double? dealPrice;
  final double? proteinPerDollar;
  final int? dealRating;
  final String? targetUsername;
  final String? targetDisplayName;
  final DateTime? createdAt;

  factory FeedEvent.fromJson(Map<String, dynamic> json) {
    return FeedEvent(
      eventId: (json['event_id'] ?? '').toString(),
      actorId: (json['actor_id'] ?? '').toString(),
      actorUsername: (json['actor_username'] ?? '').toString(),
      actorDisplayName: (json['actor_display_name'] ?? '').toString(),
      actorAvatarUrl: json['actor_avatar_url'] as String?,
      eventType: (json['event_type'] ?? '').toString(),
      dealId: (json['deal_id'] as num?)?.toInt(),
      dealTitle: json['deal_title']?.toString(),
      brandName: json['brand_name']?.toString(),
      brandSlug: json['brand_slug']?.toString(),
      dealPrice: (json['deal_price'] as num?)?.toDouble(),
      proteinPerDollar: (json['protein_per_dollar'] as num?)?.toDouble(),
      dealRating: (json['deal_rating'] as num?)?.toInt(),
      targetUsername: json['target_username']?.toString(),
      targetDisplayName: json['target_display_name']?.toString(),
      createdAt: DateTime.tryParse((json['created_at'] ?? '').toString()),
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
    // Falls back to empty string — callers will get a clear network error
    // rather than a crash. Production builds should always pass API_BASE_URL
    // via --dart-define-from-file=dart-defines.production.json.
    return fromEnv.isNotEmpty ? fromEnv : '';
  }

  Future<String> login({
    required String email,
    required String password,
  }) async {
    final uri = Uri.parse('$_baseUrl/auth/login');
    final response = await http
        .post(
          uri,
          headers: {'Content-Type': 'application/json'},
          body: jsonEncode({'email': email, 'password': password}),
        )
        .timeout(
          const Duration(seconds: 12),
          onTimeout: () => throw Exception(
            'Login timed out. Check your connection and try again.',
          ),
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

  Future<String?> signup({
    required String email,
    required String password,
  }) async {
    final uri = Uri.parse('$_baseUrl/auth/signup');
    final response = await http
        .post(
          uri,
          headers: {'Content-Type': 'application/json'},
          body: jsonEncode({'email': email, 'password': password}),
        )
        .timeout(
          const Duration(seconds: 12),
          onTimeout: () => throw Exception(
            'Signup timed out. Check your connection and try again.',
          ),
        );

    if (response.statusCode != 201 && response.statusCode != 200) {
      throw Exception(_extractError(response));
    }

    final rawBody = response.body.trim();
    if (rawBody.isEmpty) return null;

    final data = jsonDecode(rawBody);
    if (data is! Map<String, dynamic>) return null;

    final accessToken = (data['access_token'] as String?)?.trim();
    if (accessToken != null && accessToken.isNotEmpty) {
      return accessToken;
    }

    final session = data['session'];
    if (session is Map<String, dynamic>) {
      final nestedAccessToken = (session['access_token'] as String?)?.trim();
      if (nestedAccessToken != null && nestedAccessToken.isNotEmpty) {
        return nestedAccessToken;
      }
    }

    return null;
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
    bool shareClaimedMeals = true,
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
        'share_claimed_meals': shareClaimedMeals,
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
    bool? shareClaimedMeals,
  }) async {
    final uri = Uri.parse('$_baseUrl/v2/social/me/profile');
    final body = <String, dynamic>{};
    if (username != null) body['username'] = username.trim().toLowerCase();
    if (displayName != null) body['display_name'] = displayName.trim();
    if (bio != null) body['bio'] = bio.trim();
    if (foodPreferences != null) body['food_preferences'] = foodPreferences;
    if (goal != null) body['goal'] = goal;
    if (shareClaimedMeals != null) {
      body['share_claimed_meals'] = shareClaimedMeals;
    }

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

  Future<List<Friendship>> getFriends({required String accessToken}) async {
    final uri = Uri.parse('$_baseUrl/v2/social/friends');
    final response = await http.get(
      uri,
      headers: {'Authorization': 'Bearer $accessToken'},
    );
    if (response.statusCode != 200) {
      throw Exception(_extractError(response));
    }
    return (jsonDecode(response.body) as List<dynamic>)
        .whereType<Map<String, dynamic>>()
        .map(Friendship.fromJson)
        .toList();
  }

  Future<List<Friendship>> getFriendRequests({
    required String accessToken,
  }) async {
    final uri = Uri.parse('$_baseUrl/v2/social/friends/requests');
    final response = await http.get(
      uri,
      headers: {'Authorization': 'Bearer $accessToken'},
    );
    if (response.statusCode != 200) {
      throw Exception(_extractError(response));
    }
    return (jsonDecode(response.body) as List<dynamic>)
        .whereType<Map<String, dynamic>>()
        .map(Friendship.fromJson)
        .toList();
  }

  Future<void> sendFriendRequest({
    required String accessToken,
    required String username,
  }) async {
    final uri = Uri.parse(
      '$_baseUrl/v2/social/friends/${Uri.encodeComponent(username.trim().toLowerCase())}',
    );
    final response = await http.post(
      uri,
      headers: {'Authorization': 'Bearer $accessToken'},
    );
    if (response.statusCode != 201 && response.statusCode != 200) {
      throw Exception(_extractError(response));
    }
  }

  Future<void> acceptFriendRequest({
    required String accessToken,
    required String username,
  }) async {
    final uri = Uri.parse(
      '$_baseUrl/v2/social/friends/${Uri.encodeComponent(username.trim().toLowerCase())}/accept',
    );
    final response = await http.post(
      uri,
      headers: {'Authorization': 'Bearer $accessToken'},
    );
    if (response.statusCode != 200) {
      throw Exception(_extractError(response));
    }
  }

  Future<void> declineFriendRequest({
    required String accessToken,
    required String username,
  }) async {
    final uri = Uri.parse(
      '$_baseUrl/v2/social/friends/${Uri.encodeComponent(username.trim().toLowerCase())}/decline',
    );
    final response = await http.post(
      uri,
      headers: {'Authorization': 'Bearer $accessToken'},
    );
    if (response.statusCode != 200) {
      throw Exception(_extractError(response));
    }
  }

  Future<void> removeFriend({
    required String accessToken,
    required String username,
  }) async {
    final uri = Uri.parse(
      '$_baseUrl/v2/social/friends/${Uri.encodeComponent(username.trim().toLowerCase())}',
    );
    final response = await http.delete(
      uri,
      headers: {'Authorization': 'Bearer $accessToken'},
    );
    if (response.statusCode != 200) {
      throw Exception(_extractError(response));
    }
  }

  Future<List<SavedDeal>> getSavedDeals({
    required String accessToken,
    int limit = 50,
  }) async {
    final uri = Uri.parse(
      '$_baseUrl/v2/social/me/saved-deals',
    ).replace(queryParameters: {'limit': '$limit'});
    final response = await http.get(
      uri,
      headers: {'Authorization': 'Bearer $accessToken'},
    );
    if (response.statusCode != 200) {
      throw Exception(_extractError(response));
    }
    return (jsonDecode(response.body) as List<dynamic>)
        .whereType<Map<String, dynamic>>()
        .map(SavedDeal.fromJson)
        .toList();
  }

  Future<void> saveDeal({
    required String accessToken,
    required int dealId,
  }) async {
    final uri = Uri.parse('$_baseUrl/v2/social/me/saved-deals/$dealId');
    final response = await http.post(
      uri,
      headers: {'Authorization': 'Bearer $accessToken'},
    );
    if (response.statusCode != 201 && response.statusCode != 200) {
      throw Exception(_extractError(response));
    }
  }

  Future<void> unsaveDeal({
    required String accessToken,
    required int dealId,
  }) async {
    final uri = Uri.parse('$_baseUrl/v2/social/me/saved-deals/$dealId');
    final response = await http.delete(
      uri,
      headers: {'Authorization': 'Bearer $accessToken'},
    );
    if (response.statusCode != 200 && response.statusCode != 204) {
      throw Exception(_extractError(response));
    }
  }

  Future<List<FeedEvent>> getSocialFeed({
    required String accessToken,
    int limit = 50,
  }) async {
    final uri = Uri.parse(
      '$_baseUrl/v2/social/feed',
    ).replace(queryParameters: {'limit': '$limit'});
    final response = await http.get(
      uri,
      headers: {'Authorization': 'Bearer $accessToken'},
    );
    if (response.statusCode != 200) {
      throw Exception(_extractError(response));
    }
    return (jsonDecode(response.body) as List<dynamic>)
        .whereType<Map<String, dynamic>>()
        .map(FeedEvent.fromJson)
        .toList();
  }

  Future<List<ClaimedDeal>> getClaimedDeals({
    required String accessToken,
    int limit = 50,
  }) async {
    final uri = Uri.parse(
      '$_baseUrl/v2/social/me/claimed-deals',
    ).replace(queryParameters: {'limit': '$limit'});
    final response = await http.get(
      uri,
      headers: {'Authorization': 'Bearer $accessToken'},
    );
    if (response.statusCode != 200) {
      throw Exception(_extractError(response));
    }
    return (jsonDecode(response.body) as List<dynamic>)
        .whereType<Map<String, dynamic>>()
        .map(ClaimedDeal.fromJson)
        .toList();
  }

  Future<ClaimedDeal> claimDeal({
    required String accessToken,
    required int dealId,
    int? rating,
    bool archive = false,
    bool? sharedWithFriends,
  }) async {
    final uri = Uri.parse('$_baseUrl/v2/social/me/claimed-deals/$dealId');
    final response = await http.post(
      uri,
      headers: {
        'Authorization': 'Bearer $accessToken',
        'Content-Type': 'application/json',
      },
      body: jsonEncode({
        if (rating != null) 'rating': rating,
        'archive': archive,
        if (sharedWithFriends != null) 'shared_with_friends': sharedWithFriends,
      }),
    );
    if (response.statusCode != 201 && response.statusCode != 200) {
      throw Exception(_extractError(response));
    }
    return ClaimedDeal.fromJson(
      jsonDecode(response.body) as Map<String, dynamic>,
    );
  }

  Future<List<ArchivedDeal>> getArchivedDeals({
    required String accessToken,
    int limit = 200,
  }) async {
    final uri = Uri.parse(
      '$_baseUrl/v2/social/me/archived-deals',
    ).replace(queryParameters: {'limit': '$limit'});
    final response = await http.get(
      uri,
      headers: {'Authorization': 'Bearer $accessToken'},
    );
    if (response.statusCode != 200) {
      throw Exception(_extractError(response));
    }
    return (jsonDecode(response.body) as List<dynamic>)
        .whereType<Map<String, dynamic>>()
        .map(ArchivedDeal.fromJson)
        .toList();
  }

  Future<ArchivedDeal> archiveDeal({
    required String accessToken,
    required int dealId,
    String reason = 'claimed',
  }) async {
    final uri = Uri.parse('$_baseUrl/v2/social/me/archived-deals/$dealId');
    final response = await http.post(
      uri,
      headers: {
        'Authorization': 'Bearer $accessToken',
        'Content-Type': 'application/json',
      },
      body: jsonEncode({'reason': reason}),
    );
    if (response.statusCode != 201 && response.statusCode != 200) {
      throw Exception(_extractError(response));
    }
    return ArchivedDeal.fromJson(
      jsonDecode(response.body) as Map<String, dynamic>,
    );
  }

  Future<void> unarchiveDeal({
    required String accessToken,
    required int dealId,
  }) async {
    final uri = Uri.parse('$_baseUrl/v2/social/me/archived-deals/$dealId');
    final response = await http.delete(
      uri,
      headers: {'Authorization': 'Bearer $accessToken'},
    );
    if (response.statusCode != 200 && response.statusCode != 204) {
      throw Exception(_extractError(response));
    }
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
