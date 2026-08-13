import 'package:flutter/foundation.dart' show kIsWeb;
import 'package:flutter/material.dart';

import 'screens/brand_link_screen.dart';
import 'screens/deal_link_screen.dart';

/// Shareable deal path, e.g. `/app/deals/1234`.
///
/// Lives under `/app` because the site root now serves the marketing site
/// (`website/`) — the Flutter app itself is mounted at `/app`
/// (`--base-href=/app/`, see `render.yaml`). A bare `/deals/<id>` link
/// (from before this split, or already shared) 302s to this path server-side
/// — see `render.yaml`'s `/deals/:id` rewrite rule — rather than needing to
/// be understood here too.
final RegExp _dealPath = RegExp(r'^/app/deals/(\d+)/?$');

/// Brand page path, e.g. `/app/brand/taco_bell` (Phase 2.4). The slug is the
/// same one `get_top_items`/`ItemSummary.brandSlug` already use, so no
/// separate slugification step exists to drift out of sync with the
/// database.
final RegExp _brandPath = RegExp(r'^/app/brand/([a-z0-9_-]+)/?$');

/// Builds the shareable path for a deal.
String dealPath(String dealId) => '/app/deals/$dealId';

/// Builds the shareable path for a brand page.
String brandPath(String brandSlug) => '/app/brand/$brandSlug';

/// Absolute share URL for a deal.
///
/// On web this points at the origin actually being browsed, so links copied
/// from a staging or preview deployment stay on that deployment instead of
/// silently pointing at production.
String dealShareUrl(String dealId) {
  final path = dealPath(dealId);
  return kIsWeb ? '${Uri.base.origin}$path' : 'https://foodeals.app$path';
}

/// Absolute share URL for a brand page.
String brandShareUrl(String brandSlug) {
  final path = brandPath(brandSlug);
  return kIsWeb ? '${Uri.base.origin}$path' : 'https://foodeals.app$path';
}

/// Seeds the navigator stack for the URL the app was opened at.
///
/// A deep-linked deal gets the root screen pushed *underneath* it, so browser
/// back (and the screen's own back button) lands on the app rather than on a
/// dead end with nothing to pop.
List<Route<dynamic>> buildInitialRoutes(
  String initialRoute,
  Widget rootScreen,
) {
  final path = Uri.parse(initialRoute).path;
  final dealMatch = _dealPath.firstMatch(path);
  final brandMatch = _brandPath.firstMatch(path);

  return <Route<dynamic>>[
    MaterialPageRoute<void>(
      settings: const RouteSettings(name: '/'),
      builder: (_) => rootScreen,
    ),
    if (dealMatch != null)
      MaterialPageRoute<void>(
        settings: RouteSettings(name: initialRoute),
        builder: (_) => DealLinkScreen(dealId: dealMatch.group(1)!),
      ),
    if (brandMatch != null)
      MaterialPageRoute<void>(
        settings: RouteSettings(name: initialRoute),
        builder: (_) => BrandLinkScreen(brandSlug: brandMatch.group(1)!),
      ),
  ];
}

/// Resolves browser URLs to screens.
///
/// Only the deep-linkable entry points live here. Ordinary in-app navigation
/// keeps using `Navigator.push`, which Flutter web already wires to the browser
/// back button.
Route<dynamic>? generateRoute(RouteSettings settings, Widget rootScreen) {
  final name = settings.name ?? '/';
  final path = Uri.parse(name).path;

  final dealMatch = _dealPath.firstMatch(path);
  if (dealMatch != null) {
    final dealId = dealMatch.group(1)!;
    return MaterialPageRoute<void>(
      settings: settings,
      builder: (_) => DealLinkScreen(dealId: dealId),
    );
  }

  final brandMatch = _brandPath.firstMatch(path);
  if (brandMatch != null) {
    final brandSlug = brandMatch.group(1)!;
    return MaterialPageRoute<void>(
      settings: settings,
      builder: (_) => BrandLinkScreen(brandSlug: brandSlug),
    );
  }

  // Anything unrecognised (including `/`) lands on the normal session-resolved
  // entry screen rather than an error page.
  return MaterialPageRoute<void>(
    settings: settings,
    builder: (_) => rootScreen,
  );
}
