import 'package:flutter/material.dart';
import 'package:food_deals/constants.dart';
import 'package:food_deals/services/api_service.dart';

class SavedFeedScreen extends StatefulWidget {
  const SavedFeedScreen({
    super.key,
    required this.accessToken,
    required this.apiService,
    required this.refreshToken,
  });

  final String accessToken;
  final ApiService apiService;
  final int refreshToken;

  @override
  State<SavedFeedScreen> createState() => _SavedFeedScreenState();
}

class _SavedFeedScreenState extends State<SavedFeedScreen> {
  bool _isLoading = true;
  String? _error;
  int _selectedSegment = 0;
  List<SavedDeal> _savedDeals = const [];
  List<FeedEvent> _feedEvents = const [];
  List<ClaimedDeal> _claimedDeals = const [];
  Set<String> _archivedDealIds = const {};

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void didUpdateWidget(covariant SavedFeedScreen oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.refreshToken != widget.refreshToken) {
      _load();
    }
  }

  Future<void> _load() async {
    setState(() {
      _isLoading = true;
      _error = null;
    });

    try {
      final results = await Future.wait([
        widget.apiService.getSavedDeals(accessToken: widget.accessToken),
        widget.apiService.getSocialFeed(accessToken: widget.accessToken),
        widget.apiService.getClaimedDeals(accessToken: widget.accessToken),
        widget.apiService.getArchivedDeals(accessToken: widget.accessToken),
      ]);

      if (!mounted) return;

      setState(() {
        _savedDeals = results[0] as List<SavedDeal>;
        _feedEvents = results[1] as List<FeedEvent>;
        _claimedDeals = results[2] as List<ClaimedDeal>;
        _archivedDealIds = (results[3] as List<ArchivedDeal>)
            .map((deal) => deal.dealId.toString())
            .toSet();
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = e.toString().replaceFirst('Exception: ', '');
      });
    } finally {
      if (mounted) {
        setState(() => _isLoading = false);
      }
    }
  }

  Future<void> _removeSavedDeal(SavedDeal deal) async {
    try {
      await widget.apiService.unsaveDeal(
        accessToken: widget.accessToken,
        dealId: deal.dealId,
      );
      await _load();
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Removed ${deal.dealTitle} from saved deals')),
      );
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(e.toString().replaceFirst('Exception: ', ''))),
      );
    }
  }

  String _feedMessage(FeedEvent event) {
    switch (event.eventType) {
      case 'saved_deal':
        return 'saved ${event.dealTitle ?? 'a deal'}';
      case 'shared_deal':
        final target = event.targetDisplayName ?? event.targetUsername;
        return target == null
            ? 'shared ${event.dealTitle ?? 'a deal'}'
            : 'shared ${event.dealTitle ?? 'a deal'} with $target';
      case 'became_friends':
        final target =
            event.targetDisplayName ?? event.targetUsername ?? 'someone';
        return 'became friends with $target';
      case 'claimed_deal':
      case 'ate_deal':
        return 'ate ${event.dealTitle ?? 'something delicious'}';
      default:
        return event.dealTitle ?? event.eventType.replaceAll('_', ' ');
    }
  }

  @override
  Widget build(BuildContext context) {
    final visibleSavedDeals = _savedDeals
        .where((deal) => !_archivedDealIds.contains(deal.dealId.toString()))
        .toList();

    return Scaffold(
      backgroundColor: const Color(0xFFF7F3FB),
      body: SafeArea(
        child: RefreshIndicator(
          color: primary,
          onRefresh: _load,
          child: ListView(
            padding: const EdgeInsets.fromLTRB(16, 18, 16, 30),
            children: [
              Text(
                'Saved',
                style: h2.copyWith(fontSize: 34, color: Colors.black87),
              ),
              const SizedBox(height: 6),
              Text(
                'Keep deals for later and keep an eye on your social activity.',
                style: body.copyWith(color: Colors.black54, fontSize: 15),
              ),
              const SizedBox(height: 16),
              SegmentedButton<int>(
                segments: const [
                  ButtonSegment<int>(
                    value: 0,
                    label: Text('Saved Deals'),
                    icon: Icon(Icons.bookmark_border),
                  ),
                  ButtonSegment<int>(
                    value: 1,
                    label: Text('Feed'),
                    icon: Icon(Icons.dynamic_feed_outlined),
                  ),
                ],
                selected: {_selectedSegment},
                onSelectionChanged: (selection) {
                  setState(() => _selectedSegment = selection.first);
                },
                style: ButtonStyle(
                  backgroundColor: WidgetStateProperty.resolveWith((states) {
                    if (states.contains(WidgetState.selected)) {
                      return primary.withValues(alpha: 0.18);
                    }
                    return white;
                  }),
                ),
              ),
              const SizedBox(height: 16),
              if (_isLoading)
                const Padding(
                  padding: EdgeInsets.only(bottom: 12),
                  child: LinearProgressIndicator(color: primary),
                ),
              if (_error != null)
                Padding(
                  padding: const EdgeInsets.only(bottom: 12),
                  child: Text(_error!, style: body.copyWith(color: Colors.red)),
                ),
              if (_selectedSegment == 0) ...[
                if (visibleSavedDeals.isEmpty)
                  _emptyCard(
                    'No saved deals yet',
                    'Tap Save on a deal and it will show up here.',
                  )
                else
                  ...visibleSavedDeals.map((deal) => _savedDealCard(deal)),
              ] else ...[
                if (_claimedDeals.isNotEmpty) ...[
                  _sectionLabel('Recently claimed'),
                  ..._claimedDeals.map(_claimedDealCard),
                  const SizedBox(height: 12),
                ],
                _sectionLabel('Friends activity'),
                if (_feedEvents.isEmpty)
                  _emptyCard(
                    'No social activity yet',
                    'Saved deals and future claimed meals will show here.',
                  )
                else
                  ..._feedEvents.map(_feedEventCard),
              ],
            ],
          ),
        ),
      ),
    );
  }

  Widget _sectionLabel(String text) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 10),
      child: Text(
        text,
        style: h2.copyWith(fontSize: 22, color: Colors.black87),
      ),
    );
  }

  Widget _emptyCard(String title, String subtitle) {
    return Container(
      padding: const EdgeInsets.all(18),
      decoration: BoxDecoration(
        color: white,
        borderRadius: BorderRadius.circular(18),
        border: Border.all(color: textfieldColor, width: 1.2),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(title, style: body.copyWith(fontWeight: FontWeight.w800)),
          const SizedBox(height: 6),
          Text(subtitle, style: body.copyWith(color: Colors.black54)),
        ],
      ),
    );
  }

  Widget _savedDealCard(SavedDeal deal) {
    return Container(
      margin: const EdgeInsets.only(bottom: 12),
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: white,
        borderRadius: BorderRadius.circular(18),
        border: Border.all(color: textfieldColor, width: 1.2),
      ),
      child: Row(
        children: [
          Container(
            width: 52,
            height: 52,
            decoration: BoxDecoration(
              color: primary.withValues(alpha: 0.15),
              borderRadius: BorderRadius.circular(14),
            ),
            child: const Icon(Icons.bookmark, color: primary),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  deal.brandName,
                  style: body.copyWith(
                    color: Colors.black54,
                    fontWeight: FontWeight.w700,
                  ),
                ),
                const SizedBox(height: 4),
                Text(
                  deal.dealTitle,
                  style: h2.copyWith(fontSize: 18, color: Colors.black87),
                ),
              ],
            ),
          ),
          IconButton(
            tooltip: 'Remove from saved',
            onPressed: () => _removeSavedDeal(deal),
            icon: const Icon(Icons.bookmark_remove_outlined),
          ),
        ],
      ),
    );
  }

  Widget _claimedDealCard(ClaimedDeal claim) {
    final ratingText = claim.rating == null ? 'No rating' : '${claim.rating}/5';
    return Container(
      margin: const EdgeInsets.only(bottom: 12),
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: white,
        borderRadius: BorderRadius.circular(18),
        border: Border.all(color: textfieldColor, width: 1.2),
      ),
      child: Row(
        children: [
          Container(
            width: 46,
            height: 46,
            decoration: BoxDecoration(
              color: const Color(0xFFEFFCF3),
              borderRadius: BorderRadius.circular(14),
            ),
            child: const Icon(Icons.restaurant_rounded, color: Colors.green),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  claim.brandName,
                  style: body.copyWith(
                    color: Colors.black54,
                    fontWeight: FontWeight.w700,
                  ),
                ),
                const SizedBox(height: 4),
                Text(
                  claim.dealTitle,
                  style: body.copyWith(
                    color: Colors.black87,
                    fontWeight: FontWeight.w800,
                  ),
                ),
                const SizedBox(height: 4),
                Text(
                  '$ratingText • ${claim.sharedWithFriends ? 'Shared to feed' : 'Private'}',
                  style: body.copyWith(color: Colors.black54),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _feedEventCard(FeedEvent event) {
    return Container(
      margin: const EdgeInsets.only(bottom: 12),
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: white,
        borderRadius: BorderRadius.circular(18),
        border: Border.all(color: textfieldColor, width: 1.2),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          CircleAvatar(
            radius: 22,
            backgroundColor: primary.withValues(alpha: 0.15),
            child: const Icon(Icons.person, color: primary),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  '${event.actorDisplayName} ${_feedMessage(event)}',
                  style: body.copyWith(
                    color: Colors.black87,
                    fontWeight: FontWeight.w700,
                  ),
                ),
                if ((event.brandName ?? '').isNotEmpty ||
                    (event.dealPrice != null ||
                        event.proteinPerDollar != null ||
                        event.dealRating != null))
                  Padding(
                    padding: const EdgeInsets.only(top: 6),
                    child: Text(
                      [
                        if ((event.brandName ?? '').isNotEmpty)
                          event.brandName!,
                        if (event.dealPrice != null)
                          '\$${event.dealPrice!.toStringAsFixed(2)}',
                        if (event.proteinPerDollar != null)
                          '${event.proteinPerDollar!.toStringAsFixed(1)} protein/\$',
                        if (event.dealRating != null) '${event.dealRating}/5',
                      ].join(' • '),
                      style: body.copyWith(color: Colors.black54),
                    ),
                  ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}
