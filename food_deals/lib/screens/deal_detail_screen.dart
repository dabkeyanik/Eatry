import 'package:flutter/material.dart';
import 'package:food_deals/constants.dart';
import 'package:food_deals/routing.dart';
import 'package:food_deals/services/api_service.dart';
import 'package:food_deals/services/delivery_app_linker.dart';
import 'package:food_deals/widgets/responsive.dart';
import 'package:url_launcher/url_launcher.dart';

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

  Widget _badge(String text) {
    return Chip(
      label: Text(text, style: body.copyWith(color: Colors.black87)),
      backgroundColor: const Color(0xFFECECEC),
    );
  }

  Widget _stat(String label, String value) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(label, style: body.copyWith(color: Colors.black54)),
        const SizedBox(height: 3),
        Text(value, style: h2.copyWith(fontSize: 18, color: Colors.black87)),
      ],
    );
  }

  Widget _summaryPill({
    required IconData icon,
    required String label,
    required String value,
    required Color tint,
  }) {
    return Expanded(
      child: Container(
        padding: const EdgeInsets.all(12),
        decoration: BoxDecoration(
          color: tint.withValues(alpha: 0.10),
          borderRadius: BorderRadius.circular(16),
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Icon(icon, color: tint, size: 16),
                const SizedBox(width: 6),
                Expanded(
                  child: Text(
                    label,
                    style: body.copyWith(
                      color: Colors.black54,
                      fontSize: 12,
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 8),
            Text(
              value,
              style: h2.copyWith(fontSize: 18, color: Colors.black87),
            ),
          ],
        ),
      ),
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
    return Container(
      margin: const EdgeInsets.only(bottom: 10),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: white,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: textfieldColor),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            option.optionLabel ?? 'Option #${option.overallRank}',
            style: body.copyWith(fontWeight: FontWeight.w700, fontSize: 15),
          ),
          const SizedBox(height: 4),
          Text(
            'Out of pocket: ${option.price != null ? '\$${option.price!.toStringAsFixed(2)}' : '--'}'
            ' • Protein/\$: ${option.proteinPerDollar?.toStringAsFixed(2) ?? '--'}'
            ' • Lean protein: ${option.proteinPerCalorie?.toStringAsFixed(3) ?? '--'}',
            style: body,
          ),
          const SizedBox(height: 8),
          ...option.items.map(
            (item) => Padding(
              padding: const EdgeInsets.only(bottom: 4),
              child: Text(
                '${item.quantity}x ${item.name}'
                '${item.proteinG != null ? ' • ${item.proteinG!.toStringAsFixed(0)}g protein' : ''}',
                style: body.copyWith(color: Colors.black87),
              ),
            ),
          ),
        ],
      ),
    );
  }

  Widget _providerOpenTile({
    required BuildContext context,
    required String provider,
    required String title,
    required DealDetailResult detail,
  }) {
    return Container(
      margin: const EdgeInsets.only(bottom: 10),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: white,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: textfieldColor),
      ),
      child: Row(
        children: [
          Expanded(
            child: Text(
              title,
              style: body.copyWith(fontWeight: FontWeight.w700, fontSize: 15),
            ),
          ),
          TextButton(
            onPressed: () => _openProvider(context, provider, title, detail),
            child: const Text('Go to Deal'),
          ),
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
    return PhoneColumn(
      child: Scaffold(
        appBar: AppBar(
          title: const Text('Deal Details'),
          backgroundColor: primary,
          foregroundColor: white,
        ),
        body: FutureBuilder<DealDetailResult>(
          future: _detailFuture,
          builder: (context, snapshot) {
            if (snapshot.connectionState == ConnectionState.waiting) {
              return const Center(
                child: CircularProgressIndicator(color: primary),
              );
            }

            if (snapshot.hasError) {
              return Padding(
                padding: const EdgeInsets.all(24),
                child: Center(
                  child: Text(
                    snapshot.error.toString().replaceFirst('Exception: ', ''),
                    style: body.copyWith(color: Colors.red),
                    textAlign: TextAlign.center,
                  ),
                ),
              );
            }

            final detail = snapshot.data;
            if (detail == null) {
              return Center(
                child: Text(
                  'No detail available for this deal yet.',
                  style: body.copyWith(color: Colors.black54),
                ),
              );
            }

            final topOption = detail.options.isNotEmpty
                ? detail.options.first
                : null;
            final couponCode =
                detail.couponLinks?.code?.trim().isNotEmpty == true
                ? detail.couponLinks!.code!.trim()
                : _couponCode(detail);
            final couponLandingUri = _couponLandingUri(detail);
            final calories = topOption?.calories != null
                ? topOption!.calories!.toStringAsFixed(0)
                : '--';
            final protein = topOption?.proteinG != null
                ? '${topOption!.proteinG!.toStringAsFixed(0)}g'
                : '--';
            final proteinPerDollar = topOption?.proteinPerDollar != null
                ? topOption!.proteinPerDollar!.toStringAsFixed(2)
                : '--';
            final leanProtein = topOption?.proteinPerCalorie != null
                ? topOption!.proteinPerCalorie!.toStringAsFixed(3)
                : '--';
            final effectivePrice = topOption?.price ?? widget.deal.price;
            final regularPrice =
                topOption?.regularPrice ?? widget.deal.regularPrice;
            final double? savingsValue =
                (regularPrice != null ? regularPrice - effectivePrice : null) ??
                widget.deal.savings;
            final savingsText = (savingsValue != null && savingsValue > 0)
                ? '\$${savingsValue.toStringAsFixed(2)} off'
                : 'Priced at ${effectivePrice.toStringAsFixed(2)}';
            final shouldArchive = _isOneTimeDeal(detail);

            return ListView(
              padding: const EdgeInsets.all(16),
              children: [
                Text(
                  detail.brandName,
                  style: h2.copyWith(fontSize: 30, color: Colors.black87),
                ),
                const SizedBox(height: 8),
                Text(
                  detail.title,
                  style: h2.copyWith(fontSize: 22, color: Colors.black87),
                ),
                const SizedBox(height: 8),
                Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: [
                    _badge(detail.dealType.replaceAll('_', ' ')),
                    if (detail.requiresApp) _badge('App required'),
                    if (detail.requiresLoyalty) _badge('Rewards'),
                    if (_isCouponImageDeal(detail)) _badge('Coupon required'),
                    if (detail.minPurchaseAmount != null)
                      _badge(
                        'Min \$${detail.minPurchaseAmount!.toStringAsFixed(0)}',
                      ),
                  ],
                ),
                if (detail.summary != null &&
                    detail.summary!.trim().isNotEmpty) ...[
                  const SizedBox(height: 14),
                  Text(
                    detail.summary!,
                    style: body.copyWith(fontSize: 16, color: Colors.black54),
                  ),
                ],
                const SizedBox(height: 16),
                Container(
                  padding: const EdgeInsets.all(16),
                  decoration: BoxDecoration(
                    color: const Color(0xFFF7F7F7),
                    borderRadius: BorderRadius.circular(18),
                    border: Border.all(color: const Color(0xFFE1E1E1)),
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        '\$${effectivePrice.toStringAsFixed(2)}',
                        style: h2.copyWith(fontSize: 30),
                      ),
                      if (regularPrice != null)
                        Text(
                          '\$${regularPrice.toStringAsFixed(2)} regular',
                          style: body.copyWith(
                            color: Colors.black45,
                            decoration: TextDecoration.lineThrough,
                          ),
                        ),
                      const SizedBox(height: 10),
                      Row(
                        children: [
                          Expanded(child: _stat('Calories', calories)),
                          Expanded(child: _stat('Protein', protein)),
                        ],
                      ),
                      const SizedBox(height: 12),
                      Row(
                        children: [
                          Expanded(
                            child: _stat(r'Protein/$', proteinPerDollar),
                          ),
                          Expanded(child: _stat('Lean protein', leanProtein)),
                        ],
                      ),
                      const SizedBox(height: 14),
                      Row(
                        children: [
                          _summaryPill(
                            icon: Icons.savings_outlined,
                            label: 'Value snapshot',
                            value: savingsText,
                            tint: primary,
                          ),
                          const SizedBox(width: 10),
                          _summaryPill(
                            icon: Icons.restaurant_menu_outlined,
                            label: 'Best option',
                            value: topOption?.optionLabel ?? 'Top ranked combo',
                            tint: const Color(0xFF16A34A),
                          ),
                        ],
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 18),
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
                    const SizedBox(height: 12),
                    _actionHintRow(
                      icon: _shareEatsEnabled
                          ? Icons.people_alt_outlined
                          : Icons.lock_outline,
                      title: _shareEatsEnabled
                          ? 'Friends can see claimed meals'
                          : 'Claims stay private',
                      subtitle: _shareEatsEnabled
                          ? 'Your current settings allow claimed meals to appear in the social feed.'
                          : 'Meal sharing is off in Settings right now.',
                    ),
                    if (shouldArchive) ...[
                      const SizedBox(height: 12),
                      _actionHintRow(
                        icon: Icons.archive_outlined,
                        title: 'Auto-archives after claim',
                        subtitle:
                            'This looks like a one-time or first-use offer, so we will hide it after you claim it.',
                      ),
                    ],
                    if (_isCouponImageDeal(detail)) ...[
                      const SizedBox(height: 12),
                      _actionHintRow(
                        icon: Icons.local_offer_outlined,
                        title: couponCode == null
                            ? 'Coupon page required'
                            : 'Coupon $couponCode required',
                        subtitle:
                            'Open the official coupon page before heading out so you can show the offer at checkout.',
                      ),
                    ],
                  ],
                ),
                const SizedBox(height: 18),
                Row(
                  children: [
                    Expanded(
                      child: OutlinedButton.icon(
                        onPressed: _isActionLoading ? null : _toggleSaved,
                        icon: Icon(
                          _isSaved ? Icons.bookmark : Icons.bookmark_border,
                        ),
                        label: Text(
                          _isSaved ? 'Saved for later' : 'Save for later',
                        ),
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: OutlinedButton.icon(
                        onPressed: _isActionLoading
                            ? null
                            : _shareDealViaMessages,
                        icon: const Icon(Icons.sms_outlined),
                        label: const Text('Share link'),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 10),
                SizedBox(
                  width: double.infinity,
                  child: ElevatedButton.icon(
                    onPressed: _isActionLoading
                        ? null
                        : () => _claimDeal(detail),
                    style: ElevatedButton.styleFrom(
                      backgroundColor: primary,
                      foregroundColor: white,
                      padding: const EdgeInsets.symmetric(vertical: 14),
                    ),
                    icon: const Icon(Icons.check_circle_outline),
                    label: Text(_primaryClaimLabel(detail)),
                  ),
                ),
                const SizedBox(height: 8),
                Text(
                  _primaryClaimSubtitle(detail),
                  style: body.copyWith(color: Colors.black54),
                ),
                if (couponLandingUri != null) ...[
                  const SizedBox(height: 14),
                  Container(
                    padding: const EdgeInsets.all(14),
                    decoration: BoxDecoration(
                      color: const Color(0xFFFFF7ED),
                      borderRadius: BorderRadius.circular(16),
                      border: Border.all(color: const Color(0xFFFED7AA)),
                    ),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          couponCode == null
                              ? 'Open the official coupon page first'
                              : 'Open coupon page for $couponCode',
                          style: body.copyWith(
                            fontWeight: FontWeight.w700,
                            color: Colors.black87,
                          ),
                        ),
                        const SizedBox(height: 6),
                        Text(
                          'This redemption depends on the official coupon surface, so we take you there directly before you claim it here.',
                          style: body.copyWith(color: Colors.black54),
                        ),
                        const SizedBox(height: 10),
                        SizedBox(
                          width: double.infinity,
                          child: OutlinedButton.icon(
                            onPressed: () => _openCouponPage(detail),
                            icon: const Icon(Icons.local_offer_outlined),
                            label: Text(
                              couponCode == null
                                  ? 'Open coupon page'
                                  : 'Open coupon page for $couponCode',
                            ),
                          ),
                        ),
                      ],
                    ),
                  ),
                ],
                const SizedBox(height: 18),
                if (!_isCouponImageDeal(detail)) ...[
                  _sectionCard(
                    title: 'Redeem this deal',
                    subtitle:
                        'Open the most likely ordering app for this restaurant. If the app is missing, we fall back to web automatically.',
                    children: [
                      _providerOpenTile(
                        context: context,
                        provider: 'ubereats',
                        title: 'Uber Eats',
                        detail: detail,
                      ),
                      _providerOpenTile(
                        context: context,
                        provider: 'doordash',
                        title: 'DoorDash',
                        detail: detail,
                      ),
                    ],
                  ),
                ],
                const SizedBox(height: 18),
                Text(
                  'Evaluated options',
                  style: body.copyWith(
                    fontWeight: FontWeight.w700,
                    fontSize: 15,
                  ),
                ),
                const SizedBox(height: 4),
                Text(
                  'These are the menu combinations we scored for this deal so you can see where the protein and value came from.',
                  style: body.copyWith(color: Colors.black54),
                ),
                const SizedBox(height: 10),
                ...detail.options.map(_optionTile),
              ],
            );
          },
        ),
      ),
    );
  }
}
