import 'package:flutter/material.dart';

import '../models/rank_mode.dart';
import '../routing.dart';
import '../services/api_service.dart';
import '../theme/tokens.dart';
import '../widgets/controls.dart';
import '../widgets/item_card.dart';
import '../widgets/item_detail_sheet.dart';
import '../widgets/responsive.dart';
import '../widgets/states.dart';
import 'deal_detail_screen.dart';

/// "Best value at Taco Bell" — one brand's menu, ranked (Phase 2.4).
///
/// Reuses `get_top_items` with `p_brand_slugs` narrowed to this brand, so the
/// ranking, the `confirmed`/`per_serving` gate and the per-brand numbering
/// (`ItemSummary.brandRank`) are exactly what the Search tab already
/// computes — nothing new on the backend. A brand that has not passed the
/// Phase 1 harness (§6.2) simply returns no items here, the same as it is
/// absent from the Search tab today.
class BrandScreen extends StatefulWidget {
  const BrandScreen({
    required this.brandSlug,
    required this.accessToken,
    this.brandName,
    this.apiService,
    super.key,
  });

  final String brandSlug;
  final String accessToken;

  /// Shown immediately, before the first item confirms it. Falls back to a
  /// title-cased slug (`brandSlug` from a cold link never carries a display
  /// name) so the header is never blank while loading.
  final String? brandName;
  final ApiService? apiService;

  @override
  State<BrandScreen> createState() => _BrandScreenState();
}

class _BrandScreenState extends State<BrandScreen> {
  late final ApiService _apiService = widget.apiService ?? ApiService();

  bool _isLoading = true;
  String? _error;
  List<ItemSummary> _items = [];
  String _metric = 'lean_protein';
  late String _brandName = widget.brandName ?? _titleCase(widget.brandSlug);

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _isLoading = true;
      _error = null;
    });

    try {
      final items = await _apiService.getTopItems(
        accessToken: widget.accessToken,
        food: '',
        metric: _metric,
        topN: 30,
        offset: 0,
        brandSlug: widget.brandSlug,
      );

      if (!mounted) return;
      setState(() {
        _items = items;
        if (items.isNotEmpty) {
          _brandName = items.first.brandName;
        }
        _isLoading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = e.toString().replaceFirst('Exception: ', '');
        _isLoading = false;
      });
    }
  }

  void _setMetric(String metric) {
    if (metric == _metric) return;
    setState(() => _metric = metric);
    _load();
  }

  Future<void> _openItem(ItemSummary item) async {
    final deal = item.toDealSummary();
    if (deal == null) {
      await showItemDetailSheet(
        context,
        item,
        accessToken: widget.accessToken,
        apiService: _apiService,
        currentBrandSlug: widget.brandSlug,
      );
      return;
    }
    await Navigator.push(
      context,
      MaterialPageRoute<void>(
        settings: RouteSettings(name: dealPath(deal.dealId)),
        builder: (_) => DealDetailScreen(
          deal: deal,
          accessToken: widget.accessToken,
          metric: _metric,
          apiService: _apiService,
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final gutter = pageGutter(MediaQuery.of(context).size.width);

    return Scaffold(
      backgroundColor: AppColors.lilac,
      appBar: AppBar(
        title: Text(
          _brandName,
          maxLines: 1,
          overflow: TextOverflow.ellipsis,
        ),
      ),
      body: SafeArea(
        child: ListView(
          padding: EdgeInsets.fromLTRB(
            gutter,
            AppSpacing.lg,
            gutter,
            AppSpacing.xl,
          ),
          children: [
            Text('📍 RANKED MENU', style: AppText.micro),
            const SizedBox(height: 2),
            Text('Best Value at $_brandName', style: AppText.heading),
            const SizedBox(height: AppSpacing.lg),
            Text(
              'RANKING MODE',
              style: AppText.micro.copyWith(color: AppColors.inkSecondary),
            ),
            const SizedBox(height: AppSpacing.sm),
            RankModeSelector(
              selected: RankMode.fromApiMetric(_metric),
              onChanged: (mode) => _setMetric(mode.apiMetric),
            ),
            const SizedBox(height: AppSpacing.lg),
            ..._results(),
          ],
        ),
      ),
    );
  }

  List<Widget> _results() {
    if (_isLoading && _items.isEmpty) {
      return const [
        CardGrid(
          children: [
            SkeletonDealCard(),
            SkeletonDealCard(),
            SkeletonDealCard(),
          ],
        ),
      ];
    }

    if (_error != null && _items.isEmpty) {
      return [ErrorState(message: _error!, onRetry: _load)];
    }

    if (_items.isEmpty) {
      return const [
        EmptyState(
          emoji: '🍔',
          title: 'Nothing ranked yet',
          subtitle:
              'This brand has not been verified against the nutrition '
              'harness yet, so nothing here is shown as correct.',
        ),
      ];
    }

    final mode = RankMode.fromApiMetric(_metric);
    return [
      CardGrid(
        children: [
          for (final item in _items)
            ItemCard(
              item: item,
              rank: item.brandRank,
              mode: mode,
              onTap: () => _openItem(item),
            ),
        ],
      ),
    ];
  }
}

String _titleCase(String slug) => slug
    .split('_')
    .where((word) => word.isNotEmpty)
    .map((word) => word[0].toUpperCase() + word.substring(1))
    .join(' ');
