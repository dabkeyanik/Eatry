import 'package:flutter/material.dart';
import 'package:supabase_flutter/supabase_flutter.dart';

import 'brand_screen.dart';

/// Resolves `/brand/<slug>` — a brand page arrived at from a shared link
/// rather than by tapping through the app — into [BrandScreen].
///
/// `get_top_items` is granted to `anon`, so a signed-out visitor gets the
/// same brand page a signed-in one does — public, no-login browsing (Phase
/// 4.1). The empty-string fallback is inert for this read; see
/// `HomeScreen.accessToken`'s doc comment.
class BrandLinkScreen extends StatelessWidget {
  const BrandLinkScreen({required this.brandSlug, super.key});

  final String brandSlug;

  @override
  Widget build(BuildContext context) {
    final session = Supabase.instance.client.auth.currentSession;
    return BrandScreen(
      brandSlug: brandSlug,
      accessToken: session?.accessToken ?? '',
    );
  }
}
