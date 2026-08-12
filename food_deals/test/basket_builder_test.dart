import 'package:flutter_test/flutter_test.dart';
import 'package:food_deals/services/api_service.dart';
import 'package:food_deals/services/basket_builder.dart';

ItemSummary _testItem({
  required String title,
  required double price,
  double? proteinG,
  double? calories,
}) {
  return ItemSummary(
    itemId: title,
    canonicalKey: title,
    title: title,
    itemKind: null,
    category: null,
    brandSlug: 'test_brand',
    brandName: 'Test Brand',
    price: price,
    priceIsEstimated: false,
    priceObservedAt: null,
    calories: calories,
    proteinG: proteinG,
    carbsG: null,
    fatG: null,
    servingSizeG: null,
    nutritionSourceName: null,
    nutritionSourceUrl: null,
    nutritionIsEstimated: false,
    nutritionLastVerifiedAt: null,
    proteinPerDollar: proteinG != null ? proteinG / price : null,
    proteinPerCalorie: null,
    caloriesPerDollar: calories != null ? calories / price : null,
    overallRank: 0,
    brandRank: 0,
    deal: null,
  );
}

void main() {
  test('buildBasket picks the best protein-per-dollar items that fit', () {
    final candidates = [
      _testItem(title: 'Fries', price: 2, proteinG: 4), // 2.0 g/$
      _testItem(title: 'Nuggets', price: 3, proteinG: 15), // 5.0 g/$
      _testItem(title: 'Grilled Chicken Sandwich', price: 5, proteinG: 30), // 6.0 g/$
    ];

    final basket = buildBasket(candidates, budget: 10);

    expect(
      basket.items.map((i) => i.title),
      containsAll(['Grilled Chicken Sandwich', 'Nuggets']),
    );
    expect(basket.totalPrice, lessThanOrEqualTo(10));
  });

  test('skips an item that does not fit but keeps scanning cheaper ones', () {
    final candidates = [
      _testItem(title: 'Premium Steak Bowl', price: 12, proteinG: 60), // 5.0 g/$, too pricey alone
      _testItem(title: 'Chicken Sandwich', price: 5, proteinG: 30), // 6.0 g/$
      _testItem(title: 'Side Salad', price: 3, proteinG: 9), // 3.0 g/$
    ];

    final basket = buildBasket(candidates, budget: 10, maxItems: 4);

    expect(basket.items.map((i) => i.title), isNot(contains('Premium Steak Bowl')));
    expect(basket.items.map((i) => i.title), contains('Chicken Sandwich'));
    expect(basket.items.map((i) => i.title), contains('Side Salad'));
  });

  test('respects maxItems even when more would fit the budget', () {
    final candidates = List.generate(
      6,
      (i) => _testItem(title: 'Item $i', price: 1, proteinG: 10 - i.toDouble()),
    );

    final basket = buildBasket(candidates, budget: 100, maxItems: 3);

    expect(basket.items, hasLength(3));
    expect(
      basket.items.map((i) => i.title),
      ['Item 0', 'Item 1', 'Item 2'],
    );
  });

  test('excludes items with no protein figure, zero price, or price over budget alone', () {
    final candidates = [
      _testItem(title: 'No Protein Data', price: 3, proteinG: null),
      _testItem(title: 'Free Sample', price: 0, proteinG: 5),
      _testItem(title: 'Too Expensive Alone', price: 20, proteinG: 40),
      _testItem(title: 'Valid Pick', price: 4, proteinG: 20),
    ];

    final basket = buildBasket(candidates, budget: 10);

    expect(basket.items.map((i) => i.title), ['Valid Pick']);
  });

  test('returns an empty basket when nothing fits the budget', () {
    final candidates = [_testItem(title: 'Combo Meal', price: 15, proteinG: 40)];

    final basket = buildBasket(candidates, budget: 5);

    expect(basket.isEmpty, isTrue);
    expect(basket.totalPrice, 0);
    expect(basket.proteinPerDollar, isNull);
  });

  test('goal: calories maximizes calories-per-dollar instead of protein', () {
    // Both fit the budget individually; maxItems: 1 forces a choice between
    // them, so which one wins isolates the sort order the goal drives.
    final candidates = [
      // Best protein/$ (6.0) but worst calories/$ (60).
      _testItem(title: 'Grilled Chicken', price: 5, proteinG: 30, calories: 300),
      // Worst protein/$ (2.0) but best calories/$ (400).
      _testItem(title: 'Fries', price: 2, proteinG: 4, calories: 800),
    ];

    final proteinBasket = buildBasket(
      candidates,
      budget: 10,
      maxItems: 1,
    );
    expect(proteinBasket.items.map((i) => i.title), ['Grilled Chicken']);

    final caloriesBasket = buildBasket(
      candidates,
      budget: 10,
      maxItems: 1,
      goal: BasketGoal.calories,
    );
    expect(caloriesBasket.items.map((i) => i.title), ['Fries']);
  });

  test('a null budget means no price ceiling, only maxItems bounds it', () {
    final candidates = List.generate(
      6,
      (i) => _testItem(title: 'Item $i', price: 50, proteinG: 10 - i.toDouble()),
    );

    final basket = buildBasket(candidates, maxItems: 2);

    expect(basket.items, hasLength(2));
    expect(basket.items.map((i) => i.title), ['Item 0', 'Item 1']);
  });

  test('BasketResult totals sum price, protein, and calories across picks', () {
    final result = BasketResult(
      items: [
        _testItem(title: 'A', price: 3, proteinG: 15, calories: 300),
        _testItem(title: 'B', price: 4, proteinG: 20, calories: 400),
      ],
    );

    expect(result.totalPrice, 7);
    expect(result.totalProteinG, 35);
    expect(result.totalCalories, 700);
    expect(result.proteinPerDollar, closeTo(5.0, 0.001));
  });
}
