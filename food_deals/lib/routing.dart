import 'package:flutter/foundation.dart' show kIsWeb;
import 'package:flutter/material.dart';

import 'screens/brand_link_screen.dart';
import 'screens/deal_link_screen.dart';
import 'walk_in/walk_in_screen.dart';

/// Where the app is served on the web (`--base-href=/app/`, see
/// `render.yaml`): the site root is the marketing site (`website/`).
///
/// Flutter's path URL strategy strips this base before routing and adds it
/// back to every route name it shows, so route names here are relative to
/// the app (`/deals/1234`), while links shared outside the app carry it
/// (`/app/deals/1234`). The patterns below also accept the prefix, for a
/// native app opened from a full link and for the doubled `/app/app/...`
/// URLs older builds showed.
const appBase = '/app';

/// A deal, e.g. `/deals/1234`.
final RegExp _dealPath = RegExp(r'^(?:/app)?/deals/(\d+)/?$');

/// A brand's ranked menu, e.g. `/brand/taco_bell`. The slug is the one
/// `get_top_items` / `ItemSummary.brandSlug` already use.
final RegExp _brandPath = RegExp(r'^(?:/app)?/brand/([a-z0-9_-]+)/?$');

/// The walk-in screen, e.g. `/here?chain=mcdonalds`: the app's version of
/// the site's `/here/?chain=` links. `chain` is the site's URL slug (or the
/// database slug); without it the screen finds the store from the user's
/// location.
final RegExp _herePath = RegExp(r'^(?:/app)?/here/?$');

String? _hereChain(Uri uri) {
  final chain = uri.queryParameters['chain']?.trim().toLowerCase();
  return chain != null && RegExp(r'^[a-z0-9_-]{1,40}$').hasMatch(chain) ? chain : null;
}

/// The route name for a deal (relative to the app).
String dealPath(String dealId) => '/deals/$dealId';

/// The route name for a brand page (relative to the app).
String brandPath(String brandSlug) => '/brand/$brandSlug';

/// On web, the origin actually being browsed, so links copied from a
/// preview deployment stay on it.
String get _origin => kIsWeb ? Uri.base.origin : 'https://eatry-web.onrender.com';

/// Absolute share URL for a deal.
String dealShareUrl(String dealId) => '$_origin$appBase${dealPath(dealId)}';

/// Absolute share URL for a brand page.
String brandShareUrl(String brandSlug) => '$_origin$appBase${brandPath(brandSlug)}';

/// Seeds the navigator stack for the URL the app was opened at.
///
/// A deep-linked deal gets the root screen pushed *underneath* it, so browser
/// back (and the screen's own back button) lands on the app rather than on a
/// dead end with nothing to pop.
List<Route<dynamic>> buildInitialRoutes(
  String initialRoute,
  Widget rootScreen,
) {
  final uri = Uri.parse(initialRoute);
  final path = uri.path;
  final dealMatch = _dealPath.firstMatch(path);
  final brandMatch = _brandPath.firstMatch(path);
  final here = _herePath.hasMatch(path);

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
    if (here)
      MaterialPageRoute<void>(
        settings: RouteSettings(name: initialRoute),
        builder: (_) => WalkInScreen(initialBrandSlug: _hereChain(uri)),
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
  final uri = Uri.parse(name);
  final path = uri.path;

  if (_herePath.hasMatch(path)) {
    return MaterialPageRoute<void>(
      settings: settings,
      builder: (_) => WalkInScreen(initialBrandSlug: _hereChain(uri)),
    );
  }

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
