import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:food_deals/theme/lean_score.dart';
import 'package:food_deals/theme/tokens.dart';

/// Loads a bundled variable font so text measurements below use the real
/// metrics rather than the test placeholder font.
Future<void> _loadFont(String family, String path) async {
  final loader = FontLoader(family)..addFont(rootBundle.load(path));
  await loader.load();
}

double _widthOf(TextStyle style, String text) {
  final painter = TextPainter(
    text: TextSpan(text: text, style: style),
    textDirection: TextDirection.ltr,
  )..layout();
  return painter.width;
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  group('bundled fonts', () {
    setUpAll(() async {
      await _loadFont(AppText.sans, 'assets/fonts/DMSans-Variable.ttf');
      await _loadFont(AppText.mono, 'assets/fonts/JetBrainsMono-Variable.ttf');
    });

    test('DM Sans wght axis actually changes rendering', () {
      // If the variable axis were not applied, both weights would measure
      // identically and the type scale would be silently flat.
      final light = _widthOf(AppText.body, 'Best Deals Today');
      final heavy = _widthOf(AppText.display, 'Best Deals Today');
      expect(heavy, greaterThan(light));

      const sameSize = 20.0;
      final w400 = _widthOf(
        TextStyle(
          fontFamily: AppText.sans,
          fontSize: sameSize,
          fontVariations: const [FontVariation('wght', 400)],
        ),
        'Ranked by value',
      );
      final w800 = _widthOf(
        TextStyle(
          fontFamily: AppText.sans,
          fontSize: sameSize,
          fontVariations: const [FontVariation('wght', 800)],
        ),
        'Ranked by value',
      );
      expect(w800, isNot(equals(w400)));
    });

    test('mono digits are fixed width, which is why metrics use it', () {
      final narrow = _widthOf(AppText.metric(24), '11111');
      final wide = _widthOf(AppText.metric(24), '90876');
      expect(narrow, closeTo(wide, 0.01));
    });

    test('metric weight is clamped to the mono axis maximum', () {
      // JetBrains Mono's wght axis stops at 800; the design asks for 900.
      final style = AppText.metric(42, weight: 900);
      expect(style.fontVariations!.single.value, 800);
    });
  });

  group('rank colours', () {
    test('medals for the top three, coral after', () {
      expect(AppColors.forRank(1), AppColors.rankGold);
      expect(AppColors.forRank(2), AppColors.rankSilver);
      expect(AppColors.forRank(3), AppColors.rankBronze);
      expect(AppColors.forRank(4), AppColors.coral);
      expect(AppColors.forRank(37), AppColors.coral);
    });
  });

  group('leanScore', () {
    test('maps the scale bounds to 0 and 100', () {
      expect(leanScore(kLeanScoreFloor), 0);
      expect(leanScore(kLeanScoreCeiling), 100);
      expect(leanScore((kLeanScoreFloor + kLeanScoreCeiling) / 2), 50);
    });

    test('clamps beyond the bounds instead of overflowing', () {
      expect(leanScore(0.005), 0);
      // A grilled-chicken-only order from a chain not yet confirmed clears the
      // ceiling outright. Clamping is the intended reading, not an overflow.
      expect(leanScore(0.19), 100);
    });

    test('returns null for missing or nonsensical input', () {
      // Callers hide the score rather than render a misleading zero.
      expect(leanScore(null), isNull);
      expect(leanScore(0), isNull);
      expect(leanScore(-1), isNull);
    });

    // Real items, all with chain-published per-serving nutrition. These pin
    // the scale to food rather than to round numbers: if someone moves the
    // bounds, these say what moved for the user.
    test('spreads real menu items across the range', () {
      expect(leanScore(2 / 220), 0); // Value Fries, Jack in the Box
      expect(leanScore(2 / 170), 3); // Chocolate Chip Cookie, McDonald's
      expect(leanScore(12.9 / 360), 37); // Bean Burrito, Taco Bell
      expect(leanScore(22 / 390), 66); // McDouble, McDonald's
      expect(leanScore(48 / 740), 78); // Double Quarter Pounder, McDonald's
      expect(leanScore(31 / 400), 96); // McCrispy Strips — leanest confirmed
    });

    test('the leanest item on any confirmed menu still leaves headroom', () {
      // Nothing available today scores 100. A perfect score is something to
      // find, not the default state of the top row.
      expect(leanScore(31 / 400), lessThan(100));
    });
  });
}
