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

void main() {
  group('saved feed screen', () {
    testWidgets('renders clean empty saved state', (tester) async {
      await tester.pumpWidget(
        buildTestApp(
          SavedFeedScreen(
            accessToken: 'token',
            apiService: _SavedScreenApiService(
              claimedDeals: const [],
              feedEvents: const [],
            ),
            refreshToken: 0,
          ),
        ),
      );

      await tester.pump();
      await tester.pumpAndSettle();

      expect(find.text('Saved'), findsWidgets);
      expect(find.text('Saved now'), findsOneWidget);
      expect(find.text('Claimed meals'), findsOneWidget);
      expect(find.text('Activity'), findsOneWidget);
      expect(find.text('Saved for later'), findsOneWidget);
      expect(find.text('No saved deals yet'), findsOneWidget);
    });

    testWidgets('shows archived hidden note for claimed saved deals', (
      tester,
    ) async {
      final service = _SavedScreenApiService(
        savedDeals: [
          SavedDeal.fromJson({
            'id': 'saved-1',
            'deal_id': 11,
            'deal_title': 'Free Fry',
            'brand_name': "Wendy's",
            'brand_slug': 'wendys',
            'saved_at': '2026-04-24T12:00:00Z',
          }),
        ],
        archivedDeals: [
          ArchivedDeal.fromJson({
            'id': 'archived-1',
            'deal_id': 11,
            'deal_title': 'Free Fry',
            'brand_name': "Wendy's",
            'brand_slug': 'wendys',
            'reason': 'claimed',
            'archived_at': '2026-04-24T13:00:00Z',
          }),
        ],
      );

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

      expect(
        find.text('1 claimed one-time deal is hidden from Saved.'),
        findsOneWidget,
      );
    });

    testWidgets('activity tab shows richer activity summary and event chips', (
      tester,
    ) async {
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
      await tester.tap(find.text('Activity'));
      await tester.pumpAndSettle();

      expect(
        find.textContaining('Your activity is looking solid.'),
        findsOneWidget,
      );
      expect(find.text('Recently claimed · 1'), findsOneWidget);
      expect(find.text('Friends activity · 1'), findsOneWidget);
      expect(find.text('Shared to feed'), findsOneWidget);
      expect(find.text('Archived'), findsOneWidget);
      await tester.scrollUntilVisible(find.text('Burger King'), 250);
      expect(find.text('Burger King'), findsOneWidget);
      expect(find.text(r'4.8 protein/$'), findsOneWidget);
    });

    testWidgets('renders fallback labels when saved and claimed data is sparse', (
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

      expect(find.text('Deal #99'), findsOneWidget);
      expect(find.text('Brand unavailable'), findsOneWidget);

      await tester.tap(find.text('Activity'));
      await tester.pumpAndSettle();

      expect(find.text('Deal #100'), findsOneWidget);
      expect(find.text('Private'), findsOneWidget);
    });
  });
}
