import 'package:flutter/material.dart';

/// Design tokens for the Eatry redesign.
///
/// Values come from the Figma Make export (`Design Interface.make` →
/// `src/styles/theme.css`). Treat this file as the source of truth: screens and
/// widgets should reference these rather than hard-coding hex or sizes.
class AppColors {
  const AppColors._();

  /// Primary. Metric values, active states, primary buttons.
  static const coral = Color(0xFFF67754);

  /// Secondary. Input fills, secondary buttons.
  static const peach = Color(0xFFF0C1B4);

  /// App background, and the fill behind stat blocks.
  static const lilac = Color(0xFFF7F3FB);

  /// Cards and sheets.
  static const surface = Color(0xFFFFFFFF);

  /// Neutral chips and progress tracks.
  static const chip = Color(0xFFECECEC);

  /// Savings, success, protein.
  static const green = Color(0xFF1E7752);

  /// Calories, warnings.
  static const amber = Color(0xFFE8A020);

  /// Data-viz accent.
  static const blue = Color(0xFF4A90D9);

  static const destructive = Color(0xFFE53935);

  static const ink = Color(0xFF000000);
  static const inkSecondary = Color(0x8A000000); // 54%
  static const inkTertiary = Color(0x66000000); // 40%
  static const inkFaint = Color(0x59000000); // 35%
  static const hairline = Color(0x14000000); // 8%

  /// Tint behind a savings pill.
  static const greenWash = Color(0xFFE8F7F0);

  /// Rank numeral colours: gold, silver, bronze, then coral for 4th onward.
  static const rankGold = Color(0xFFC9A227);
  static const rankSilver = Color(0xFF7A8590);
  static const rankBronze = Color(0xFFB87250);

  /// Colour for a 1-based rank position.
  static Color forRank(int rank) => switch (rank) {
    1 => rankGold,
    2 => rankSilver,
    3 => rankBronze,
    _ => coral,
  };
}

class AppRadius {
  const AppRadius._();

  /// Cards.
  static const card = 24.0;

  /// Blocks nested inside cards, and inputs.
  static const block = 16.0;

  /// Small chips and tiles.
  static const small = 12.0;

  static const cardBorder = BorderRadius.all(Radius.circular(card));
  static const blockBorder = BorderRadius.all(Radius.circular(block));

  /// Buttons and chips are fully rounded.
  static const pill = BorderRadius.all(Radius.circular(999));
}

class AppSpacing {
  const AppSpacing._();

  static const xs = 4.0;
  static const sm = 8.0;
  static const md = 12.0;
  static const lg = 16.0;
  static const xl = 24.0;
  static const xxl = 32.0;

  /// Horizontal page gutter.
  static const gutter = 16.0;
}

class AppShadows {
  const AppShadows._();

  static const card = [
    BoxShadow(color: Color(0x0D000000), blurRadius: 12, offset: Offset(0, 2)),
  ];

  static const raised = [
    BoxShadow(color: Color(0x0F000000), blurRadius: 16, offset: Offset(0, 2)),
  ];
}

/// Type scale.
///
/// Both families are variable fonts. `fontWeight` on its own already drives the
/// `wght` axis — measured identical to an explicit [FontVariation], see
/// `test/theme_test.dart` — which is why existing screens pick up the right
/// weights without being rewritten. Both are set here anyway: `fontWeight` is
/// what Material widgets read, and [FontVariation] pins the exact axis value
/// for weights that are not on the standard 100-step scale.
class AppText {
  const AppText._();

  static const sans = 'DMSans';
  static const mono = 'JetBrainsMono';

  static List<FontVariation> _wght(double w) => [FontVariation('wght', w)];

  static TextStyle _sans(
    double size,
    double weight, {
    Color color = AppColors.ink,
    double? height,
    double? letterSpacing,
  }) => TextStyle(
    fontFamily: sans,
    fontSize: size,
    fontWeight: FontWeight.values[(weight ~/ 100) - 1],
    fontVariations: _wght(weight),
    color: color,
    height: height,
    letterSpacing: letterSpacing,
  );

  /// Landing headline.
  static TextStyle get display => _sans(36, 800, height: 1.15);

  /// Screen titles.
  static TextStyle get heading => _sans(24, 800, height: 1.2);

  /// Section headings.
  static TextStyle get subhead => _sans(18, 700, height: 1.25);

  /// Deal titles, emphasised rows.
  static TextStyle get bodyStrong => _sans(15, 600, height: 1.35);

  static TextStyle get body => _sans(14, 400, height: 1.45);

  static TextStyle get caption =>
      _sans(12, 500, color: AppColors.inkSecondary, height: 1.35);

  /// Small all-caps label above a value — brand names, stat labels.
  static TextStyle get micro =>
      _sans(10, 700, color: AppColors.inkTertiary, letterSpacing: 1.2);

  /// Numerals. Mono keeps digits aligned between rows, which is the point of
  /// the redesign: the metrics should read as data.
  static TextStyle metric(
    double size, {
    Color color = AppColors.coral,
    double weight = 700,
  }) {
    // JetBrains Mono's wght axis stops at 800, unlike DM Sans which goes to
    // 1000. Asking for more than the axis allows is undefined, so clamp.
    final axis = weight.clamp(100, 800).toDouble();
    return TextStyle(
      fontFamily: mono,
      fontSize: size,
      fontWeight: FontWeight.values[(axis ~/ 100) - 1],
      fontVariations: _wght(axis),
      color: color,
      height: 1,
    );
  }
}
