import 'package:flutter_test/flutter_test.dart';
import 'package:food_deals/screens/saved_feed_screen.dart';
import 'package:food_deals/services/api_service.dart';

import '../app_feature_tests/support/fake_api_service.dart';
import '../app_feature_tests/support/test_app.dart';

class _SavedScreenApiService extends FakeApiService {
  _SavedScreenApiService({
    this.savedDeals = const [],
    this.claimedDeals = const [],
    this.archivedDeals = const [],
    this.feedEvents = const [],
  });

  final List<SavedDeal> savedDeals;
  final List<ClaimedDeal> claimedDeals;
  final List<ArchivedDeal> archivedDeals;
  final List<FeedEvent> feedEvents;

  @override
  Future<List<SavedDeal>> getSavedDeals({
    required String accessToken,
    int limit = 50,
  }) async => savedDeals;

  @override
  Future<List<ClaimedDeal>> getClaimedDeals({
    required String accessToken,
    int limit = 50,
  }) async => claimedDeals;

  @override
  Future<List<ArchivedDeal>> getArchivedDeals({
    required String accessToken,
    int limit = 200,
  }) async => archivedDeals;

  @override
  Future<List<FeedEvent>> getSocialFeed({
    required String accessToken,
    int limit = 50,
  }) async => feedEvents;
}

Future<void> _pumpScreen(WidgetTester tester, ApiService service) async {
  await tester.pumpWidget(
    buildTestApp(
      SavedFeedScreen(
        accessToken: 'token',
        apiService: service,
        refreshToken: 0,
      ),
    ),
  );
  await tester.pump();
  await tester.pumpAndSettle();
}

SavedDeal _saved({
  String id = 'saved-1',
  int dealId = 11,
  String title = 'Free Fry',
  String brand = "Wendy's",
}) => SavedDeal.fromJson({
  'id': id,
  'deal_id': dealId,
  'deal_title': title,
  'brand_name': brand,
  'brand_slug': 'wendys',
  'saved_at': '2026-04-24T12:00:00Z',
});

ArchivedDeal _archived({int dealId = 11, String title = 'Free Fry'}) =>
    ArchivedDeal.fromJson({
      'id': 'archived-$dealId',
      'deal_id': dealId,
      'deal_title': title,
      'brand_name': "Wendy's",
      'brand_slug': 'wendys',
      'reason': 'claimed',
      'archived_at': '2026-04-24T13:00:00Z',
    });

void main() {
  group('saved screen', () {
    testWidgets('offers all four library tabs', (tester) async {
      await _pumpScreen(tester, _SavedScreenApiService());

      // Twice: the screen heading, and the tab that is selected by default.
      expect(find.text('Saved'), findsNWidgets(2));
      expect(find.text('Activity'), findsOneWidget);
      expect(find.text('Claimed'), findsOneWidget);
      expect(find.text('Archived'), findsOneWidget);
    });

    testWidgets('each tab has its own empty state', (tester) async {
      await _pumpScreen(tester, _SavedScreenApiService());

      expect(find.text('No saved deals yet'), findsOneWidget);

      for (final (tab, emptyTitle) in const [
        ('Activity', 'No friends activity'),
        ('Claimed', 'No claimed meals yet'),
        ('Archived', 'Nothing archived'),
      ]) {
        await tester.tap(find.text(tab));
        await tester.pumpAndSettle();
        expect(find.text(emptyTitle), findsOneWidget);
      }
    });

    testWidgets('lists saved deals with a count', (tester) async {
      await _pumpScreen(
        tester,
        _SavedScreenApiService(
          savedDeals: [
            _saved(),
            _saved(id: 'saved-2', dealId: 12, title: 'Free Nuggets'),
          ],
        ),
      );

      expect(find.text('2 saved deals'), findsOneWidget);
      expect(find.text('Free Fry'), findsOneWidget);
      expect(find.text('Free Nuggets'), findsOneWidget);
      expect(find.text("WENDY'S"), findsNWidgets(2));
    });

    testWidgets('archived deals drop out of Saved and say where they went', (
      tester,
    ) async {
      await _pumpScreen(
        tester,
        _SavedScreenApiService(
          savedDeals: [_saved()],
          archivedDeals: [_archived()],
        ),
      );

      expect(find.text('1 claimed deal moved to Archived.'), findsOneWidget);
      expect(find.text('No saved deals yet'), findsOneWidget);

      await tester.tap(find.text('Archived'));
      await tester.pumpAndSettle();

      expect(find.text('1 archived deal'), findsOneWidget);
      expect(find.text('Free Fry'), findsOneWidget);
      expect(find.text('Claimed'), findsNWidgets(2)); // Tab, and the reason.
    });

    testWidgets('activity tab shows friend events with their metrics', (
      tester,
    ) async {
      final service = _SavedScreenApiService(
        feedEvents: [
          FeedEvent.fromJson({
            'event_id': 'event-1',
            'actor_id': 'friend-1',
            'actor_username': 'dave',
            'actor_display_name': 'Dave',
            'event_type': 'shared_deal',
            'deal_title': 'Whopper Meal',
            'brand_name': 'Burger King',
            'deal_price': 8.99,
            'protein_per_dollar': 4.8,
            'deal_rating': 4,
            'target_display_name': 'Aadit',
            'created_at': '2026-04-24T12:00:00Z',
          }),
        ],
      );

      await _pumpScreen(tester, service);
      await tester.tap(find.text('Activity'));
      await tester.pumpAndSettle();

      expect(find.text('1 friend update'), findsOneWidget);
      expect(
        find.text('Dave shared Whopper Meal with Aadit'),
        findsOneWidget,
      );
      expect(find.text('With Aadit'), findsOneWidget);
      expect(find.text('Burger King'), findsOneWidget);
      expect(find.text(r'$8.99'), findsOneWidget);
      expect(find.text(r'4.8 g/$'), findsOneWidget);
      expect(find.text('4/5'), findsOneWidget);
    });

    testWidgets('claimed tab shows rating and sharing state', (tester) async {
      final service = _SavedScreenApiService(
        claimedDeals: [
          ClaimedDeal.fromJson({
            'id': 'claim-1',
            'deal_id': 22,
            'deal_title': 'Free Snack Wrap',
            'brand_name': "McDonald's",
            'brand_slug': 'mcdonald_s',
            'rating': 5,
            'shared_with_friends': true,
            'claimed_at': '2026-04-24T13:00:00Z',
            'archived_at': '2026-04-24T13:05:00Z',
          }),
        ],
      );

      await _pumpScreen(tester, service);
      await tester.tap(find.text('Claimed'));
      await tester.pumpAndSettle();

      expect(find.text('1 claimed meal'), findsOneWidget);
      expect(find.text('Free Snack Wrap'), findsOneWidget);
      expect(find.text('5/5'), findsOneWidget);
      expect(find.text('Shared to feed'), findsOneWidget);
    });

    testWidgets('falls back to readable labels when rows are sparse', (
      tester,
    ) async {
      final service = _SavedScreenApiService(
        savedDeals: [
          SavedDeal.fromJson({
            'id': 'saved-2',
            'deal_id': 99,
            'deal_title': '',
            'brand_name': '',
            'brand_slug': '',
            'saved_at': '2026-04-27T12:00:00Z',
          }),
        ],
        claimedDeals: [
          ClaimedDeal.fromJson({
            'id': 'claim-2',
            'deal_id': 100,
            'deal_title': '',
            'brand_name': '',
            'brand_slug': '',
            'shared_with_friends': false,
            'claimed_at': '2026-04-27T13:00:00Z',
          }),
        ],
      );

      await _pumpScreen(tester, service);

      expect(find.text('Deal #99'), findsOneWidget);
      expect(find.text('BRAND UNAVAILABLE'), findsOneWidget);

      await tester.tap(find.text('Claimed'));
      await tester.pumpAndSettle();

      expect(find.text('Deal #100'), findsOneWidget);
      expect(find.text('Private'), findsOneWidget);
    });
  });
}
