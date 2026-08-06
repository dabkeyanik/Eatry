import 'package:flutter/material.dart';
import 'package:food_deals/constants.dart';
import 'package:food_deals/models/rank_mode.dart';
import 'package:food_deals/routing.dart';
import 'package:food_deals/services/api_service.dart';
import 'package:food_deals/services/delivery_app_linker.dart';
import 'package:food_deals/theme/tokens.dart';
import 'package:food_deals/widgets/controls.dart';
import 'package:food_deals/widgets/deal_card.dart';
import 'package:food_deals/widgets/responsive.dart';
import 'package:food_deals/widgets/states.dart';
import 'package:food_deals/widgets/stats.dart';
import 'package:url_launcher/url_launcher.dart';

import 'brand_screen.dart';

class DealDetailScreen extends StatefulWidget {
  const DealDetailScreen({
    required this.deal,
    required this.accessToken,
    required this.metric,
    this.apiService,
    super.key,
  });

  final DealSummary deal;
  final String accessToken;
  final String metric;
  final ApiService? apiService;

  @override
  State<DealDetailScreen> createState() => _DealDetailScreenState();
}

class _DealDetailScreenState extends State<DealDetailScreen> {
  late final ApiService _apiService = widget.apiService ?? ApiService();
  late Future<DealDetailResult> _detailFuture;
  bool _isSaved = false;
  bool _isActionLoading = false;
  bool _shareEatsEnabled = true;

  @override
  void initState() {
    super.initState();
    _detailFuture = _apiService.getDealDetail(
      accessToken: widget.accessToken,
      dealId: widget.deal.dealId,
      metric: widget.metric,
    );
    _loadActionState();
  }

  Future<void> _loadActionState() async {
    final dealId = int.tryParse(widget.deal.dealId);
    try {
      final results = await Future.wait([
        if (dealId != null)
          _apiService.getSavedDeals(accessToken: widget.accessToken)
        else
          Future.value(const <SavedDeal>[]),
        _apiService.getMyProfile(accessToken: widget.accessToken),
      ]);

      if (!mounted) return;

      final savedDeals = results[0] as List<SavedDeal>;
      final profile = results[1] as UserProfile?;
      setState(() {
        _shareEatsEnabled = profile?.shareClaimedMeals ?? true;
        _isSaved = dealId != null
            ? savedDeals.any((deal) => deal.dealId == dealId)
            : false;
      });
    } catch (_) {
      if (!mounted) return;
      setState(() {
        _shareEatsEnabled = true;
      });
    }
  }

  String _slugifyStoreName(String name) {
    return name
        .toLowerCase()
        .replaceAll(RegExp(r'[^a-z0-9\s-]'), '')
        .trim()
        .replaceAll(RegExp(r'\s+'), '-');
  }

  Future<void> _openProvider(
    BuildContext context,
    String provider,
    String title,
    DealDetailResult detail,
  ) async {
    final launched = await DeliveryAppLinker.openStore(
      platform: provider,
      storeData: {
        'listingUrl': widget.deal.listingUrl,
        'storeUuid': widget.deal.storeExternalId,
        'storeSlug': _slugifyStoreName(
          detail.brandName.isNotEmpty
              ? detail.brandName
              : widget.deal.restaurant,
        ),
        'itemSlug': _slugifyStoreName(widget.deal.title),
      },
    );

    if (!context.mounted || launched) {
      return;
    }

    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(content: Text('Could not open $title for this deal yet.')),
    );
  }

  bool _isCouponImageDeal(DealDetailResult detail) {
    return widget.deal.dealType == 'coupon_image' ||
        detail.dealType == 'coupon_image';
  }

  String? _couponCode(DealDetailResult detail) {
    final match = RegExp(
      r'\b([A-Z]{2}\d{2,})\b',
    ).firstMatch('${widget.deal.title} ${detail.title} ${detail.rawTitle}');
    return match?.group(1);
  }

  Uri? _couponLandingUriFromSummary() {
    final exactClaim = widget.deal.couponLinks?.claimUrl?.trim();
    if (exactClaim != null && exactClaim.isNotEmpty) {
      return Uri.tryParse(exactClaim);
    }
    final imageUrl = widget.deal.couponLinks?.imageUrl?.trim();
    if (imageUrl != null && imageUrl.isNotEmpty) {
      return Uri.tryParse(imageUrl);
    }
    final galleryUrl = widget.deal.couponLinks?.galleryUrl?.trim();
    if (galleryUrl != null && galleryUrl.isNotEmpty) {
      return Uri.tryParse(galleryUrl);
    }
    if (widget.deal.dealType != 'coupon_image' ||
        !widget.deal.restaurant.toLowerCase().contains('burger king')) {
      return null;
    }
    final code = RegExp(
      r'\b([A-Z]{2}\d{2,})\b',
    ).firstMatch(widget.deal.title)?.group(1);
    final suffix = code == null ? '' : '#$code';
    return Uri.parse('https://www.burgerking.com.my/offer/coupon$suffix');
  }

  Uri? _couponLandingUri(DealDetailResult detail) {
    final exactClaim = detail.couponLinks?.claimUrl?.trim();
    if (exactClaim != null && exactClaim.isNotEmpty) {
      return Uri.tryParse(exactClaim);
    }
    final imageUrl = detail.couponLinks?.imageUrl?.trim();
    if (imageUrl != null && imageUrl.isNotEmpty) {
      return Uri.tryParse(imageUrl);
    }
    final galleryUrl = detail.couponLinks?.galleryUrl?.trim();
    if (galleryUrl != null && galleryUrl.isNotEmpty) {
      return Uri.tryParse(galleryUrl);
    }
    final restaurantHaystack = '${widget.deal.restaurant} ${detail.brandName}'
        .toLowerCase();
    if (!_isCouponImageDeal(detail) ||
        !restaurantHaystack.contains('burger king')) {
      return null;
    }
    final code = _couponCode(detail);
    final suffix = code == null ? '' : '#$code';
    return Uri.parse('https://www.burgerking.com.my/offer/coupon$suffix');
  }

  Future<void> _openCouponPage(DealDetailResult detail) async {
    final uri = _couponLandingUri(detail);
    if (uri == null) {
      return;
    }
    final launched = await launchUrl(uri, mode: LaunchMode.externalApplication);
    if (!mounted || launched) {
      return;
    }
    ScaffoldMessenger.of(context).showSnackBar(
      const SnackBar(content: Text('Could not open the coupon page.')),
    );
  }

  Widget _sectionCard({
    required String title,
    required String subtitle,
    required List<Widget> children,
  }) {
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: white,
        borderRadius: BorderRadius.circular(18),
        border: Border.all(color: textfieldColor),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(title, style: h2.copyWith(fontSize: 18, color: Colors.black87)),
          const SizedBox(height: 6),
          Text(
            subtitle,
            style: body.copyWith(color: Colors.black54, fontSize: 14),
          ),
          const SizedBox(height: 14),
          ...children,
        ],
      ),
    );
  }

  String _primaryClaimLabel(DealDetailResult detail) {
    if (_isCouponImageDeal(detail)) {
      return 'Claim after using coupon';
    }
    if (_isOneTimeDeal(detail)) {
      return 'Claim & archive';
    }
    return 'Claim deal';
  }

  String _primaryClaimSubtitle(DealDetailResult detail) {
    if (_isCouponImageDeal(detail)) {
      return 'Open the official coupon first, then mark it claimed when you use it.';
    }
    if (_isOneTimeDeal(detail)) {
      return 'We will hide this from future deal lists after you claim it.';
    }
    return 'Mark this deal used and optionally rate it right away.';
  }

  void _showMessage(String message) {
    ScaffoldMessenger.of(
      context,
    ).showSnackBar(SnackBar(content: Text(message)));
  }

  Widget _actionHintRow({
    required IconData icon,
    required String title,
    required String subtitle,
  }) {
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Container(
          width: 34,
          height: 34,
          decoration: BoxDecoration(
            color: primary.withValues(alpha: 0.12),
            borderRadius: BorderRadius.circular(12),
          ),
          alignment: Alignment.center,
          child: Icon(icon, color: primary, size: 18),
        ),
        const SizedBox(width: 12),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                title,
                style: body.copyWith(
                  fontWeight: FontWeight.w700,
                  color: Colors.black87,
                ),
              ),
              const SizedBox(height: 2),
              Text(subtitle, style: body.copyWith(color: Colors.black54)),
            ],
          ),
        ),
      ],
    );
  }

  Widget _optionTile(DealOptionResult option) {
    // Macros and price on one line, with the metric that drove the ranking
    // pulled out to the right in mono so options compare down the column.
    final facts = <String>[
      if (option.proteinG != null) '${option.proteinG!.round()}g prot',
      if (option.calories != null) '${option.calories!.round()} kcal',
      if (option.price != null) '\$${option.price!.toStringAsFixed(2)}',
    ].join(' · ');

    return Padding(
      padding: const EdgeInsets.symmetric(
        horizontal: AppSpacing.lg,
        vertical: AppSpacing.md,
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              mainAxisSize: MainAxisSize.min,
              children: [
                Text(
                  option.optionLabel ?? 'Option #${option.overallRank}',
                  style: AppText.bodyStrong,
                ),
                if (facts.isNotEmpty) ...[
                  const SizedBox(height: 2),
                  Text(facts, style: AppText.caption),
                ],
                for (final item in option.items)
                  Padding(
                    padding: const EdgeInsets.only(top: 2),
                    child: Text(
                      '${item.quantity}× ${item.name}'
                      '${item.proteinG != null ? ' · ${item.proteinG!.round()}g' : ''}',
                      style: AppText.caption.copyWith(
                        color: AppColors.inkTertiary,
                      ),
                    ),
                  ),
              ],
            ),
          ),
          if (option.proteinPerDollar != null) ...[
            const SizedBox(width: AppSpacing.sm),
            Text(
              '${option.proteinPerDollar!.toStringAsFixed(1)} g/\$',
              style: AppText.metric(14),
            ),
          ],
        ],
      ),
    );
  }

  String _dealShareLink() {
    final couponUri = _couponLandingUriFromSummary();
    if (couponUri != null) {
      return couponUri.toString();
    }
    final listingUrl = widget.deal.listingUrl?.trim();
    if (listingUrl != null && listingUrl.isNotEmpty) {
      return listingUrl;
    }
    return dealShareUrl(widget.deal.dealId);
  }

  bool _isOneTimeDeal(DealDetailResult detail) {
    final haystack = [
      widget.deal.title,
      detail.title,
      detail.rawTitle,
      detail.summary ?? '',
    ].join(' ').toLowerCase();

    return haystack.contains('one-time') ||
        haystack.contains('one time') ||
        haystack.contains('single use') ||
        haystack.contains('new user') ||
        haystack.contains('new app user') ||
        haystack.contains('first order') ||
        haystack.contains('first purchase');
  }

  Future<void> _toggleSaved() async {
    final dealId = int.tryParse(widget.deal.dealId);
    if (dealId == null) {
      _showMessage('This deal cannot be saved yet.');
      return;
    }

    setState(() => _isActionLoading = true);
    try {
      if (_isSaved) {
        await _apiService.unsaveDeal(
          accessToken: widget.accessToken,
          dealId: dealId,
        );
      } else {
        await _apiService.saveDeal(
          accessToken: widget.accessToken,
          dealId: dealId,
        );
      }
      if (!mounted) return;
      setState(() => _isSaved = !_isSaved);
      _showMessage(
        _isSaved
            ? 'Saved to your deals for later.'
            : 'Removed from saved deals.',
      );
    } catch (e) {
      if (!mounted) return;
      _showMessage(e.toString().replaceFirst('Exception: ', ''));
    } finally {
      if (mounted) setState(() => _isActionLoading = false);
    }
  }

  Future<void> _shareDealViaMessages() async {
    try {
      final friends = await _apiService.getFriends(
        accessToken: widget.accessToken,
      );
      if (!mounted) return;

      final selectedFriend = await showModalBottomSheet<Friendship?>(
        context: context,
        showDragHandle: true,
        builder: (context) {
          return SafeArea(
            child: Padding(
              padding: const EdgeInsets.all(20),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    'Share via Messages',
                    style: h2.copyWith(fontSize: 24, color: Colors.black87),
                  ),
                  const SizedBox(height: 8),
                  Text(
                    'Pick a friend to personalize the message. We will open Messages with a deal link.',
                    style: body.copyWith(color: Colors.black54),
                  ),
                  const SizedBox(height: 14),
                  if (friends.isEmpty)
                    ListTile(
                      contentPadding: EdgeInsets.zero,
                      title: const Text('Open generic message'),
                      subtitle: const Text('No friends added yet'),
                      onTap: () => Navigator.pop(context, null),
                    )
                  else
                    ...friends.map(
                      (friend) => ListTile(
                        contentPadding: EdgeInsets.zero,
                        leading: CircleAvatar(
                          backgroundColor: primary.withValues(alpha: 0.15),
                          child: const Icon(Icons.person, color: primary),
                        ),
                        title: Text(friend.otherDisplayName),
                        subtitle: Text('@${friend.otherUsername}'),
                        onTap: () => Navigator.pop(context, friend),
                      ),
                    ),
                ],
              ),
            ),
          );
        },
      );

      if (!mounted) return;

      final targetName = selectedFriend?.otherDisplayName;
      final smsBody =
          '${targetName != null ? "Hey $targetName, " : ""}check out this FoodDeals find: ${widget.deal.title} at ${widget.deal.restaurant}. ${_dealShareLink()}';
      final uri = Uri.parse('sms:&body=${Uri.encodeComponent(smsBody)}');
      final launched = await launchUrl(uri);
      if (!mounted || launched) return;
      _showMessage('Could not open Messages for this share.');
    } catch (e) {
      if (!mounted) return;
      _showMessage(e.toString().replaceFirst('Exception: ', ''));
    }
  }

  Future<void> _claimDeal(DealDetailResult detail) async {
    final dealId = int.tryParse(widget.deal.dealId);
    if (dealId == null) {
      if (!mounted) return;
      _showMessage('This deal cannot be claimed yet.');
      return;
    }

    final shouldArchive = _isOneTimeDeal(detail);
    double rating = 4;
    final selectedRating = await showModalBottomSheet<double?>(
      context: context,
      showDragHandle: true,
      builder: (context) {
        return StatefulBuilder(
          builder: (context, setModalState) {
            return SafeArea(
              child: Padding(
                padding: const EdgeInsets.fromLTRB(20, 12, 20, 24),
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      'Claim this deal',
                      style: h2.copyWith(fontSize: 24, color: Colors.black87),
                    ),
                    const SizedBox(height: 8),
                    Text(
                      'Add an optional 1 to 5 rating now, or skip and just mark it claimed.',
                      style: body.copyWith(color: Colors.black54),
                    ),
                    const SizedBox(height: 14),
                    if (shouldArchive) ...[
                      _actionHintRow(
                        icon: Icons.archive_outlined,
                        title: 'One-time offer',
                        subtitle:
                            'We will archive this deal after you claim it so it stops showing up in future lists.',
                      ),
                      const SizedBox(height: 12),
                    ],
                    _actionHintRow(
                      icon: _shareEatsEnabled
                          ? Icons.people_alt_outlined
                          : Icons.lock_outline,
                      title: _shareEatsEnabled
                          ? 'Friends feed is on'
                          : 'This claim stays private',
                      subtitle: _shareEatsEnabled
                          ? 'Your friends can see this meal activity in their feed.'
                          : 'You can change meal sharing later in Settings.',
                    ),
                    const SizedBox(height: 16),
                    Text(
                      '${rating.toStringAsFixed(0)}/5',
                      style: h2.copyWith(fontSize: 30, color: primary),
                    ),
                    Slider(
                      value: rating,
                      min: 1,
                      max: 5,
                      divisions: 4,
                      label: rating.toStringAsFixed(0),
                      activeColor: primary,
                      onChanged: (value) => setModalState(() => rating = value),
                    ),
                    const SizedBox(height: 8),
                    Row(
                      children: [
                        Expanded(
                          child: OutlinedButton(
                            onPressed: () => Navigator.pop(context, null),
                            child: const Text('Skip'),
                          ),
                        ),
                        const SizedBox(width: 12),
                        Expanded(
                          child: ElevatedButton(
                            onPressed: () => Navigator.pop(context, rating),
                            style: ElevatedButton.styleFrom(
                              backgroundColor: primary,
                              foregroundColor: white,
                            ),
                            child: const Text('Save Rating'),
                          ),
                        ),
                      ],
                    ),
                  ],
                ),
              ),
            );
          },
        );
      },
    );

    setState(() => _isActionLoading = true);
    try {
      await _apiService.claimDeal(
        accessToken: widget.accessToken,
        dealId: dealId,
        rating: selectedRating?.round(),
        archive: shouldArchive,
        sharedWithFriends: _shareEatsEnabled,
      );

      if (_isSaved && shouldArchive) {
        setState(() => _isSaved = false);
      }

      if (!mounted) return;
      final claimedMessage = <String>[
        'Deal claimed',
        if (selectedRating != null)
          'rated ${selectedRating.toStringAsFixed(0)}/5',
        if (shouldArchive) 'archived from future lists',
      ].join(' • ');
      _showMessage(claimedMessage);
    } catch (e) {
      if (!mounted) return;
      _showMessage(e.toString().replaceFirst('Exception: ', ''));
    } finally {
      if (mounted) setState(() => _isActionLoading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppColors.lilac,
      appBar: AppBar(
        titleSpacing: 0,
        title: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(
              widget.deal.restaurant.toUpperCase(),
              style: AppText.micro,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
            ),
            // The deal title, not `subtitle` — that prefers the option
            // label, which is the right thing on a list card but reads as
            // the wrong heading once you are on the deal itself.
            Text(
              widget.deal.title,
              style: AppText.subhead,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
            ),
          ],
        ),
        actions: [
          IconButton(
            onPressed: _isActionLoading ? null : _toggleSaved,
            tooltip: _isSaved ? 'Saved for later' : 'Save for later',
            icon: Icon(
              _isSaved ? Icons.bookmark : Icons.bookmark_border,
              color: _isSaved ? AppColors.coral : AppColors.ink,
            ),
          ),
          IconButton(
            onPressed: _isActionLoading ? null : _shareDealViaMessages,
            tooltip: 'Share with a friend',
            icon: const Icon(Icons.share_outlined),
          ),
          const SizedBox(width: AppSpacing.xs),
        ],
      ),
      body: FutureBuilder<DealDetailResult>(
        future: _detailFuture,
        builder: (context, snapshot) {
          if (snapshot.connectionState == ConnectionState.waiting) {
            return _loadingBody();
          }

          if (snapshot.hasError) {
            return ErrorState(
              message: snapshot.error.toString().replaceFirst(
                'Exception: ',
                '',
              ),
              onRetry: _reloadDetail,
            );
          }

          final detail = snapshot.data;
          if (detail == null) {
            return const EmptyState(
              emoji: '🍔',
              title: 'Nothing to show',
              subtitle: 'No detail is available for this deal yet.',
            );
          }

          return _detailBody(detail);
        },
      ),
    );
  }

  void _reloadDetail() {
    setState(() {
      _detailFuture = _apiService.getDealDetail(
        accessToken: widget.accessToken,
        dealId: widget.deal.dealId,
        metric: widget.metric,
      );
    });
  }

  Widget _loadingBody() {
    return ListView(
      padding: const EdgeInsets.all(AppSpacing.gutter),
      children: const [
        SkeletonBox(width: double.infinity, height: 140, radius: 24),
        SizedBox(height: AppSpacing.md),
        Row(
          children: [
            Expanded(child: SkeletonBox(width: 100, height: 76, radius: 16)),
            SizedBox(width: AppSpacing.md),
            Expanded(child: SkeletonBox(width: 100, height: 76, radius: 16)),
            SizedBox(width: AppSpacing.md),
            Expanded(child: SkeletonBox(width: 100, height: 76, radius: 16)),
          ],
        ),
        SizedBox(height: AppSpacing.md),
        SkeletonBox(width: double.infinity, height: 72, radius: 16),
        SizedBox(height: AppSpacing.md),
        SkeletonBox(width: double.infinity, height: 180, radius: 24),
      ],
    );
  }

  Widget _detailBody(DealDetailResult detail) {
    final topOption = detail.options.isNotEmpty ? detail.options.first : null;
    final couponCode = detail.couponLinks?.code?.trim().isNotEmpty == true
        ? detail.couponLinks!.code!.trim()
        : _couponCode(detail);
    final couponLandingUri = _couponLandingUri(detail);
    final shouldArchive = _isOneTimeDeal(detail);

    final effectivePrice = topOption?.price ?? widget.deal.price;
    final regularPrice = topOption?.regularPrice ?? widget.deal.regularPrice;
    final savings =
        (regularPrice != null ? regularPrice - effectivePrice : null) ??
        widget.deal.savings;

    // What the deal is, and its numbers.
    final facts = <Widget>[
      _priceHeroCard(
        detail: detail,
        price: effectivePrice,
        regularPrice: regularPrice,
        savings: savings,
      ),
      const SizedBox(height: AppSpacing.md),
      _statRow(topOption),
      if (topOption?.discountedItem != null) ...[
        const SizedBox(height: AppSpacing.md),
        _discountedItemCard(topOption!),
      ],
      if (detail.summary != null && detail.summary!.trim().isNotEmpty) ...[
        const SizedBox(height: AppSpacing.md),
        Text(
          detail.summary!.trim(),
          style: AppText.body.copyWith(color: AppColors.inkSecondary),
        ),
      ],
    ];

    // What to do about it.
    final actions = <Widget>[
      _sectionCard(
        title: 'Before you claim',
        subtitle: _primaryClaimSubtitle(detail),
        children: [
          _actionHintRow(
            icon: _isSaved ? Icons.bookmark : Icons.bookmark_border,
            title: _isSaved ? 'Already saved' : 'Not saved yet',
            subtitle: _isSaved
                ? 'This deal is in your saved list already.'
                : 'Save it first if you want to come back later.',
          ),
          const SizedBox(height: AppSpacing.md),
          _actionHintRow(
            icon: _shareEatsEnabled
                ? Icons.people_alt_outlined
                : Icons.lock_outline,
            title: _shareEatsEnabled
                ? 'Friends can see claimed meals'
                : 'Claims stay private',
            subtitle: _shareEatsEnabled
                ? 'Your settings allow claimed meals to appear in the social feed.'
                : 'Meal sharing is off in Settings right now.',
          ),
          if (shouldArchive) ...[
            const SizedBox(height: AppSpacing.md),
            _actionHintRow(
              icon: Icons.archive_outlined,
              title: 'Auto-archives after claim',
              subtitle:
                  'This looks like a one-time offer, so we hide it once you claim it.',
            ),
          ],
          if (_isCouponImageDeal(detail)) ...[
            const SizedBox(height: AppSpacing.md),
            _actionHintRow(
              icon: Icons.local_offer_outlined,
              title: couponCode == null
                  ? 'Coupon page required'
                  : 'Coupon $couponCode required',
              subtitle:
                  'Open the official coupon page before heading out so you can show it at checkout.',
            ),
          ],
        ],
      ),
      if (couponLandingUri != null) ...[
        const SizedBox(height: AppSpacing.md),
        _couponCard(detail, couponCode),
      ],
      if (detail.options.isNotEmpty) ...[
        const SizedBox(height: AppSpacing.lg),
        _evaluatedOptions(detail),
      ],
      const SizedBox(height: AppSpacing.lg),
      _actions(detail),
    ];

    final gutter = pageGutter(MediaQuery.of(context).size.width);
    final padding = EdgeInsets.fromLTRB(
      gutter,
      AppSpacing.lg,
      gutter,
      AppSpacing.xl,
    );

    if (isWideLayout(context)) {
      // Side by side so the price, macros and score stay visible while reading
      // the options and reaching for an action, instead of scrolling between.
      return ListView(
        padding: padding,
        children: [
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Expanded(
                flex: 3,
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: facts,
                ),
              ),
              const SizedBox(width: AppSpacing.xl),
              Expanded(
                flex: 2,
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: actions,
                ),
              ),
            ],
          ),
        ],
      );
    }

    return ListView(
      padding: padding,
      children: [
        ...facts,
        const SizedBox(height: AppSpacing.lg),
        ...actions,
      ],
    );
  }

  /// Price, savings and the deal's rank, which is what it was ranked on.
  Widget _priceHeroCard({
    required DealDetailResult detail,
    required double price,
    required double? regularPrice,
    required double? savings,
  }) {
    final mode = RankMode.fromApiMetric(widget.metric);
    final rank = widget.deal.overallRank;
    final percentOff =
        (savings != null && regularPrice != null && regularPrice > 0)
        ? (savings / regularPrice * 100).round()
        : null;

    return Container(
      padding: const EdgeInsets.all(AppSpacing.xl),
      decoration: const BoxDecoration(
        color: AppColors.surface,
        borderRadius: AppRadius.cardBorder,
        boxShadow: AppShadows.raised,
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        mainAxisSize: MainAxisSize.min,
        children: [
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Row(
                      crossAxisAlignment: CrossAxisAlignment.baseline,
                      textBaseline: TextBaseline.alphabetic,
                      children: [
                        Text(
                          '\$${price.toStringAsFixed(2)}',
                          style: AppText.display.copyWith(
                            fontSize: 30,
                            color: AppColors.ink,
                          ),
                        ),
                        if (regularPrice != null && regularPrice > price) ...[
                          const SizedBox(width: AppSpacing.sm),
                          Text(
                            '\$${regularPrice.toStringAsFixed(2)}',
                            style: AppText.body.copyWith(
                              color: AppColors.inkFaint,
                              decoration: TextDecoration.lineThrough,
                            ),
                          ),
                        ],
                      ],
                    ),
                    if (savings != null && savings > 0) ...[
                      const SizedBox(height: AppSpacing.sm),
                      Container(
                        padding: const EdgeInsets.symmetric(
                          horizontal: 10,
                          vertical: 4,
                        ),
                        decoration: const BoxDecoration(
                          color: AppColors.greenWash,
                          borderRadius: AppRadius.pill,
                        ),
                        child: Text(
                          percentOff == null
                              ? 'Save \$${savings.toStringAsFixed(2)}'
                              : 'Save \$${savings.toStringAsFixed(2)} ($percentOff% off)',
                          style: AppText.caption.copyWith(
                            color: AppColors.green,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                      ),
                    ],
                  ],
                ),
              ),
              if (rank > 0) ...[
                const SizedBox(width: AppSpacing.md),
                Column(
                  crossAxisAlignment: CrossAxisAlignment.end,
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Text(
                      '#$rank',
                      style: AppText.metric(
                        38,
                        color: AppColors.forRank(rank),
                        weight: 800,
                      ),
                    ),
                    const SizedBox(height: 2),
                    Text(mode.label.toUpperCase(), style: AppText.micro),
                  ],
                ),
              ],
            ],
          ),
          const SizedBox(height: AppSpacing.md),
          Wrap(
            spacing: AppSpacing.sm,
            runSpacing: AppSpacing.sm,
            children: [
              if (DealBadge.of(widget.deal) != null)
                BadgeChip(badge: DealBadge.of(widget.deal)!),
              if (detail.minPurchaseAmount != null)
                _plainBadge(
                  Icons.receipt_long_outlined,
                  'Min \$${detail.minPurchaseAmount!.toStringAsFixed(0)}',
                ),
              _plainBadge(
                _shareEatsEnabled
                    ? Icons.people_alt_outlined
                    : Icons.lock_outline,
                _shareEatsEnabled
                    ? 'Shared with friends'
                    : 'Claims stay private',
              ),
            ],
          ),
        ],
      ),
    );
  }

  Widget _plainBadge(IconData icon, String label) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
      decoration: BoxDecoration(
        borderRadius: AppRadius.pill,
        border: Border.all(color: const Color(0x26000000)),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: 10, color: AppColors.inkSecondary),
          const SizedBox(width: 4),
          Text(
            label,
            style: AppText.micro.copyWith(
              color: AppColors.inkSecondary,
              letterSpacing: 0,
            ),
          ),
        ],
      ),
    );
  }

  Widget _statRow(DealOptionResult? option) {
    final protein = option?.proteinG ?? widget.deal.proteinG;
    final calories = option?.calories ?? widget.deal.calories;
    final perDollar = option?.proteinPerDollar ?? widget.deal.proteinPerDollar;
    final proteinPerCalorie =
        option?.proteinPerCalorie ?? widget.deal.proteinPerCalorie;
    // Calories needed for 1 g of protein — the reciprocal of
    // protein-per-calorie. Lower is leaner. Matches `RankMode.leanProtein`'s
    // own formula so this card and the ranked list read the same number.
    final caloriesPerGramProtein =
        (proteinPerCalorie != null && proteinPerCalorie > 0)
        ? 1 / proteinPerCalorie
        : null;

    // IntrinsicHeight so the four blocks match height even when one label
    // wraps. `stretch` alone would ask for infinite height inside the ListView.
    return IntrinsicHeight(
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          StatBlock(
            label: 'Protein',
            value: protein == null ? '—' : protein.round().toString(),
            unit: 'g',
            color: AppColors.green,
          ),
          const SizedBox(width: AppSpacing.md),
          StatBlock(
            label: 'Calories',
            value: calories == null ? '—' : calories.round().toString(),
            unit: 'kcal',
            color: AppColors.amber,
          ),
          const SizedBox(width: AppSpacing.md),
          StatBlock(
            label: r'Protein/$',
            value: perDollar == null ? '—' : perDollar.toStringAsFixed(1),
            unit: r'g/$',
          ),
          const SizedBox(width: AppSpacing.md),
          StatBlock(
            label: 'Lean Protein',
            value: caloriesPerGramProtein == null
                ? '—'
                : caloriesPerGramProtein.toStringAsFixed(1),
            unit: 'cal/g',
            color: AppColors.blue,
          ),
        ],
      ),
    );
  }

  /// The item the deal's top option actually discounts, and what that
  /// discount does to it — its regular standalone number next to the
  /// option's own (deal price already applied). Omitted entirely when the
  /// option is bundle-shaped and no single item is "the" discount (Phase 2.5).
  Widget _discountedItemCard(DealOptionResult option) {
    final item = option.discountedItem!;
    final mode = RankMode.fromApiMetric(widget.metric);
    final regularValue = mode.valueOfDiscountedItem(item);
    final dealValue = mode.valueOfOption(option);
    final hasComparison = regularValue != null && dealValue != null;

    return _sectionCard(
      title: 'What this deal is on',
      subtitle: '${item.title} at ${item.brandName}',
      children: [
        if (hasComparison) ...[
          IntrinsicHeight(
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Text('NORMALLY', style: AppText.micro),
                      const SizedBox(height: 4),
                      MetricValue(
                        value: mode.formatDiscountedItem(item),
                        unit: mode.unit,
                        size: 20,
                        color: AppColors.inkSecondary,
                        alignment: CrossAxisAlignment.start,
                      ),
                      if (item.regularPrice != null) ...[
                        const SizedBox(height: 2),
                        Text(
                          item.regularPriceIsEstimated
                              ? '\$${item.regularPrice!.toStringAsFixed(2)} (national average)'
                              : '\$${item.regularPrice!.toStringAsFixed(2)}',
                          style: AppText.caption,
                        ),
                      ],
                    ],
                  ),
                ),
                const Padding(
                  padding: EdgeInsets.symmetric(horizontal: AppSpacing.sm),
                  child: Icon(Icons.arrow_forward, color: AppColors.inkFaint),
                ),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.end,
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Text('WITH THIS DEAL', style: AppText.micro),
                      const SizedBox(height: 4),
                      MetricValue(
                        value: mode.formatOption(option),
                        unit: mode.unit,
                        size: 20,
                        color: AppColors.green,
                      ),
                      if (option.price != null) ...[
                        const SizedBox(height: 2),
                        Text(
                          '\$${option.price!.toStringAsFixed(2)}',
                          style: AppText.caption,
                        ),
                      ],
                    ],
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: AppSpacing.md),
        ] else
          Padding(
            padding: const EdgeInsets.only(bottom: AppSpacing.md),
            child: Text(
              'Not enough data yet to compare ${item.title}\'s normal value '
              '— its nutrition or national price is not on file.',
              style: AppText.caption,
            ),
          ),
        if (item.brandSlug.isNotEmpty)
          PillButton(
            label: 'See ${item.title} on its own',
            variant: PillVariant.secondary,
            onPressed: () => Navigator.push(
              context,
              MaterialPageRoute<void>(
                settings: RouteSettings(name: brandPath(item.brandSlug)),
                builder: (_) => BrandScreen(
                  brandSlug: item.brandSlug,
                  brandName: item.brandName,
                  accessToken: widget.accessToken,
                  apiService: _apiService,
                ),
              ),
            ),
          ),
      ],
    );
  }

  Widget _evaluatedOptions(DealDetailResult detail) {
    return Container(
      decoration: const BoxDecoration(
        color: AppColors.surface,
        borderRadius: AppRadius.cardBorder,
      ),
      padding: const EdgeInsets.symmetric(vertical: AppSpacing.lg),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        mainAxisSize: MainAxisSize.min,
        children: [
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: AppSpacing.lg),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('EVALUATED OPTIONS', style: AppText.micro),
                const SizedBox(height: AppSpacing.xs),
                Text(
                  'The menu combinations we scored, so you can see where the protein and value came from.',
                  style: AppText.caption,
                ),
              ],
            ),
          ),
          const SizedBox(height: AppSpacing.md),
          for (var i = 0; i < detail.options.length; i++) ...[
            if (i > 0)
              const Divider(indent: AppSpacing.lg, endIndent: AppSpacing.lg),
            _optionTile(detail.options[i]),
          ],
        ],
      ),
    );
  }

  Widget _actions(DealDetailResult detail) {
    return Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        PillButton(
          label: _primaryClaimLabel(detail),
          icon: Icons.check_circle_outline,
          loading: _isActionLoading,
          onPressed: () => _claimDeal(detail),
        ),
        if (!_isCouponImageDeal(detail)) ...[
          const SizedBox(height: AppSpacing.md),
          Row(
            children: [
              Expanded(
                child: PillButton(
                  label: 'DoorDash',
                  icon: Icons.delivery_dining_outlined,
                  variant: PillVariant.tertiary,
                  onPressed: () =>
                      _openProvider(context, 'doordash', 'DoorDash', detail),
                ),
              ),
              const SizedBox(width: AppSpacing.md),
              Expanded(
                child: PillButton(
                  label: 'Uber Eats',
                  icon: Icons.delivery_dining_outlined,
                  variant: PillVariant.tertiary,
                  onPressed: () =>
                      _openProvider(context, 'ubereats', 'Uber Eats', detail),
                ),
              ),
            ],
          ),
        ],
        const SizedBox(height: AppSpacing.md),
        PillButton(
          label: 'Share to a friend',
          icon: Icons.person_add_alt,
          variant: PillVariant.secondary,
          onPressed: _isActionLoading ? null : _shareDealViaMessages,
        ),
        const SizedBox(height: AppSpacing.sm),
        Text(
          _primaryClaimSubtitle(detail),
          style: AppText.caption,
          textAlign: TextAlign.center,
        ),
      ],
    );
  }

  Widget _couponCard(DealDetailResult detail, String? couponCode) {
    return Container(
      padding: const EdgeInsets.all(AppSpacing.lg),
      decoration: BoxDecoration(
        color: const Color(0xFFFFF7ED),
        borderRadius: AppRadius.blockBorder,
        border: Border.all(color: const Color(0xFFFED7AA)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        mainAxisSize: MainAxisSize.min,
        children: [
          Text(
            couponCode == null
                ? 'Open the official coupon page first'
                : 'Open coupon page for $couponCode',
            style: AppText.bodyStrong,
          ),
          const SizedBox(height: AppSpacing.xs),
          Text(
            'This redemption depends on the official coupon surface, so we take you there before you claim it here.',
            style: AppText.caption,
          ),
          const SizedBox(height: AppSpacing.md),
          PillButton(
            label: 'Open coupon page',
            icon: Icons.local_offer_outlined,
            variant: PillVariant.tertiary,
            onPressed: () => _openCouponPage(detail),
          ),
        ],
      ),
    );
  }
}
