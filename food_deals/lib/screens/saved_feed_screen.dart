import 'package:flutter/material.dart';

import '../services/api_service.dart';
import '../theme/tokens.dart';
import '../widgets/controls.dart';
import '../widgets/responsive.dart';
import '../widgets/states.dart';
import 'deal_link_screen.dart';
import 'login_screen.dart';
import 'signup_screen.dart';

/// The four things a signed-in user has accumulated.
///
/// Claimed and Archived used to be folded into one "Activity" segment, which
/// put a friend's dinner and your own receipt in the same column. They are
/// separate lists in the design, and separate here.
enum _LibraryTab {
  saved(
    'Saved',
    emoji: '🔖',
    emptyTitle: 'No saved deals yet',
    emptySubtitle: 'Tap the bookmark on any deal to keep it here.',
  ),
  activity(
    'Activity',
    emoji: '👥',
    emptyTitle: 'No friends activity',
    emptySubtitle: 'Add friends to see what they have been claiming.',
  ),
  claimed(
    'Claimed',
    emoji: '✅',
    emptyTitle: 'No claimed meals yet',
    emptySubtitle: 'Claim a deal and it will show up here.',
  ),
  archived(
    'Archived',
    emoji: '📦',
    emptyTitle: 'Nothing archived',
    emptySubtitle: 'Claimed one-time deals get filed here for reference.',
  );

  const _LibraryTab(
    this.label, {
    required this.emoji,
    required this.emptyTitle,
    required this.emptySubtitle,
  });

  final String label;
  final String emoji;
  final String emptyTitle;
  final String emptySubtitle;
}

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
  _LibraryTab _tab = _LibraryTab.saved;
  List<SavedDeal> _savedDeals = const [];
  List<FeedEvent> _feedEvents = const [];
  List<ClaimedDeal> _claimedDeals = const [];
  List<ArchivedDeal> _archivedDeals = const [];

  /// No session — same check as `MoreHubScreen`'s. A real Supabase access
  /// token is never an empty string, so `widget.accessToken.isEmpty` is a
  /// reliable "anonymous" signal without reaching into `Supabase.instance`
  /// directly (which throws if never initialized, as in a widget test).
  bool get _isAnonymous => widget.accessToken.isEmpty;

  @override
  void initState() {
    super.initState();
    if (!_isAnonymous) {
      _load();
    } else {
      _isLoading = false;
    }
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
        _archivedDeals = results[3] as List<ArchivedDeal>;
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

  /// Saved deals that have not since been archived.
  ///
  /// Claiming a one-time deal archives it, and a spent coupon sitting at the
  /// top of Saved is noise. It stays reachable on the Archived tab.
  List<SavedDeal> get _visibleSavedDeals {
    final archivedIds = _archivedDeals.map((deal) => deal.dealId).toSet();
    return _savedDeals
        .where((deal) => !archivedIds.contains(deal.dealId))
        .toList();
  }

  bool get _hasAnyData =>
      _savedDeals.isNotEmpty ||
      _feedEvents.isNotEmpty ||
      _claimedDeals.isNotEmpty ||
      _archivedDeals.isNotEmpty;

  Future<void> _openDeal(int dealId) async {
    await Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (_) =>
            DealLinkScreen(dealId: '$dealId', apiService: widget.apiService),
      ),
    );
    if (!mounted) return;
    // Saving or claiming from the detail screen changes these lists.
    await _load();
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
      return 'recently';
    }
    final local = dateTime.toLocal();
    final now = DateTime.now();
    final today = DateTime(now.year, now.month, now.day);
    final date = DateTime(local.year, local.month, local.day);
    final diff = today.difference(date).inDays;
    if (diff == 0) {
      return 'today';
    }
    if (diff == 1) {
      return 'yesterday';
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
    return 'on ${months[local.month - 1]} ${local.day}';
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
        return AppColors.coral;
      case 'shared_deal':
        return AppColors.blue;
      case 'claimed_deal':
      case 'ate_deal':
        return AppColors.green;
      case 'became_friends':
        return AppColors.amber;
      default:
        return AppColors.inkTertiary;
    }
  }

  void _openSignup() {
    Navigator.push(
      context,
      MaterialPageRoute(
        builder: (context) => SignupScreen(apiService: widget.apiService),
      ),
    );
  }

  void _openLogin() {
    Navigator.push(
      context,
      MaterialPageRoute(
        builder: (context) => LoginScreen(apiService: widget.apiService),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final gutter = pageGutter(MediaQuery.of(context).size.width);

    if (_isAnonymous) {
      // The four tabs' own empty states ("Tap the bookmark...") would be
      // actively misleading here — tapping save without a session throws.
      // One prompt instead of four empty lists that imply saving would work.
      return Scaffold(
        backgroundColor: AppColors.lilac,
        body: SafeArea(
          child: ListView(
            padding: EdgeInsets.fromLTRB(
              gutter,
              AppSpacing.lg,
              gutter,
              AppSpacing.xl,
            ),
            children: [
              _header(),
              const SizedBox(height: AppSpacing.lg),
              _SavedSignInPrompt(onSignup: _openSignup, onLogin: _openLogin),
            ],
          ),
        ),
      );
    }

    return Scaffold(
      backgroundColor: AppColors.lilac,
      body: SafeArea(
        child: RefreshIndicator(
          color: AppColors.coral,
          onRefresh: _load,
          child: ListView(
            padding: EdgeInsets.fromLTRB(
              gutter,
              AppSpacing.lg,
              gutter,
              AppSpacing.xl,
            ),
            children: [
              _header(),
              const SizedBox(height: AppSpacing.lg),
              ChipTabs(
                labels: [for (final tab in _LibraryTab.values) tab.label],
                selectedIndex: _tab.index,
                onChanged: (index) =>
                    setState(() => _tab = _LibraryTab.values[index]),
              ),
              const SizedBox(height: AppSpacing.lg),
              ..._tabContent(),
            ],
          ),
        ),
      ),
    );
  }

  Widget _header() {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      mainAxisSize: MainAxisSize.min,
      children: [
        Text('🔖 YOUR LIBRARY', style: AppText.micro),
        const SizedBox(height: 2),
        Text('Saved', style: AppText.heading),
      ],
    );
  }

  List<Widget> _tabContent() {
    // Only the first load blocks: a refresh keeps the current list on screen
    // rather than replacing a populated tab with skeletons.
    if (_isLoading && !_hasAnyData) {
      return const [
        CardGrid(
          children: [SkeletonDealCard(), SkeletonDealCard(), SkeletonDealCard()],
        ),
      ];
    }

    if (_error != null && !_hasAnyData) {
      return [
        Padding(
          padding: const EdgeInsets.only(top: AppSpacing.xl),
          child: ErrorState(message: _error!, onRetry: _load),
        ),
      ];
    }

    return switch (_tab) {
      _LibraryTab.saved => _savedTab(),
      _LibraryTab.activity => _activityTab(),
      _LibraryTab.claimed => _claimedTab(),
      _LibraryTab.archived => _archivedTab(),
    };
  }

  List<Widget> _savedTab() {
    final visible = _visibleSavedDeals;
    final hidden = _savedDeals.length - visible.length;

    return [
      if (visible.isNotEmpty) ...[
        _countLine(visible.length, 'saved deal', 'saved deals'),
        const SizedBox(height: AppSpacing.md),
      ],
      if (hidden > 0) ...[
        _archivedNote(hidden),
        const SizedBox(height: AppSpacing.md),
      ],
      if (visible.isEmpty)
        _emptyFor(_LibraryTab.saved)
      else
        CardGrid(children: [for (final deal in visible) _savedCard(deal)]),
    ];
  }

  List<Widget> _activityTab() {
    if (_feedEvents.isEmpty) return [_emptyFor(_LibraryTab.activity)];

    return [
      _countLine(_feedEvents.length, 'friend update', 'friend updates'),
      const SizedBox(height: AppSpacing.md),
      CardGrid(children: [for (final event in _feedEvents) _feedCard(event)]),
    ];
  }

  List<Widget> _claimedTab() {
    if (_claimedDeals.isEmpty) return [_emptyFor(_LibraryTab.claimed)];

    return [
      _countLine(_claimedDeals.length, 'claimed meal', 'claimed meals'),
      const SizedBox(height: AppSpacing.md),
      CardGrid(children: [for (final claim in _claimedDeals) _claimedCard(claim)]),
    ];
  }

  List<Widget> _archivedTab() {
    if (_archivedDeals.isEmpty) return [_emptyFor(_LibraryTab.archived)];

    return [
      _countLine(_archivedDeals.length, 'archived deal', 'archived deals'),
      const SizedBox(height: AppSpacing.md),
      CardGrid(children: [for (final deal in _archivedDeals) _archivedCard(deal)]),
    ];
  }

  /// States what the list below is, the way the search screen's results header
  /// does.
  Widget _countLine(int count, String singular, String plural) {
    return Text(
      '$count ${count == 1 ? singular : plural}',
      style: AppText.caption,
    );
  }

  Widget _emptyFor(_LibraryTab tab) {
    return Padding(
      padding: const EdgeInsets.only(top: AppSpacing.xl),
      child: EmptyState(
        emoji: tab.emoji,
        title: tab.emptyTitle,
        subtitle: tab.emptySubtitle,
      ),
    );
  }

  Widget _archivedNote(int count) {
    return Container(
      padding: const EdgeInsets.all(AppSpacing.md),
      decoration: const BoxDecoration(
        color: AppColors.surface,
        borderRadius: AppRadius.blockBorder,
      ),
      child: Row(
        children: [
          const Icon(
            Icons.inventory_2_outlined,
            size: 16,
            color: AppColors.inkTertiary,
          ),
          const SizedBox(width: AppSpacing.sm),
          Expanded(
            child: Text(
              count == 1
                  ? '1 claimed deal moved to Archived.'
                  : '$count claimed deals moved to Archived.',
              style: AppText.caption,
            ),
          ),
        ],
      ),
    );
  }

  Widget _savedCard(SavedDeal deal) {
    final brand = _fallbackBrand(deal.brandName, deal.brandSlug);

    return _LibraryCard(
      icon: Icons.bookmark_rounded,
      tint: AppColors.coral,
      brand: brand,
      title: _fallbackTitle(
        title: deal.dealTitle,
        brandName: brand,
        dealId: deal.dealId,
        fallbackPrefix: 'deal',
      ),
      meta: 'Saved ${_compactDate(deal.savedAt)}',
      onTap: () => _openDeal(deal.dealId),
      trailing: IconButton(
        tooltip: 'Remove from saved',
        onPressed: () => _removeSavedDeal(deal),
        icon: const Icon(
          Icons.bookmark_remove_outlined,
          color: AppColors.inkTertiary,
        ),
      ),
    );
  }

  Widget _claimedCard(ClaimedDeal claim) {
    final brand = _fallbackBrand(claim.brandName, claim.brandSlug);
    final rating = claim.rating;

    return _LibraryCard(
      icon: Icons.restaurant_rounded,
      tint: AppColors.green,
      brand: brand,
      title: _fallbackTitle(
        title: claim.dealTitle,
        brandName: brand,
        dealId: claim.dealId,
        fallbackPrefix: 'deal',
      ),
      meta: 'Claimed ${_compactDate(claim.claimedAt)}',
      onTap: () => _openDeal(claim.dealId),
      chips: [
        if (rating != null)
          _MetaChip(
            label: '$rating/5',
            tint: AppColors.amber,
            icon: Icons.star_rounded,
          ),
        _MetaChip(
          label: claim.sharedWithFriends ? 'Shared to feed' : 'Private',
          tint: claim.sharedWithFriends ? AppColors.blue : AppColors.inkTertiary,
          icon: claim.sharedWithFriends
              ? Icons.people_alt_rounded
              : Icons.lock_outline,
        ),
      ],
    );
  }

  Widget _archivedCard(ArchivedDeal deal) {
    final brand = _fallbackBrand(deal.brandName, deal.brandSlug);
    final reason = deal.reason.trim();

    return _LibraryCard(
      icon: Icons.inventory_2_outlined,
      tint: AppColors.inkTertiary,
      brand: brand,
      title: _fallbackTitle(
        title: deal.dealTitle,
        brandName: brand,
        dealId: deal.dealId,
        fallbackPrefix: 'deal',
      ),
      meta: 'Archived ${_compactDate(deal.archivedAt)}',
      onTap: () => _openDeal(deal.dealId),
      chips: [
        if (reason.isNotEmpty)
          _MetaChip(
            label: '${reason[0].toUpperCase()}${reason.substring(1)}',
            tint: AppColors.inkTertiary,
          ),
      ],
    );
  }

  Widget _feedCard(FeedEvent event) {
    final tint = _eventTint(event.eventType);
    final price = event.dealPrice;
    final proteinPerDollar = event.proteinPerDollar;
    final rating = event.dealRating;
    final brand = event.brandName ?? '';
    final target = event.targetDisplayName?.trim() ?? '';

    return Container(
      padding: const EdgeInsets.all(AppSpacing.lg),
      decoration: BoxDecoration(
        color: AppColors.surface,
        borderRadius: AppRadius.cardBorder,
        border: Border.all(color: AppColors.hairline),
        boxShadow: AppShadows.card,
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          _avatar(event, tint),
          const SizedBox(width: AppSpacing.md),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              mainAxisSize: MainAxisSize.min,
              children: [
                Text(
                  '${event.actorDisplayName} ${_feedMessage(event)}',
                  style: AppText.bodyStrong,
                ),
                const SizedBox(height: 4),
                Text(_compactDate(event.createdAt), style: AppText.caption),
                if (target.isNotEmpty) ...[
                  const SizedBox(height: 2),
                  Text('With $target', style: AppText.caption),
                ],
                const SizedBox(height: AppSpacing.sm),
                Wrap(
                  spacing: AppSpacing.sm,
                  runSpacing: 6,
                  children: [
                    if (brand.isNotEmpty)
                      _MetaChip(label: brand, tint: AppColors.inkSecondary),
                    if (price != null)
                      _MetaChip(
                        label: '\$${price.toStringAsFixed(2)}',
                        tint: AppColors.coral,
                      ),
                    if (proteinPerDollar != null)
                      _MetaChip(
                        label: '${proteinPerDollar.toStringAsFixed(1)} g/\$',
                        tint: AppColors.green,
                      ),
                    if (rating != null)
                      _MetaChip(
                        label: '$rating/5',
                        tint: AppColors.amber,
                        icon: Icons.star_rounded,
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

  Widget _avatar(FeedEvent event, Color tint) {
    return SizedBox(
      width: 44,
      height: 44,
      child: Stack(
        children: [
          Container(
            width: 44,
            height: 44,
            decoration: BoxDecoration(
              color: tint.withValues(alpha: 0.12),
              borderRadius: AppRadius.blockBorder,
            ),
            alignment: Alignment.center,
            child: Text(
              _initialsForName(event.actorDisplayName),
              style: AppText.bodyStrong.copyWith(color: tint),
            ),
          ),
          Positioned(
            right: 0,
            bottom: 0,
            child: Container(
              width: 18,
              height: 18,
              decoration: BoxDecoration(
                color: AppColors.surface,
                shape: BoxShape.circle,
                border: Border.all(color: AppColors.hairline),
              ),
              alignment: Alignment.center,
              child: Icon(_eventIcon(event.eventType), size: 11, color: tint),
            ),
          ),
        ],
      ),
    );
  }
}

class _SavedSignInPrompt extends StatelessWidget {
  const _SavedSignInPrompt({required this.onSignup, required this.onLogin});

  final VoidCallback onSignup;
  final VoidCallback onLogin;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(AppSpacing.lg),
      decoration: BoxDecoration(
        color: AppColors.surface,
        borderRadius: AppRadius.cardBorder,
        border: Border.all(color: AppColors.hairline),
        boxShadow: AppShadows.card,
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        mainAxisSize: MainAxisSize.min,
        children: [
          Text('Sign in to see your library', style: AppText.subhead),
          const SizedBox(height: 2),
          Text(
            'Saved, claimed and archived deals — and friend activity —'
            ' need an account to keep.',
            style: AppText.caption,
          ),
          const SizedBox(height: AppSpacing.lg),
          Row(
            children: [
              Expanded(
                child: PillButton(label: 'Sign up', onPressed: onSignup),
              ),
              const SizedBox(width: AppSpacing.md),
              Expanded(
                child: PillButton(
                  label: 'Log in',
                  variant: PillVariant.secondary,
                  onPressed: onLogin,
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }
}

/// One entry in a library list — saved, claimed or archived.
///
/// Deliberately not a [DealCard]: these rows come from `saved_deals` and its
/// siblings, which carry a title and a brand but no price or macros, so there
/// is no rank or metric to lead with. Showing the card shape without its
/// numbers would promise data that is not there.
class _LibraryCard extends StatelessWidget {
  const _LibraryCard({
    required this.icon,
    required this.tint,
    required this.brand,
    required this.title,
    required this.meta,
    this.chips = const [],
    this.trailing,
    this.onTap,
  });

  final IconData icon;
  final Color tint;
  final String brand;
  final String title;
  final String meta;
  final List<Widget> chips;
  final Widget? trailing;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    return Material(
      color: AppColors.surface,
      borderRadius: AppRadius.cardBorder,
      child: InkWell(
        onTap: onTap,
        borderRadius: AppRadius.cardBorder,
        child: Ink(
          decoration: BoxDecoration(
            color: AppColors.surface,
            borderRadius: AppRadius.cardBorder,
            border: Border.all(color: AppColors.hairline),
            boxShadow: AppShadows.card,
          ),
          padding: const EdgeInsets.all(AppSpacing.lg),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Container(
                width: 44,
                height: 44,
                decoration: BoxDecoration(
                  color: tint.withValues(alpha: 0.12),
                  borderRadius: AppRadius.blockBorder,
                ),
                alignment: Alignment.center,
                child: Icon(icon, size: 20, color: tint),
              ),
              const SizedBox(width: AppSpacing.md),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Text(
                      brand.toUpperCase(),
                      style: AppText.micro,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                    ),
                    const SizedBox(height: 2),
                    Text(
                      title,
                      style: AppText.bodyStrong,
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                    ),
                    const SizedBox(height: 4),
                    Text(meta, style: AppText.caption),
                    if (chips.isNotEmpty) ...[
                      const SizedBox(height: AppSpacing.sm),
                      Wrap(spacing: AppSpacing.sm, runSpacing: 6, children: chips),
                    ],
                  ],
                ),
              ),
              if (trailing != null) ...[
                const SizedBox(width: AppSpacing.sm),
                trailing!,
              ],
            ],
          ),
        ),
      ),
    );
  }
}

/// Tinted pill carrying one fact about an entry — a rating, a price, whether a
/// claim was shared.
class _MetaChip extends StatelessWidget {
  const _MetaChip({required this.label, required this.tint, this.icon});

  final String label;
  final Color tint;
  final IconData? icon;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
      decoration: BoxDecoration(
        color: tint.withValues(alpha: 0.12),
        borderRadius: AppRadius.pill,
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          if (icon != null) ...[
            Icon(icon, size: 12, color: tint),
            const SizedBox(width: 4),
          ],
          Text(
            label,
            style: AppText.caption.copyWith(
              color: tint,
              fontWeight: FontWeight.w700,
            ),
          ),
        ],
      ),
    );
  }
}
