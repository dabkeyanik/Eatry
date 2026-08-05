import 'package:flutter/material.dart';
import 'package:supabase_flutter/supabase_flutter.dart';

import 'brand_screen.dart';
import 'onboarding_screen.dart';

/// Resolves `/brand/<slug>` — a brand page arrived at from a shared link
/// rather than by tapping through the app — into [BrandScreen].
///
/// Mirrors `DealLinkScreen`'s session gate: `get_top_items` itself is granted
/// to `anon`, but public, no-login browsing is Phase 4.1 and not built yet, so
/// a signed-out visitor falls through to onboarding rather than being the
/// first screen to try anonymous access.
class BrandLinkScreen extends StatelessWidget {
  const BrandLinkScreen({required this.brandSlug, super.key});

  final String brandSlug;

  @override
  Widget build(BuildContext context) {
    final session = Supabase.instance.client.auth.currentSession;
    if (session == null) {
      return const OnboardingScreen();
    }
    return BrandScreen(brandSlug: brandSlug, accessToken: session.accessToken);
  }
}
