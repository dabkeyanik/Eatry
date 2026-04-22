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
    // Handles both nested brand.name (old HTTP API) and flat brand_name (RPC)
    final restaurant =
        (brand['name'] ??
                json['brand_name'] ??
                json['restaurant'] ??
                json['brand'] ??
                '')
            .toString();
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
      // Handles both nested ranks.overall (old) and flat rank_overall (RPC)
      overallRank:
          (ranks['overall'] as num?)?.toInt() ??
          (json['overall_rank'] as num?)?.toInt() ??
          (json['rank_overall'] as num?)?.toInt() ??
          (json['rank'] as num?)?.toInt() ??
          0,
      brandRank:
          (ranks['brand'] as num?)?.toInt() ??
          (json['brand_rank'] as num?)?.toInt() ??
          (json['rank_brand'] as num?)?.toInt() ??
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
      // Flat fallbacks for when metrics are not nested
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
          (json['rank_overall'] as num?)?.toInt() ??
          0,
      brandRank:
          (ranks['brand'] as num?)?.toInt() ??
          (json['brand_rank'] as num?)?.toInt() ??
          (json['rank_brand'] as num?)?.toInt() ??
          0,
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
      title: (json['title'] ?? json['raw_title'] ?? '').toString(),
      rawTitle: (json['raw_title'] ?? '').toString(),
      // Handles both nested brand.name and flat brand_name
      brandName:
          (brand['name'] ?? json['brand_name'] ?? '').toString(),
      brandSlug:
          (brand['slug'] ?? json['brand_slug'] ?? '').toString(),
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
      // DB column is created_at; archived_at used for display compat
      archivedAt: DateTime.tryParse(
        (json['archived_at'] ?? json['created_at'] ?? '').toString(),
      ),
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

// ─────────────────────────────────────────────────────────────────────────────
// ApiService — all calls go through the Supabase client.
// No separate backend server is required; this works in TestFlight out of the
// box as long as SUPABASE_URL and SUPABASE_ANON_KEY are baked in via
//   --dart-define-from-file=dart-defines.production.json
// ─────────────────────────────────────────────────────────────────────────────

class ApiService {
  // [baseUrl] kept for call-site compatibility but is no longer used.
  ApiService({String? baseUrl});

  static const _googleCallbackUrl = 'com.foodeals.app://login-callback/';

  static String _ts() => DateTime.now().toIso8601String();

  SupabaseClient get _sb => Supabase.instance.client;

  // ── Auth ──────────────────────────────────────────────────────────────────

  Future<String> login({
    required String email,
    required String password,
  }) async {
    try {
      final res = await _sb.auth.signInWithPassword(
        email: email,
        password: password,
      );
      final token = res.session?.accessToken;
      if (token == null || token.isEmpty) {
        throw Exception('Login succeeded but no access token was returned.');
      }
      return token;
    } on AuthException catch (e) {
      throw Exception(e.message);
    }
  }

  Future<String?> signup({
    required String email,
    required String password,
  }) async {
    try {
      final res = await _sb.auth.signUp(email: email, password: password);
      return res.session?.accessToken;
    } on AuthException catch (e) {
      throw Exception(e.message);
    }
  }

  Future<String> signInWithGoogle() async {
    debugPrint('[${_ts()}] [GoogleOAuth] signInWithGoogle() invoked');

    final GoTrueClient auth;
    try {
      auth = _sb.auth;
    } catch (_) {
      debugPrint('[${_ts()}] [GoogleOAuth] Supabase auth client not available');
      throw Exception(
        'Google OAuth is not configured. Run with SUPABASE_URL and SUPABASE_ANON_KEY dart-defines.',
      );
    }

    final existingSession = auth.currentSession;
    if (existingSession != null) {
      debugPrint(
        '[${_ts()}] [GoogleOAuth] existing session found user=${existingSession.user.id}',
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

  // ── Brands ────────────────────────────────────────────────────────────────

  Future<List<BrandReference>> getBrands({required String accessToken}) async {
    try {
      final data = await _sb
          .from('brands')
          .select('slug, name')
          .order('name');
      return (data as List<dynamic>)
          .whereType<Map<String, dynamic>>()
          .map(BrandReference.fromJson)
          .where((b) => b.name.isNotEmpty && b.slug.isNotEmpty)
          .toList();
    } on PostgrestException catch (e) {
      throw Exception(e.message);
    }
  }

  // ── Deals ─────────────────────────────────────────────────────────────────

  Future<List<DealSummary>> getTopDeals({
    required String accessToken,
    required String food,
    required String metric,
    required int topN,
    required int offset,
    String? brandSlug,
  }) async {
    final params = <String, dynamic>{
      'p_metric': _mapMetric(metric),
      'p_top_n': topN,
      'p_offset': offset,
    };
    if (brandSlug != null && brandSlug.trim().isNotEmpty) {
      params['p_brand_slugs'] = [brandSlug.trim()];
    }

    try {
      final data = await _sb.rpc('get_top_deals', params: params);
      final results = (data as List<dynamic>)
          .whereType<Map<String, dynamic>>()
          .map(DealSummary.fromJson)
          .toList();

      final loweredFood = food.trim().toLowerCase();
      if (loweredFood.isEmpty) return results;

      return results.where((deal) {
        final haystack = [
          deal.title,
          deal.subtitle,
          deal.restaurant,
          deal.dealType,
        ].join(' ').toLowerCase();
        return haystack.contains(loweredFood);
      }).toList();
    } on PostgrestException catch (e) {
      throw Exception(e.message);
    }
  }

  Future<DealDetailResult> getDealDetail({
    required String accessToken,
    required String dealId,
    required String metric,
  }) async {
    try {
      final rawData = await _sb.rpc('get_deal_detail', params: {
        'p_deal_id': int.tryParse(dealId) ?? 0,
        'p_metric': _mapMetric(metric),
      });

      // RETURNS JSONB — unwrap various forms the client might give us
      Map<String, dynamic> json;
      if (rawData is Map<String, dynamic>) {
        json = rawData;
      } else if (rawData is List && rawData.isNotEmpty) {
        final first = rawData.first;
        if (first is Map<String, dynamic>) {
          // PostgREST wraps scalar RPC as [{fn_name: value}]
          final inner = first.values.first;
          json = inner is Map<String, dynamic>
              ? inner
              : jsonDecode(inner.toString()) as Map<String, dynamic>;
        } else {
          throw Exception('Unexpected RPC response type: ${first.runtimeType}');
        }
      } else if (rawData is String) {
        json = jsonDecode(rawData) as Map<String, dynamic>;
      } else {
        throw Exception(
          'Unexpected get_deal_detail response: ${rawData.runtimeType}',
        );
      }
      return DealDetailResult.fromJson(json);
    } on PostgrestException catch (e) {
      throw Exception(e.message);
    }
  }

  // ── Nearby Restaurants ────────────────────────────────────────────────────
  // Queries the public Overpass API directly — no backend required.

  Future<List<NearbyPlace>> getNearbyRestaurants({
    required double latitude,
    required double longitude,
    required String accessToken,
    int radiusMeters = 4000,
    int limit = 25,
    String? keyword,
    List<String> brands = const [],
  }) async {
    // Fetch more than needed from Overpass; we filter/trim after matching.
    final fetchN = (limit * 4).clamp(25, 200);
    final query = '[out:json][timeout:25];\n'
        '(\n'
        '  node["amenity"~"fast_food|restaurant"]'
        '(around:$radiusMeters,$latitude,$longitude);\n'
        '  way["amenity"~"fast_food|restaurant"]'
        '(around:$radiusMeters,$latitude,$longitude);\n'
        ');\n'
        'out center $fetchN;';

    final response = await http
        .post(
          Uri.parse('https://overpass-api.de/api/interpreter'),
          headers: {'Content-Type': 'application/x-www-form-urlencoded'},
          body: 'data=${Uri.encodeComponent(query)}',
        )
        .timeout(
          const Duration(seconds: 30),
          onTimeout: () =>
              throw Exception('Nearby restaurants request timed out.'),
        );

    if (response.statusCode != 200) {
      throw Exception('Overpass API error: ${response.statusCode}');
    }

    final data = jsonDecode(response.body) as Map<String, dynamic>;
    final elements = (data['elements'] as List<dynamic>? ?? [])
        .whereType<Map<String, dynamic>>()
        .toList();

    // Load known brands for slug matching (best-effort — skip if it fails).
    List<BrandReference> knownBrands = [];
    try {
      knownBrands = await getBrands(accessToken: accessToken);
    } catch (_) {}

    final nameToSlug = <String, String>{};
    final slugToRef = <String, BrandReference>{};
    for (final b in knownBrands) {
      nameToSlug[b.name.toLowerCase()] = b.slug;
      slugToRef[b.slug] = b;
    }

    final kw = keyword?.trim().toLowerCase();
    final places = <NearbyPlace>[];

    for (final el in elements) {
      if (places.length >= limit) break;

      final tags = (el['tags'] as Map<String, dynamic>? ?? const {});
      final name = (tags['name'] as String?)?.trim() ?? '';
      if (name.isEmpty) continue;

      // Coordinates: nodes have lat/lon directly; ways have a center object.
      final center = el['center'] as Map<String, dynamic>?;
      final lat =
          (el['lat'] as num?)?.toDouble() ??
          (center?['lat'] as num?)?.toDouble() ??
          0.0;
      final lon =
          (el['lon'] as num?)?.toDouble() ??
          (center?['lon'] as num?)?.toDouble() ??
          0.0;

      // Match against known brand names (exact then partial).
      String? brandSlug;
      String brandName = name;
      final lowerName = name.toLowerCase();

      if (nameToSlug.containsKey(lowerName)) {
        brandSlug = nameToSlug[lowerName];
        brandName = slugToRef[brandSlug]?.name ?? name;
      } else {
        for (final entry in nameToSlug.entries) {
          if (lowerName.contains(entry.key) || entry.key.contains(lowerName)) {
            brandSlug = entry.value;
            brandName = slugToRef[brandSlug]?.name ?? name;
            break;
          }
        }
      }

      // Keyword filter
      if (kw != null && kw.isNotEmpty && !lowerName.contains(kw)) continue;

      // Brand filter (only include if specific brands were requested)
      if (brands.isNotEmpty) {
        if (brandSlug == null || !brands.contains(brandSlug)) continue;
      }

      // Build a human-readable address from OSM tags when available.
      final street = tags['addr:street'] as String?;
      final houseNo = tags['addr:housenumber'] as String?;
      final city = tags['addr:city'] as String?;
      String? address;
      if (street != null) {
        address = [
          if (houseNo != null) houseNo,
          street,
          if (city != null) city,
        ].join(', ');
      }

      places.add(NearbyPlace(
        name: name,
        brand: brandName,
        brandSlug: brandSlug,
        hasDeals: brandSlug != null,
        latitude: lat,
        longitude: lon,
        address: address,
      ));
    }

    return places;
  }

  // ── Profile ───────────────────────────────────────────────────────────────

  /// Create (or upsert) a profile for a newly signed-up user.
  Future<UserProfile> createProfile({
    required String accessToken,
    required String username,
    required String displayName,
    List<String> foodPreferences = const [],
    String? goal,
    bool shareClaimedMeals = true,
  }) async {
    final uid = _sb.auth.currentUser?.id;
    if (uid == null) throw Exception('Not authenticated');

    try {
      final data = await _sb
          .from('profiles')
          .upsert(
            {
              'user_id': uid,
              'username': username.trim().toLowerCase(),
              'display_name': displayName.trim(),
              'food_preferences': foodPreferences,
              if (goal != null) 'goal': goal,
              'share_claimed_meals': shareClaimedMeals,
            },
            onConflict: 'user_id',
          )
          .select()
          .single();
      return UserProfile.fromJson(data);
    } on PostgrestException catch (e) {
      throw Exception(e.message);
    }
  }

  /// Fetch the current user's profile. Returns null if not yet created.
  Future<UserProfile?> getMyProfile({required String accessToken}) async {
    final uid = _sb.auth.currentUser?.id;
    if (uid == null) return null;

    try {
      final data = await _sb
          .from('profiles')
          .select()
          .eq('user_id', uid)
          .single();
      return UserProfile.fromJson(data);
    } on PostgrestException catch (e) {
      if (e.code == 'PGRST116') return null; // No rows found
      throw Exception(e.message);
    }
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
    final uid = _sb.auth.currentUser?.id;
    if (uid == null) throw Exception('Not authenticated');

    final body = <String, dynamic>{};
    if (username != null) body['username'] = username.trim().toLowerCase();
    if (displayName != null) body['display_name'] = displayName.trim();
    if (bio != null) body['bio'] = bio.trim();
    if (foodPreferences != null) body['food_preferences'] = foodPreferences;
    if (goal != null) body['goal'] = goal;
    if (shareClaimedMeals != null) body['share_claimed_meals'] = shareClaimedMeals;

    try {
      final data = await _sb
          .from('profiles')
          .update(body)
          .eq('user_id', uid)
          .select()
          .single();
      return UserProfile.fromJson(data);
    } on PostgrestException catch (e) {
      throw Exception(e.message);
    }
  }

  // ── Friends ───────────────────────────────────────────────────────────────

  Future<List<Friendship>> getFriends({required String accessToken}) async {
    final uid = _sb.auth.currentUser?.id;
    if (uid == null) return [];

    try {
      final rows = await _sb
          .from('friendships')
          .select('id, requester_id, addressee_id, status, created_at')
          .or('requester_id.eq.$uid,addressee_id.eq.$uid')
          .eq('status', 'accepted');
      return _enrichFriendships(uid, rows as List<dynamic>);
    } on PostgrestException catch (e) {
      throw Exception(e.message);
    }
  }

  Future<List<Friendship>> getFriendRequests({
    required String accessToken,
  }) async {
    final uid = _sb.auth.currentUser?.id;
    if (uid == null) return [];

    try {
      final rows = await _sb
          .from('friendships')
          .select('id, requester_id, addressee_id, status, created_at')
          .eq('addressee_id', uid)
          .eq('status', 'pending');
      return _enrichFriendships(uid, rows as List<dynamic>);
    } on PostgrestException catch (e) {
      throw Exception(e.message);
    }
  }

  /// Joins friendship rows with profile data to produce [Friendship] objects.
  Future<List<Friendship>> _enrichFriendships(
    String uid,
    List<dynamic> rows,
  ) async {
    if (rows.isEmpty) return [];

    final cast = rows.cast<Map<String, dynamic>>();
    final otherIds = cast.map((r) {
      return (r['requester_id'] as String) == uid
          ? r['addressee_id'] as String
          : r['requester_id'] as String;
    }).toSet().toList();

    final profileRows = await _sb
        .from('profiles')
        .select('user_id, username, display_name, avatar_url')
        .inFilter('user_id', otherIds);

    final profileMap = <String, Map<String, dynamic>>{
      for (final p in (profileRows as List<dynamic>).cast<Map<String, dynamic>>())
        p['user_id'] as String: p,
    };

    return cast.map((row) {
      final otherId = (row['requester_id'] as String) == uid
          ? row['addressee_id'] as String
          : row['requester_id'] as String;
      final profile = profileMap[otherId] ?? {};
      return Friendship.fromJson({
        'id': row['id'],
        'other_user_id': otherId,
        'other_username': profile['username'] ?? '',
        'other_display_name': profile['display_name'] ?? '',
        'other_avatar_url': profile['avatar_url'],
        'status': row['status'],
        'created_at': row['created_at'],
      });
    }).toList();
  }

  Future<void> sendFriendRequest({
    required String accessToken,
    required String username,
  }) async {
    final uid = _sb.auth.currentUser?.id;
    if (uid == null) throw Exception('Not authenticated');

    final target = await _sb
        .from('profiles')
        .select('user_id')
        .eq('username', username.trim().toLowerCase())
        .limit(1);
    if ((target as List).isEmpty) throw Exception('User not found: $username');
    final targetId = target.first['user_id'] as String;

    try {
      await _sb.from('friendships').insert({
        'requester_id': uid,
        'addressee_id': targetId,
        'status': 'pending',
      });
    } on PostgrestException catch (e) {
      throw Exception(e.message);
    }
  }

  Future<void> acceptFriendRequest({
    required String accessToken,
    required String username,
  }) async {
    final uid = _sb.auth.currentUser?.id;
    if (uid == null) throw Exception('Not authenticated');

    final target = await _sb
        .from('profiles')
        .select('user_id')
        .eq('username', username.trim().toLowerCase())
        .limit(1);
    if ((target as List).isEmpty) throw Exception('User not found: $username');
    final requesterId = target.first['user_id'] as String;

    try {
      await _sb
          .from('friendships')
          .update({'status': 'accepted'})
          .eq('requester_id', requesterId)
          .eq('addressee_id', uid)
          .eq('status', 'pending');
    } on PostgrestException catch (e) {
      throw Exception(e.message);
    }
  }

  Future<void> declineFriendRequest({
    required String accessToken,
    required String username,
  }) async {
    final uid = _sb.auth.currentUser?.id;
    if (uid == null) throw Exception('Not authenticated');

    final target = await _sb
        .from('profiles')
        .select('user_id')
        .eq('username', username.trim().toLowerCase())
        .limit(1);
    if ((target as List).isEmpty) return;
    final requesterId = target.first['user_id'] as String;

    try {
      await _sb
          .from('friendships')
          .delete()
          .eq('requester_id', requesterId)
          .eq('addressee_id', uid)
          .eq('status', 'pending');
    } on PostgrestException catch (e) {
      throw Exception(e.message);
    }
  }

  Future<void> removeFriend({
    required String accessToken,
    required String username,
  }) async {
    final uid = _sb.auth.currentUser?.id;
    if (uid == null) throw Exception('Not authenticated');

    final target = await _sb
        .from('profiles')
        .select('user_id')
        .eq('username', username.trim().toLowerCase())
        .limit(1);
    if ((target as List).isEmpty) return;
    final otherId = target.first['user_id'] as String;

    try {
      await _sb.from('friendships').delete().or(
        'and(requester_id.eq.$uid,addressee_id.eq.$otherId),'
        'and(requester_id.eq.$otherId,addressee_id.eq.$uid)',
      );
    } on PostgrestException catch (e) {
      throw Exception(e.message);
    }
  }

  // ── Saved Deals ───────────────────────────────────────────────────────────

  Future<List<SavedDeal>> getSavedDeals({
    required String accessToken,
    int limit = 50,
  }) async {
    final uid = _sb.auth.currentUser?.id;
    if (uid == null) return [];

    try {
      final data = await _sb
          .from('saved_deals')
          .select(
            'id, deal_id, saved_at, '
            'deal:deals!deal_id(title, brand:brands!brand_id(slug, name))',
          )
          .eq('user_id', uid)
          .order('saved_at', ascending: false)
          .limit(limit);
      return (data as List<dynamic>)
          .whereType<Map<String, dynamic>>()
          .map(_savedDealFromRow)
          .toList();
    } on PostgrestException catch (e) {
      throw Exception(e.message);
    }
  }

  static SavedDeal _savedDealFromRow(Map<String, dynamic> row) {
    final deal = row['deal'] as Map<String, dynamic>? ?? {};
    final brand = deal['brand'] as Map<String, dynamic>? ?? {};
    return SavedDeal.fromJson({
      'id': row['id'],
      'deal_id': row['deal_id'],
      'deal_title': deal['title'] ?? '',
      'brand_name': brand['name'] ?? '',
      'brand_slug': brand['slug'] ?? '',
      'saved_at': row['saved_at'],
    });
  }

  Future<void> saveDeal({
    required String accessToken,
    required int dealId,
  }) async {
    final uid = _sb.auth.currentUser?.id;
    if (uid == null) throw Exception('Not authenticated');

    try {
      await _sb.from('saved_deals').upsert(
        {'user_id': uid, 'deal_id': dealId},
        onConflict: 'user_id,deal_id',
      );
    } on PostgrestException catch (e) {
      throw Exception(e.message);
    }
  }

  Future<void> unsaveDeal({
    required String accessToken,
    required int dealId,
  }) async {
    final uid = _sb.auth.currentUser?.id;
    if (uid == null) throw Exception('Not authenticated');

    try {
      await _sb
          .from('saved_deals')
          .delete()
          .eq('user_id', uid)
          .eq('deal_id', dealId);
    } on PostgrestException catch (e) {
      throw Exception(e.message);
    }
  }

  // ── Social Feed ───────────────────────────────────────────────────────────

  Future<List<FeedEvent>> getSocialFeed({
    required String accessToken,
    int limit = 50,
  }) async {
    try {
      final data = await _sb
          .from('v_friends_feed')
          .select()
          .limit(limit);
      return (data as List<dynamic>)
          .whereType<Map<String, dynamic>>()
          .map(FeedEvent.fromJson)
          .toList();
    } on PostgrestException catch (e) {
      throw Exception(e.message);
    }
  }

  // ── Claimed Deals ─────────────────────────────────────────────────────────

  Future<List<ClaimedDeal>> getClaimedDeals({
    required String accessToken,
    int limit = 50,
  }) async {
    final uid = _sb.auth.currentUser?.id;
    if (uid == null) return [];

    try {
      final data = await _sb
          .from('claimed_deals')
          .select(
            'id, deal_id, rating, shared_with_friends, claimed_at, archived_at, '
            'deal:deals!deal_id(title, brand:brands!brand_id(slug, name))',
          )
          .eq('user_id', uid)
          .order('claimed_at', ascending: false)
          .limit(limit);
      return (data as List<dynamic>)
          .whereType<Map<String, dynamic>>()
          .map(_claimedDealFromRow)
          .toList();
    } on PostgrestException catch (e) {
      throw Exception(e.message);
    }
  }

  static ClaimedDeal _claimedDealFromRow(Map<String, dynamic> row) {
    final deal = row['deal'] as Map<String, dynamic>? ?? {};
    final brand = deal['brand'] as Map<String, dynamic>? ?? {};
    return ClaimedDeal.fromJson({
      'id': row['id'],
      'deal_id': row['deal_id'],
      'deal_title': deal['title'] ?? '',
      'brand_name': brand['name'] ?? '',
      'brand_slug': brand['slug'] ?? '',
      'rating': row['rating'],
      'shared_with_friends': row['shared_with_friends'],
      'claimed_at': row['claimed_at'],
      'archived_at': row['archived_at'],
    });
  }

  Future<ClaimedDeal> claimDeal({
    required String accessToken,
    required int dealId,
    int? rating,
    bool archive = false,
    bool? sharedWithFriends,
  }) async {
    final uid = _sb.auth.currentUser?.id;
    if (uid == null) throw Exception('Not authenticated');

    try {
      // Record the claim
      final data = await _sb
          .from('claimed_deals')
          .insert({
            'user_id': uid,
            'deal_id': dealId,
            if (rating != null) 'rating': rating,
            'shared_with_friends': sharedWithFriends ?? false,
          })
          .select(
            'id, deal_id, rating, shared_with_friends, claimed_at, archived_at, '
            'deal:deals!deal_id(title, brand:brands!brand_id(slug, name))',
          )
          .single();

      // For one-time / new-user deals, also archive so they stop showing up
      if (archive) {
        await _sb.from('archived_deals').upsert(
          {'user_id': uid, 'deal_id': dealId, 'reason': 'claimed'},
          onConflict: 'user_id,deal_id',
        );
      }

      return _claimedDealFromRow(data);
    } on PostgrestException catch (e) {
      throw Exception(e.message);
    }
  }

  // ── Archived Deals ────────────────────────────────────────────────────────

  Future<List<ArchivedDeal>> getArchivedDeals({
    required String accessToken,
    int limit = 200,
  }) async {
    final uid = _sb.auth.currentUser?.id;
    if (uid == null) return [];

    try {
      final data = await _sb
          .from('archived_deals')
          .select(
            'id, deal_id, reason, created_at, '
            'deal:deals!deal_id(title, brand:brands!brand_id(slug, name))',
          )
          .eq('user_id', uid)
          .order('created_at', ascending: false)
          .limit(limit);
      return (data as List<dynamic>)
          .whereType<Map<String, dynamic>>()
          .map(_archivedDealFromRow)
          .toList();
    } on PostgrestException catch (e) {
      throw Exception(e.message);
    }
  }

  static ArchivedDeal _archivedDealFromRow(Map<String, dynamic> row) {
    final deal = row['deal'] as Map<String, dynamic>? ?? {};
    final brand = deal['brand'] as Map<String, dynamic>? ?? {};
    return ArchivedDeal.fromJson({
      'id': row['id'],
      'deal_id': row['deal_id'],
      'deal_title': deal['title'] ?? '',
      'brand_name': brand['name'] ?? '',
      'brand_slug': brand['slug'] ?? '',
      'reason': row['reason'],
      'archived_at': row['created_at'], // table uses created_at
    });
  }

  Future<ArchivedDeal> archiveDeal({
    required String accessToken,
    required int dealId,
    String reason = 'claimed',
  }) async {
    final uid = _sb.auth.currentUser?.id;
    if (uid == null) throw Exception('Not authenticated');

    try {
      final data = await _sb
          .from('archived_deals')
          .upsert(
            {'user_id': uid, 'deal_id': dealId, 'reason': reason},
            onConflict: 'user_id,deal_id',
          )
          .select(
            'id, deal_id, reason, created_at, '
            'deal:deals!deal_id(title, brand:brands!brand_id(slug, name))',
          )
          .single();
      return _archivedDealFromRow(data);
    } on PostgrestException catch (e) {
      throw Exception(e.message);
    }
  }

  Future<void> unarchiveDeal({
    required String accessToken,
    required int dealId,
  }) async {
    final uid = _sb.auth.currentUser?.id;
    if (uid == null) throw Exception('Not authenticated');

    try {
      await _sb
          .from('archived_deals')
          .delete()
          .eq('user_id', uid)
          .eq('deal_id', dealId);
    } on PostgrestException catch (e) {
      throw Exception(e.message);
    }
  }

  // ── Helpers ───────────────────────────────────────────────────────────────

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
