import 'dart:convert';

import 'package:shared_preferences/shared_preferences.dart';

class ClaimedDealRecord {
  ClaimedDealRecord({
    required this.dealId,
    required this.dealTitle,
    required this.brandName,
    required this.claimedAt,
    required this.sharedWithFriends,
    this.rating,
  });

  final String dealId;
  final String dealTitle;
  final String brandName;
  final DateTime claimedAt;
  final bool sharedWithFriends;
  final double? rating;

  Map<String, dynamic> toJson() => {
    'deal_id': dealId,
    'deal_title': dealTitle,
    'brand_name': brandName,
    'claimed_at': claimedAt.toIso8601String(),
    'shared_with_friends': sharedWithFriends,
    'rating': rating,
  };

  factory ClaimedDealRecord.fromJson(Map<String, dynamic> json) {
    return ClaimedDealRecord(
      dealId: (json['deal_id'] ?? '').toString(),
      dealTitle: (json['deal_title'] ?? '').toString(),
      brandName: (json['brand_name'] ?? '').toString(),
      claimedAt:
          DateTime.tryParse((json['claimed_at'] ?? '').toString()) ??
          DateTime.now(),
      sharedWithFriends: json['shared_with_friends'] == true,
      rating: (json['rating'] as num?)?.toDouble(),
    );
  }
}

class LocalSocialState {
  static const _shareEatsEnabledKey = 'share_eats_enabled';
  static const _archivedDealsKey = 'archived_deal_ids';
  static const _claimedDealsKey = 'claimed_deals';

  static Future<SharedPreferences> _prefs() => SharedPreferences.getInstance();

  static Future<bool> getShareEatsEnabled() async {
    final prefs = await _prefs();
    return prefs.getBool(_shareEatsEnabledKey) ?? true;
  }

  static Future<void> setShareEatsEnabled(bool value) async {
    final prefs = await _prefs();
    await prefs.setBool(_shareEatsEnabledKey, value);
  }

  static Future<Set<String>> getArchivedDealIds() async {
    final prefs = await _prefs();
    return (prefs.getStringList(_archivedDealsKey) ?? const []).toSet();
  }

  static Future<void> archiveDeal(String dealId) async {
    final prefs = await _prefs();
    final archived = (prefs.getStringList(_archivedDealsKey) ?? const [])
        .toSet();
    archived.add(dealId);
    await prefs.setStringList(_archivedDealsKey, archived.toList()..sort());
  }

  static Future<void> unarchiveDeal(String dealId) async {
    final prefs = await _prefs();
    final archived = (prefs.getStringList(_archivedDealsKey) ?? const [])
        .toSet();
    archived.remove(dealId);
    await prefs.setStringList(_archivedDealsKey, archived.toList()..sort());
  }

  static Future<List<ClaimedDealRecord>> getClaimedDeals() async {
    final prefs = await _prefs();
    final encoded = prefs.getStringList(_claimedDealsKey) ?? const [];
    final parsed = encoded
        .map((row) => jsonDecode(row) as Map<String, dynamic>)
        .map(ClaimedDealRecord.fromJson)
        .toList();
    parsed.sort((a, b) => b.claimedAt.compareTo(a.claimedAt));
    return parsed;
  }

  static Future<void> addClaimedDeal(ClaimedDealRecord record) async {
    final prefs = await _prefs();
    final claims = await getClaimedDeals();
    claims.removeWhere((claim) => claim.dealId == record.dealId);
    claims.insert(0, record);
    final limited = claims
        .take(100)
        .map((claim) => jsonEncode(claim.toJson()))
        .toList();
    await prefs.setStringList(_claimedDealsKey, limited);
  }
}
