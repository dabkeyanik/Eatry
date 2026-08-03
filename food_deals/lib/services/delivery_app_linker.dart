import 'package:flutter/foundation.dart' show kIsWeb;
import 'package:url_launcher/url_launcher.dart';

/// Reusable deep-link launcher for delivery marketplace apps.
///
/// Required storeData keys (best effort):
/// - `storeSlug` (DoorDash or Uber)
/// - `storeUuid` (Uber Eats strongly preferred)
/// - `listingUrl` (web listing URL fallback)
/// - `itemSlug` (optional, currently appended as query metadata only)
///
/// iOS config note (for canLaunch on custom schemes):
/// Add URL schemes under `LSApplicationQueriesSchemes` in `ios/Runner/Info.plist`:
/// - `doordash`
/// - `ubereats`
///
/// Android config note (for package visibility when checking custom schemes):
/// Add `<queries>` intents in `android/app/src/main/AndroidManifest.xml` for
/// schemes `doordash` and `ubereats` with ACTION_VIEW.
class DeliveryAppLinker {
  static Future<bool> openStore({
    required String platform,
    required Map<String, dynamic> storeData,
  }) async {
    final normalized = platform.trim().toLowerCase();
    final links = _buildLinks(normalized, storeData);
    if (links == null) {
      return false;
    }

    if (kIsWeb) {
      // A browser cannot hand off to a native app: url_launcher_web only
      // supports http/https/mailto/tel/sms, so probing `doordash://` just
      // wastes a round trip and returns false anyway.
      //
      // More importantly, this launch must stay in the same call stack as the
      // tap that triggered it. Any `await` first detaches it from the user
      // gesture, which is precisely what popup blockers reject. So no awaits.
      return launchUrl(links.webUri);
    }

    try {
      // 1) Try explicit app URI scheme first when we can construct one.
      if (links.appUri != null) {
        final canOpenApp = await canLaunchUrl(links.appUri!);
        if (canOpenApp) {
          final launched = await launchUrl(
            links.appUri!,
            mode: LaunchMode.externalApplication,
          );
          if (launched) {
            return true;
          }
        }
      }

      // 2) Try universal/app link in non-browser mode (opens native app if installed).
      final launchedUniversal = await launchUrl(
        links.webUri,
        mode: LaunchMode.externalNonBrowserApplication,
      );
      if (launchedUniversal) {
        return true;
      }

      // 3) Browser fallback if native app cannot be opened.
      return await launchUrl(
        links.webUri,
        mode: LaunchMode.externalApplication,
      );
    } catch (_) {
      // Final fallback to browser on any launcher exception.
      return launchUrl(links.webUri, mode: LaunchMode.externalApplication);
    }
  }

  static _PlatformLinks? _buildLinks(
    String platform,
    Map<String, dynamic> storeData,
  ) {
    final listingUrl = (storeData['listingUrl'] ?? '').toString().trim();
    final storeSlug = (storeData['storeSlug'] ?? '').toString().trim();
    final storeUuid = (storeData['storeUuid'] ?? '').toString().trim();
    final itemSlug = (storeData['itemSlug'] ?? '').toString().trim();

    if (platform == 'doordash') {
      final slug = storeSlug.isNotEmpty
          ? storeSlug
          : _extractDoorDashSlug(listingUrl);
      if (slug.isEmpty) {
        return null;
      }

      final web = Uri.parse('https://www.doordash.com/store/$slug/');
      final app = Uri.parse('doordash://store/$slug');
      return _PlatformLinks(
        webUri: _appendItemHint(web, itemSlug),
        appUri: app,
      );
    }

    if (platform == 'ubereats') {
      final slug = storeSlug.isNotEmpty
          ? storeSlug
          : _extractUberSlug(listingUrl);
      final uuid = storeUuid.isNotEmpty
          ? storeUuid
          : _extractUberUuid(listingUrl);

      if (uuid.isEmpty) {
        // Uber native scheme needs UUID; if absent, we can still use web listing fallback.
        if (listingUrl.isNotEmpty) {
          return _PlatformLinks(webUri: Uri.parse(listingUrl), appUri: null);
        }
        return null;
      }

      final web = slug.isNotEmpty
          ? Uri.parse('https://www.ubereats.com/store/$slug/$uuid')
          : Uri.parse('https://www.ubereats.com/store/$uuid');
      final app = Uri.parse('ubereats://store/$uuid');
      return _PlatformLinks(
        webUri: _appendItemHint(web, itemSlug),
        appUri: app,
      );
    }

    return null;
  }

  static Uri _appendItemHint(Uri base, String itemSlug) {
    if (itemSlug.isEmpty) {
      return base;
    }
    final qp = Map<String, String>.from(base.queryParameters);
    qp['item'] = itemSlug;
    return base.replace(queryParameters: qp);
  }

  static String _extractDoorDashSlug(String listingUrl) {
    final match = RegExp(
      r'doordash\.com/store/([^/?#]+)',
      caseSensitive: false,
    ).firstMatch(listingUrl);
    return match?.group(1)?.trim() ?? '';
  }

  static String _extractUberSlug(String listingUrl) {
    final match = RegExp(
      r'ubereats\.com/store/([^/?#]+)',
      caseSensitive: false,
    ).firstMatch(listingUrl);
    return match?.group(1)?.trim() ?? '';
  }

  static String _extractUberUuid(String listingUrl) {
    final match = RegExp(
      r'ubereats\.com/store/[^/?#]+/([0-9a-fA-F\-]{16,})',
      caseSensitive: false,
    ).firstMatch(listingUrl);
    return match?.group(1)?.trim() ?? '';
  }
}

class _PlatformLinks {
  const _PlatformLinks({required this.webUri, required this.appUri});

  final Uri webUri;
  final Uri? appUri;
}
