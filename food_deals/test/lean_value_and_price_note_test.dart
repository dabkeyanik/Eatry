import 'package:flutter_test/flutter_test.dart';
import 'package:food_deals/models/price_note.dart';
import 'package:food_deals/models/rank_mode.dart';
import 'package:food_deals/services/api_service.dart';

ItemSummary _item(String title, {double? ppc, double? ppd}) =>
    ItemSummary.fromJson({
      'item_id': title,
      'title': title,
      'price': 5,
      'metrics': {'protein_per_calorie': ppc, 'protein_per_dollar': ppd},
    });

void main() {
  group('Lean/\$', () {
    test('matches the site: calories per gram x dollars per gram', () {
      // 300 kcal, 30 g protein, $6: 10 cal/g x $0.20/g = 2.00.
      expect(leanValueOf(30 / 300, 30 / 6), closeTo(2.0, 1e-9));
      expect(leanValueOf(null, 5), isNull);
      expect(leanValueOf(0.1, 0), isNull);
    });

    test('rewards the cheaper of two equally lean items', () {
      // Same 10 cal/g; the $4 one is better than the $8 one. Dividing the
      // lean score by price would have put the $8 one first.
      final cheap = _item('cheap', ppc: 0.1, ppd: 30 / 4);
      final dear = _item('dear', ppc: 0.1, ppd: 30 / 8);
      final noData = _item('no data');
      expect(
        sortItemsByLeanValue([noData, dear, cheap]).map((i) => i.title),
        ['cheap', 'dear', 'no data'],
      );
    });

    test('lower Lean/\$ ranks first even when protein/\$ disagrees', () {
      // Fries: cheap protein per dollar but not lean. Grilled nuggets: less
      // protein per dollar, far leaner. Lean/$ puts the nuggets first.
      final fries = _item('fries', ppc: 0.01, ppd: 4); // 100 cal/g, 25.0
      final nuggets = _item('nuggets', ppc: 0.19, ppd: 3); // 5.3 cal/g, 1.75
      expect(
        sortItemsByLeanValue([fries, nuggets]).map((i) => i.title),
        ['nuggets', 'fries'],
      );
      expect(
        RankMode.leanValue.formatItem(nuggets),
        '1.75',
      );
    });
  });

  group('priceNote', () {
    test('typical prices carry the month they were checked', () {
      expect(
        priceNote(estimated: true, observedAt: DateTime.utc(2026, 12, 28)),
        'typical price · Dec 2026',
      );
      expect(priceNote(estimated: true), 'typical price');
    });

    test('a store-checked price shows only its month, or nothing', () {
      expect(
        priceNote(estimated: false, observedAt: DateTime.utc(2026, 8, 23)),
        'Aug 2026',
      );
      expect(priceNote(estimated: false), isNull);
    });

    test('uses the stored UTC date, not the device time zone', () {
      // 23:30 UTC on Jan 31 is Jan 31 everywhere this label is computed.
      expect(monthLabel(DateTime.utc(2026, 1, 31, 23, 30)), 'Jan 2026');
    });
  });
}
