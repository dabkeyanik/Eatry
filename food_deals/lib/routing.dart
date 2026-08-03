import 'package:flutter/foundation.dart' show kIsWeb;
import 'package:flutter/material.dart';

import 'screens/deal_link_screen.dart';

/// Shareable deal path, e.g. `/deals/1234`.
///
/// This deliberately matches the link the deal share sheet has always emitted
/// (`https://foodeals.app/deals/<id>`), so links shared before the web build
/// existed now resolve instead of 404-ing.
final RegExp _dealPath = RegExp(r'^/deals/(\d+)/?$');

/// Builds the shareable path for a deal.
String dealPath(String dealId) => '/deals/$dealId';

/// Absolute share URL for a deal.
///
/// On web this points at the origin actually being browsed, so links copied
/// from a staging or preview deployment stay on that deployment instead of
/// silently pointing at production.
String dealShareUrl(String dealId) {
  final path = dealPath(dealId);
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
  final dealMatch = _dealPath.firstMatch(Uri.parse(initialRoute).path);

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

  // Anything unrecognised (including `/`) lands on the normal session-resolved
  // entry screen rather than an error page.
  return MaterialPageRoute<void>(
    settings: settings,
    builder: (_) => rootScreen,
  );
}
