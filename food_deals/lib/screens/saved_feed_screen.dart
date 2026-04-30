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

  String _compactDate(DateTime? dateTime) {
    if (dateTime == null) {
      return 'Recently';
    }
    final local = dateTime.toLocal();
    final now = DateTime.now();
    final today = DateTime(now.year, now.month, now.day);
    final date = DateTime(local.year, local.month, local.day);
    final diff = today.difference(date).inDays;
    if (diff == 0) {
      return 'Today';
    }
    if (diff == 1) {
      return 'Yesterday';
    }

    const months = [
      'Jan',
      'Feb',
      'Mar',
      'Apr',
      'May',
      'Jun',
      'Jul',
      'Aug',
      'Sep',
      'Oct',
      'Nov',
      'Dec',
    ];
    return '${months[local.month - 1]} ${local.day}';
  }

  String _fallbackTitle({
    required String title,
    required String brandName,
    required int dealId,
    required String fallbackPrefix,
  }) {
    final trimmedTitle = title.trim();
    if (trimmedTitle.isNotEmpty) {
      return trimmedTitle;
    }
    final trimmedBrand = brandName.trim();
    if (trimmedBrand.isNotEmpty && trimmedBrand != 'Brand unavailable') {
      return '$trimmedBrand $fallbackPrefix';
    }
    return 'Deal #$dealId';
  }

  String _fallbackBrand(String brandName, String brandSlug) {
    final trimmedBrand = brandName.trim();
    if (trimmedBrand.isNotEmpty) {
      return trimmedBrand;
    }
    final trimmedSlug = brandSlug.trim();
    if (trimmedSlug.isEmpty) {
      return 'Brand unavailable';
    }
    return trimmedSlug
        .replaceAll('_', ' ')
        .split(' ')
        .where((part) => part.isNotEmpty)
        .map((part) => '${part[0].toUpperCase()}${part.substring(1)}')
        .join(' ');
  }

  Widget _summaryCard({
    required IconData icon,
    required String label,
    required int value,
    required Color tint,
  }) {
    return Expanded(
      child: Container(
        padding: const EdgeInsets.all(14),
        decoration: BoxDecoration(
          color: white,
          borderRadius: BorderRadius.circular(18),
          border: Border.all(color: textfieldColor, width: 1.2),
        ),
        child: Row(
          children: [
            Container(
              width: 42,
              height: 42,
              decoration: BoxDecoration(
                color: tint.withValues(alpha: 0.12),
                borderRadius: BorderRadius.circular(14),
              ),
              alignment: Alignment.center,
              child: Icon(icon, color: tint),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    '$value',
                    style: h2.copyWith(fontSize: 22, color: Colors.black87),
                  ),
                  const SizedBox(height: 2),
                  Text(label, style: body.copyWith(color: Colors.black54)),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }

  String _initialsForName(String name) {
    final parts = name
        .trim()
        .split(RegExp(r'\s+'))
        .where((part) => part.isNotEmpty)
        .toList();
    if (parts.isEmpty) {
      return '?';
    }
    if (parts.length == 1) {
      return parts.first.substring(0, 1).toUpperCase();
    }
    return '${parts.first.substring(0, 1)}${parts.last.substring(0, 1)}'
        .toUpperCase();
  }

  IconData _eventIcon(String eventType) {
    switch (eventType) {
      case 'saved_deal':
        return Icons.bookmark_rounded;
      case 'shared_deal':
        return Icons.send_rounded;
      case 'claimed_deal':
      case 'ate_deal':
        return Icons.restaurant_rounded;
      case 'became_friends':
        return Icons.people_alt_rounded;
      default:
        return Icons.notifications_none_rounded;
    }
  }

  Color _eventTint(String eventType) {
    switch (eventType) {
      case 'saved_deal':
        return primary;
      case 'shared_deal':
        return const Color(0xFF2563EB);
      case 'claimed_deal':
      case 'ate_deal':
        return Colors.green;
      case 'became_friends':
        return const Color(0xFF7C3AED);
      default:
        return Colors.black54;
    }
  }

  Widget _metaPill({
    required String label,
    required Color tint,
    IconData? icon,
  }) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
      decoration: BoxDecoration(
        color: tint.withValues(alpha: 0.10),
        borderRadius: BorderRadius.circular(999),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          if (icon != null) ...[
            Icon(icon, size: 14, color: tint),
            const SizedBox(width: 6),
          ],
          Text(
            label,
            style: body.copyWith(
              color: tint,
              fontWeight: FontWeight.w700,
              fontSize: 13,
            ),
          ),
        ],
      ),
    );
  }

  Widget _activityPulseCard() {
    final sharedClaims = _claimedDeals
        .where((claim) => claim.sharedWithFriends)
        .length;
    return Container(
      margin: const EdgeInsets.only(bottom: 16),
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: white,
        borderRadius: BorderRadius.circular(18),
        border: Border.all(color: textfieldColor, width: 1.2),
      ),
      child: Row(
        children: [
          Expanded(
            child: Text(
              'Your activity is looking solid. ${_claimedDeals.length} claimed meals, $sharedClaims shared to the feed, and ${_feedEvents.length} friend updates.',
              style: body.copyWith(
                color: Colors.black87,
                fontWeight: FontWeight.w700,
              ),
            ),
          ),
          const SizedBox(width: 12),
          Container(
            width: 42,
            height: 42,
            decoration: BoxDecoration(
              color: primary.withValues(alpha: 0.12),
              borderRadius: BorderRadius.circular(14),
            ),
            alignment: Alignment.center,
            child: const Icon(Icons.insights_rounded, color: primary),
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final visibleSavedDeals = _savedDeals
        .where((deal) => !_archivedDealIds.contains(deal.dealId.toString()))
        .toList();
    final hiddenArchivedCount = _savedDeals.length - visibleSavedDeals.length;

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
                'Keep deals for later and track what you and your friends have been eating.',
                style: body.copyWith(color: Colors.black54, fontSize: 15),
              ),
              const SizedBox(height: 16),
              Row(
                children: [
                  _summaryCard(
                    icon: Icons.bookmark_rounded,
                    label: 'Saved now',
                    value: visibleSavedDeals.length,
                    tint: primary,
                  ),
                  const SizedBox(width: 12),
                  _summaryCard(
                    icon: Icons.restaurant_rounded,
                    label: 'Claimed meals',
                    value: _claimedDeals.length,
                    tint: Colors.green,
                  ),
                ],
              ),
              if (hiddenArchivedCount > 0) ...[
                const SizedBox(height: 12),
                Container(
                  padding: const EdgeInsets.all(14),
                  decoration: BoxDecoration(
                    color: const Color(0xFFFFF7ED),
                    borderRadius: BorderRadius.circular(16),
                    border: Border.all(color: const Color(0xFFFED7AA)),
                  ),
                  child: Row(
                    children: [
                      const Icon(
                        Icons.archive_outlined,
                        color: Color(0xFFEA580C),
                      ),
                      const SizedBox(width: 10),
                      Expanded(
                        child: Text(
                          '$hiddenArchivedCount claimed one-time ${hiddenArchivedCount == 1 ? 'deal is' : 'deals are'} hidden from Saved.',
                          style: body.copyWith(
                            color: Colors.black87,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
              ],
              const SizedBox(height: 16),
              SegmentedButton<int>(
                segments: const [
                  ButtonSegment<int>(
                    value: 0,
                    label: Text('Saved'),
                    icon: Icon(Icons.bookmark_border),
                  ),
                  ButtonSegment<int>(
                    value: 1,
                    label: Text('Activity'),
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
                _sectionLabel(
                  visibleSavedDeals.isEmpty
                      ? 'Saved for later'
                      : 'Saved for later · ${visibleSavedDeals.length}',
                ),
                if (visibleSavedDeals.isEmpty)
                  _emptyCard(
                    'No saved deals yet',
                    'Tap Save on a deal and it will show up here.',
                    icon: Icons.bookmark_border,
                  )
                else
                  ...visibleSavedDeals.map((deal) => _savedDealCard(deal)),
              ] else ...[
                _activityPulseCard(),
                if (_claimedDeals.isNotEmpty) ...[
                  _sectionLabel('Recently claimed · ${_claimedDeals.length}'),
                  ..._claimedDeals.map(_claimedDealCard),
                  const SizedBox(height: 12),
                ],
                _sectionLabel('Friends activity · ${_feedEvents.length}'),
                if (_feedEvents.isEmpty)
                  _emptyCard(
                    'No social activity yet',
                    'Saved deals and future claimed meals will show here.',
                    icon: Icons.dynamic_feed_outlined,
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

  Widget _emptyCard(String title, String subtitle, {required IconData icon}) {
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
          Container(
            width: 42,
            height: 42,
            decoration: BoxDecoration(
              color: primary.withValues(alpha: 0.12),
              borderRadius: BorderRadius.circular(14),
            ),
            alignment: Alignment.center,
            child: Icon(icon, color: primary),
          ),
          const SizedBox(height: 12),
          Text(title, style: body.copyWith(fontWeight: FontWeight.w800)),
          const SizedBox(height: 6),
          Text(subtitle, style: body.copyWith(color: Colors.black54)),
        ],
      ),
    );
  }

  Widget _savedDealCard(SavedDeal deal) {
    final brandLabel = _fallbackBrand(deal.brandName, deal.brandSlug);
    final titleLabel = _fallbackTitle(
      title: deal.dealTitle,
      brandName: brandLabel,
      dealId: deal.dealId,
      fallbackPrefix: 'deal',
    );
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
                  brandLabel,
                  style: body.copyWith(
                    color: Colors.black54,
                    fontWeight: FontWeight.w700,
                  ),
                ),
                const SizedBox(height: 4),
                Text(
                  titleLabel,
                  style: h2.copyWith(fontSize: 18, color: Colors.black87),
                ),
                const SizedBox(height: 4),
                Text(
                  'Saved ${_compactDate(deal.savedAt)}',
                  style: body.copyWith(color: Colors.black54),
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
    final brandLabel = _fallbackBrand(claim.brandName, claim.brandSlug);
    final titleLabel = _fallbackTitle(
      title: claim.dealTitle,
      brandName: brandLabel,
      dealId: claim.dealId,
      fallbackPrefix: 'deal',
    );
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
                Row(
                  children: [
                    Expanded(
                      child: Text(
                        brandLabel,
                        style: body.copyWith(
                          color: Colors.black54,
                          fontWeight: FontWeight.w700,
                        ),
                      ),
                    ),
                    Text(
                      _compactDate(claim.claimedAt),
                      style: body.copyWith(color: Colors.black45, fontSize: 13),
                    ),
                  ],
                ),
                const SizedBox(height: 4),
                Text(
                  titleLabel,
                  style: body.copyWith(
                    color: Colors.black87,
                    fontWeight: FontWeight.w800,
                  ),
                ),
                const SizedBox(height: 8),
                Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: [
                    _metaPill(
                      label: ratingText,
                      tint: const Color(0xFFF59E0B),
                      icon: Icons.star_rounded,
                    ),
                    _metaPill(
                      label: claim.sharedWithFriends
                          ? 'Shared to feed'
                          : 'Private',
                      tint: claim.sharedWithFriends
                          ? const Color(0xFF2563EB)
                          : Colors.black54,
                      icon: claim.sharedWithFriends
                          ? Icons.people_alt_rounded
                          : Icons.lock_outline,
                    ),
                    if (claim.archivedAt != null)
                      _metaPill(
                        label: 'Archived',
                        tint: const Color(0xFFEA580C),
                        icon: Icons.archive_outlined,
                      ),
                  ],
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _feedEventCard(FeedEvent event) {
    final tint = _eventTint(event.eventType);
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
          Container(
            width: 46,
            height: 46,
            decoration: BoxDecoration(
              color: tint.withValues(alpha: 0.12),
              borderRadius: BorderRadius.circular(14),
            ),
            alignment: Alignment.center,
            child: Stack(
              alignment: Alignment.center,
              children: [
                Text(
                  _initialsForName(event.actorDisplayName),
                  style: body.copyWith(
                    color: tint,
                    fontWeight: FontWeight.w800,
                  ),
                ),
                Positioned(
                  right: 2,
                  bottom: 2,
                  child: Container(
                    width: 18,
                    height: 18,
                    decoration: BoxDecoration(
                      color: white,
                      shape: BoxShape.circle,
                      border: Border.all(color: textfieldColor, width: 1),
                    ),
                    alignment: Alignment.center,
                    child: Icon(
                      _eventIcon(event.eventType),
                      size: 11,
                      color: tint,
                    ),
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Expanded(
                      child: Text(
                        '${event.actorDisplayName} ${_feedMessage(event)}',
                        style: body.copyWith(
                          color: Colors.black87,
                          fontWeight: FontWeight.w700,
                        ),
                      ),
                    ),
                    const SizedBox(width: 10),
                    Text(
                      _compactDate(event.createdAt),
                      style: body.copyWith(color: Colors.black45, fontSize: 13),
                    ),
                  ],
                ),
                const SizedBox(height: 8),
                Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: [
                    if ((event.brandName ?? '').isNotEmpty)
                      _metaPill(label: event.brandName!, tint: tint),
                    if (event.dealPrice != null)
                      _metaPill(
                        label: '\$${event.dealPrice!.toStringAsFixed(2)}',
                        tint: const Color(0xFFEA580C),
                        icon: Icons.attach_money_rounded,
                      ),
                    if (event.proteinPerDollar != null)
                      _metaPill(
                        label:
                            '${event.proteinPerDollar!.toStringAsFixed(1)} protein/\$',
                        tint: Colors.green,
                        icon: Icons.fitness_center_rounded,
                      ),
                    if (event.dealRating != null)
                      _metaPill(
                        label: '${event.dealRating}/5',
                        tint: const Color(0xFFF59E0B),
                        icon: Icons.star_rounded,
                      ),
                  ],
                ),
                if (event.targetDisplayName != null &&
                    event.targetDisplayName!.trim().isNotEmpty)
                  Padding(
                    padding: const EdgeInsets.only(top: 8),
                    child: Text(
                      'With ${event.targetDisplayName}',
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
