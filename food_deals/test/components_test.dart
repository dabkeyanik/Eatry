import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:food_deals/models/rank_mode.dart';
import 'package:food_deals/services/api_service.dart';
import 'package:food_deals/theme/app_theme.dart';
import 'package:food_deals/theme/tokens.dart';
import 'package:food_deals/widgets/controls.dart';
import 'package:food_deals/widgets/deal_card.dart';
import 'package:food_deals/widgets/states.dart';

DealSummary buildDeal({
  String restaurant = "McDonald's",
  String title = 'McDouble',
  double price = 2.29,
  double? regularPrice = 3.49,
  double? savings = 1.20,
  double? proteinG = 22,
  double? calories = 400,
  double? proteinPerDollar = 9.6,
  double? proteinPerCalorie = 0.055,
  double? caloriesPerDollar = 174.7,
  bool requiresApp = false,
  bool requiresLoyalty = false,
  String dealType = 'fixed_off',
}) {
  return DealSummary(
    dealId: '1',
    optionId: '1',
    title: title,
    brandSlug: 'mcdonalds',
    restaurant: restaurant,
    dealType: dealType,
    requiresApp: requiresApp,
    requiresLoyalty: requiresLoyalty,
    app: '',
    platformSlug: null,
    storeExternalId: null,
    listingUrl: null,
    price: price,
    regularPrice: regularPrice,
    savings: savings,
    calories: calories,
    proteinG: proteinG,
    valueScore: null,
    proteinPerDollar: proteinPerDollar,
    proteinPerCalorie: proteinPerCalorie,
    caloriesPerDollar: caloriesPerDollar,
    overallRank: 1,
    brandRank: 1,
    optionLabel: null,
    couponLinks: null,
  );
}

Future<void> pumpCard(
  WidgetTester tester,
  Widget child, {
  Size size = const Size(390, 844),
}) async {
  tester.view.physicalSize = size;
  tester.view.devicePixelRatio = 1.0;
  addTearDown(tester.view.reset);

  await tester.pumpWidget(
    MaterialApp(
      theme: buildAppTheme(),
      home: Scaffold(body: Padding(padding: const EdgeInsets.all(16), child: child)),
    ),
  );
  await tester.pump();
}

void main() {
  group('RankMode', () {
    final deal = buildDeal();

    test('formats each mode with the right precision', () {
      expect(RankMode.proteinPerDollar.format(deal), '9.6');
      expect(RankMode.caloriesPerDollar.format(deal), '175');
      // 0.055 g/kcal is 1 / 0.055 ≈ 18.2 calories per gram of protein.
      expect(RankMode.leanProtein.format(deal), '18.2');
      // 18.2 cal/g × (1 / 9.6) $/g ≈ 1.89, two decimals like the site.
      expect(RankMode.leanValue.format(deal), '1.89');
    });

    test('shows a dash rather than a misleading zero when data is missing', () {
      final sparse = buildDeal(proteinPerDollar: null, proteinPerCalorie: null);
      expect(RankMode.proteinPerDollar.format(sparse), '—');
      expect(RankMode.leanProtein.format(sparse), '—');
      expect(RankMode.leanValue.format(sparse), '—');
    });

    test('round-trips through the API metric string', () {
      for (final mode in RankMode.values) {
        expect(RankMode.fromApiMetric(mode.apiMetric), mode);
      }
      expect(RankMode.fromApiMetric('nonsense'), RankMode.proteinPerDollar);
    });

    test('offers the same four modes as the site', () {
      expect(RankMode.values.map((m) => m.label), [
        'Lean Protein',
        r'Protein/$',
        r'Calories/$',
        r'Lean/$',
      ]);
    });
  });

  group('DealBadge', () {
    test('app-required outranks the other badges', () {
      final deal = buildDeal(requiresApp: true, requiresLoyalty: true);
      expect(DealBadge.of(deal), DealBadge.appRequired);
    });

    test('derives coupon and loyalty badges', () {
      expect(
        DealBadge.of(buildDeal(dealType: 'coupon_image')),
        DealBadge.couponRequired,
      );
      expect(
        DealBadge.of(buildDeal(requiresLoyalty: true)),
        DealBadge.loyaltyRequired,
      );
    });

    test('no badge when a deal has no friction', () {
      expect(DealBadge.of(buildDeal()), isNull);
    });
  });

  group('DealCard', () {
    testWidgets('leads with rank and ends with the active metric', (t) async {
      await pumpCard(
        t,
        DealCard(
          deal: buildDeal(),
          rank: 1,
          mode: RankMode.proteinPerDollar,
        ),
      );

      expect(find.text('#1'), findsOneWidget);
      expect(find.text('9.6'), findsOneWidget);
      expect(find.text(r'g/$'), findsOneWidget);
      expect(find.text('MCDONALD\'S'), findsOneWidget);
      expect(find.text('McDouble'), findsOneWidget);
    });

    testWidgets('the metric follows the selected ranking mode', (t) async {
      await pumpCard(
        t,
        DealCard(deal: buildDeal(), rank: 1, mode: RankMode.caloriesPerDollar),
      );

      expect(find.text('175'), findsOneWidget);
      expect(find.text(r'kcal/$'), findsOneWidget);
      expect(find.text('9.6'), findsNothing);
    });

    testWidgets('shows price, strikethrough regular price and savings', (t) async {
      await pumpCard(
        t,
        DealCard(deal: buildDeal(), rank: 2, mode: RankMode.proteinPerDollar),
      );

      expect(find.text(r'$2.29'), findsOneWidget);
      expect(find.text(r'$3.49'), findsOneWidget);
      expect(find.text(r'Save $1.20'), findsOneWidget);
    });

    testWidgets('omits savings when a deal has none', (t) async {
      await pumpCard(
        t,
        DealCard(
          deal: buildDeal(savings: null, regularPrice: null),
          rank: 3,
          mode: RankMode.proteinPerDollar,
        ),
      );

      expect(find.textContaining('Save'), findsNothing);
      expect(find.text(r'$3.49'), findsNothing);
      expect(find.text(r'$2.29'), findsOneWidget);
    });

    testWidgets('rank numeral is colour-coded for the podium', (t) async {
      for (final (rank, expected) in [
        (1, AppColors.rankGold),
        (2, AppColors.rankSilver),
        (3, AppColors.rankBronze),
        (4, AppColors.coral),
      ]) {
        await pumpCard(
          t,
          DealCard(
            deal: buildDeal(),
            rank: rank,
            mode: RankMode.proteinPerDollar,
          ),
        );
        final text = t.widget<Text>(find.text('#$rank'));
        expect(text.style!.color, expected, reason: 'rank $rank');
      }
    });

    testWidgets('compact variant drops badge and macro chips', (t) async {
      await pumpCard(
        t,
        DealCard(
          deal: buildDeal(requiresApp: true),
          rank: 1,
          mode: RankMode.proteinPerDollar,
          compact: true,
        ),
      );

      expect(find.text('App required'), findsNothing);
      expect(find.text('22g protein'), findsNothing);
      // The ranking information survives.
      expect(find.text('#1'), findsOneWidget);
      expect(find.text('9.6'), findsOneWidget);
    });

    testWidgets('is tappable', (t) async {
      var taps = 0;
      await pumpCard(
        t,
        DealCard(
          deal: buildDeal(),
          rank: 1,
          mode: RankMode.proteinPerDollar,
          onTap: () => taps++,
        ),
      );

      await t.tap(find.byType(DealCard));
      expect(taps, 1);
    });

    testWidgets('fits a long title in a 520px column without overflow', (t) async {
      await pumpCard(
        t,
        DealCard(
          deal: buildDeal(
            title: 'Large Spicy Crispy Chicken Sandwich Combo with Fries',
            restaurant: 'A Very Long Restaurant Brand Name',
            requiresApp: true,
          ),
          rank: 12,
          mode: RankMode.proteinPerDollar,
        ),
        size: const Size(520, 844),
      );

      expect(t.takeException(), isNull);
    });
  });

  group('PillButton', () {
    testWidgets('swaps the label for a spinner and blocks taps while loading', (
      t,
    ) async {
      var taps = 0;
      await pumpCard(
        t,
        PillButton(label: 'Claim deal', loading: true, onPressed: () => taps++),
      );

      expect(find.text('Claim deal'), findsNothing);
      expect(find.byType(CircularProgressIndicator), findsOneWidget);

      await t.tap(find.byType(PillButton));
      expect(taps, 0);
    });

    testWidgets('fires when idle', (t) async {
      var taps = 0;
      await pumpCard(t, PillButton(label: 'Claim deal', onPressed: () => taps++));

      await t.tap(find.byType(PillButton));
      expect(taps, 1);
    });
  });

  group('RankModeSelector', () {
    testWidgets('renders every mode and reports selection', (t) async {
      RankMode? picked;
      await pumpCard(
        t,
        RankModeSelector(
          selected: RankMode.proteinPerDollar,
          onChanged: (m) => picked = m,
        ),
      );

      for (final mode in RankMode.values) {
        expect(find.text(mode.label), findsOneWidget);
      }

      await t.tap(find.text(RankMode.caloriesPerDollar.label));
      expect(picked, RankMode.caloriesPerDollar);
    });
  });

  group('states', () {
    testWidgets('empty state renders its action', (t) async {
      var pressed = 0;
      await pumpCard(
        t,
        EmptyState(
          emoji: '🔖',
          title: 'Nothing saved yet',
          subtitle: 'Deals you save will show up here.',
          actionLabel: 'Browse deals',
          onAction: () => pressed++,
        ),
      );

      expect(find.text('Nothing saved yet'), findsOneWidget);
      await t.tap(find.text('Browse deals'));
      expect(pressed, 1);
    });

    testWidgets('error state offers retry only when it can', (t) async {
      await pumpCard(t, const ErrorState(message: 'Backend unreachable'));
      expect(find.text('Try again'), findsNothing);

      await pumpCard(
        t,
        ErrorState(message: 'Backend unreachable', onRetry: () {}),
      );
      expect(find.text('Try again'), findsOneWidget);
    });

    testWidgets('skeleton card renders without animation errors', (t) async {
      await pumpCard(t, const SkeletonDealCard());
      await t.pump(const Duration(milliseconds: 600));
      expect(find.byType(SkeletonBox), findsNWidgets(5));
    });
  });
}
