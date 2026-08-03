import 'package:flutter/material.dart';
import 'package:food_deals/screens/login_screen.dart';
import 'package:food_deals/screens/signup_screen.dart';
import 'package:food_deals/services/api_service.dart';
import 'package:food_deals/theme/tokens.dart';
import 'package:food_deals/widgets/controls.dart';
import 'package:food_deals/widgets/responsive.dart';

class OnboardingScreen extends StatelessWidget {
  const OnboardingScreen({
    super.key,
    this.apiService,
    this.enableLocationLookup = true,
    this.enableMap = true,
  });

  final ApiService? apiService;
  final bool enableLocationLookup;
  final bool enableMap;

  static const _eyebrow = 'EATRY — SMART DEALS';
  static const _headlineLead = 'Find the Best Deals in Your ';
  static const _headlineAccent = 'City.';
  static const _subhead =
      'We rank fast-food deals by protein per dollar, so you always know what '
      "you're actually getting for your money.";

  void _openSignup(BuildContext context) {
    Navigator.push(
      context,
      MaterialPageRoute(
        builder: (context) => SignupScreen(
          apiService: apiService,
          enableLocationLookup: enableLocationLookup,
          enableMap: enableMap,
        ),
      ),
    );
  }

  void _openLogin(BuildContext context) {
    Navigator.push(
      context,
      MaterialPageRoute(
        builder: (context) => LoginScreen(
          apiService: apiService,
          enableLocationLookup: enableLocationLookup,
          enableMap: enableMap,
        ),
      ),
    );
  }

  Widget _copy(BuildContext context, {required bool wide}) {
    return Column(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: wide
          ? CrossAxisAlignment.start
          : CrossAxisAlignment.center,
      children: [
        Text(_eyebrow, style: AppText.micro.copyWith(color: AppColors.coral)),
        const SizedBox(height: AppSpacing.md),
        Text.rich(
          TextSpan(
            children: [
              TextSpan(text: _headlineLead),
              TextSpan(
                text: _headlineAccent,
                style: TextStyle(color: AppColors.coral),
              ),
            ],
          ),
          style: wide
              ? AppText.display.copyWith(fontSize: 46)
              : AppText.display,
          textAlign: wide ? TextAlign.left : TextAlign.center,
        ),
        const SizedBox(height: AppSpacing.lg),
        Text(
          _subhead,
          style: AppText.body.copyWith(
            fontSize: wide ? 16 : 15,
            color: AppColors.inkSecondary,
            height: 1.5,
          ),
          textAlign: wide ? TextAlign.left : TextAlign.center,
        ),
        const SizedBox(height: AppSpacing.xxl),
        // Capped rather than full-bleed: a pill button stretched across half a
        // monitor stops reading as a button.
        ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 340),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              PillButton(
                label: "Get Started — it's free",
                onPressed: () => _openSignup(context),
              ),
              const SizedBox(height: AppSpacing.md),
              PillButton(
                label: 'Already have an account? Log In',
                variant: PillVariant.secondary,
                onPressed: () => _openLogin(context),
              ),
            ],
          ),
        ),
      ],
    );
  }

  /// Desktop: art and copy side by side, the art bleeding to the window edge.
  Widget _wideLayout(BuildContext context) {
    return Row(
      // Stretch, so the art panel runs the full height of the window rather
      // than floating as a band across the middle of it.
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        const Expanded(child: _RankIllustration()),
        Expanded(
          child: SingleChildScrollView(
            padding: const EdgeInsets.symmetric(horizontal: 56, vertical: 48),
            child: SafeArea(child: _copy(context, wide: true)),
          ),
        ),
      ],
    );
  }

  /// Phone: art on top, copy beneath it.
  Widget _narrowLayout(BuildContext context) {
    final tall = MediaQuery.of(context).size.height >= 700;

    return SingleChildScrollView(
      child: Column(
        children: [
          _RankIllustration(height: tall ? 300 : 240),
          SafeArea(
            top: false,
            child: Padding(
              padding: const EdgeInsets.fromLTRB(
                AppSpacing.xl,
                AppSpacing.xxl,
                AppSpacing.xl,
                AppSpacing.xl,
              ),
              child: _copy(context, wide: false),
            ),
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppColors.surface,
      body: isWideLayout(context)
          ? _wideLayout(context)
          : _narrowLayout(context),
    );
  }
}

/// The landing hero: the product's own output, drawn as data.
///
/// Replaces the stock food photograph. The redesign's whole argument is that
/// the ranking is the product, so the first thing a visitor sees is a ranked
/// bar chart with a rank badge and a metric chip — not a picture of a burger.
class _RankIllustration extends StatelessWidget {
  const _RankIllustration({this.height});

  /// Fixed panel height for the stacked layout. Null fills the available
  /// space, which is what the desktop column wants.
  final double? height;

  /// The artwork is authored in a 360×300 space and scaled to fit, so it lands
  /// identically on a phone and on a monitor.
  static const _artWidth = 360.0;
  static const _artHeight = 300.0;

  @override
  Widget build(BuildContext context) {
    return Container(
      height: height,
      constraints: const BoxConstraints(minHeight: 240),
      decoration: const BoxDecoration(
        gradient: LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: [AppColors.coral, Color(0xFFF9A07A)],
        ),
      ),
      alignment: Alignment.center,
      child: FittedBox(
        fit: BoxFit.contain,
        child: SizedBox(
          width: _artWidth,
          height: _artHeight,
          child: Stack(
            children: [
              Positioned(left: 60, top: 30, child: _halo(240, 0.08)),
              Positioned(left: 100, top: 70, child: _halo(160, 0.10)),
              // Five deals, ranked. The tallest is the winner.
              Positioned(left: 80, top: 180, child: _bar(60, 0.55)),
              Positioned(left: 120, top: 140, child: _bar(100, 0.75)),
              Positioned(left: 160, top: 110, child: _bar(130, 1)),
              Positioned(left: 200, top: 125, child: _bar(115, 0.75)),
              Positioned(left: 240, top: 160, child: _bar(80, 0.55)),
              const Positioned(left: 40, top: 120, child: _ArtChip('Save \$1.80')),
              const Positioned(left: 140, top: 64, child: _RankBadge()),
              const Positioned(left: 220, top: 60, child: _ArtChip('9.6 g/\$')),
            ],
          ),
        ),
      ),
    );
  }

  Widget _halo(double size, double opacity) => Container(
    width: size,
    height: size,
    decoration: BoxDecoration(
      shape: BoxShape.circle,
      color: Colors.white.withValues(alpha: opacity),
    ),
  );

  Widget _bar(double barHeight, double opacity) => Container(
    width: 28,
    height: barHeight,
    decoration: BoxDecoration(
      color: Colors.white.withValues(alpha: opacity),
      borderRadius: BorderRadius.circular(6),
    ),
  );
}

class _RankBadge extends StatelessWidget {
  const _RankBadge();

  @override
  Widget build(BuildContext context) {
    return Container(
      width: 80,
      height: 36,
      decoration: BoxDecoration(
        color: Colors.white.withValues(alpha: 0.92),
        borderRadius: AppRadius.pill,
      ),
      alignment: Alignment.center,
      child: Text('#1', style: AppText.metric(18, weight: 700)),
    );
  }
}

class _ArtChip extends StatelessWidget {
  const _ArtChip(this.label);

  final String label;

  @override
  Widget build(BuildContext context) {
    return Container(
      height: 28,
      padding: const EdgeInsets.symmetric(horizontal: 12),
      decoration: const BoxDecoration(
        color: AppColors.peach,
        borderRadius: AppRadius.pill,
      ),
      alignment: Alignment.center,
      child: Text(
        label,
        style: AppText.caption.copyWith(
          color: AppColors.ink,
          fontWeight: FontWeight.w600,
        ),
      ),
    );
  }
}
