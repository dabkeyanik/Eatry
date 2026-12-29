import 'package:flutter/material.dart';

import '../models/price_note.dart';
import '../models/rank_mode.dart';
import '../services/api_service.dart';
import '../theme/tokens.dart';
import 'deal_card.dart' show MetricValue;

/// A ranked menu item (Phase 2.2) — the home screen's default card.
///
/// Layout mirrors [DealCard]: rank on the left, the metric value on the
/// right. The difference is what a deal is here: a chip an item happens to
/// carry when one is currently active, not the reason the card exists.
class ItemCard extends StatelessWidget {
  const ItemCard({
    required this.item,
    required this.rank,
    required this.mode,
    this.onTap,
    this.compact = false,
    super.key,
  });

  final ItemSummary item;

  /// 1-based position in the ranked list. Drives the numeral's colour.
  final int rank;
  final RankMode mode;
  final VoidCallback? onTap;

  /// Drops the deal chip and macro chips, for a denser list.
  final bool compact;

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
              SizedBox(
                width: 44,
                child: Text(
                  '#$rank',
                  textAlign: TextAlign.center,
                  style: AppText.metric(
                    26,
                    color: AppColors.forRank(rank),
                    weight: 800,
                  ),
                ),
              ),
              const SizedBox(width: AppSpacing.md),
              Expanded(child: _body()),
              const SizedBox(width: AppSpacing.sm),
              MetricValue(value: mode.formatItem(item), unit: mode.unit),
            ],
          ),
        ),
      ),
    );
  }

  Widget _body() {
    return Column(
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
                  Text(
                    item.brandName.toUpperCase(),
                    style: AppText.micro,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                  ),
                  const SizedBox(height: 2),
                  Text(
                    item.title,
                    style: AppText.bodyStrong,
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                  ),
                ],
              ),
            ),
            if (item.deal != null && !compact) ...[
              const SizedBox(width: AppSpacing.sm),
              _dealChip(),
            ],
          ],
        ),
        const SizedBox(height: 6),
        _priceRow(),
        if (item.nearestLocation != null) ...[
          const SizedBox(height: 4),
          _distanceRow(item.nearestLocation!),
        ],
        if (!compact && (item.proteinG != null || item.calories != null)) ...[
          const SizedBox(height: 6),
          _macroChips(),
        ],
      ],
    );
  }

  /// Availability, not a checked-nearby price — see
  /// [ItemNearestLocation]'s doc comment. Every price on this card is still
  /// the same typical US price whether or not this row is showing.
  Widget _distanceRow(ItemNearestLocation location) {
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        const Icon(
          Icons.location_on_outlined,
          size: 12,
          color: AppColors.inkTertiary,
        ),
        const SizedBox(width: 4),
        Flexible(
          child: Text(
            '${location.label} · ${location.name}',
            style: AppText.caption.copyWith(color: AppColors.inkTertiary),
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
          ),
        ),
      ],
    );
  }

  Widget _dealChip() {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
      decoration: BoxDecoration(
        color: AppColors.coral.withValues(alpha: 0.12),
        borderRadius: AppRadius.pill,
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          const Icon(
            Icons.local_offer_outlined,
            size: 10,
            color: AppColors.coral,
          ),
          const SizedBox(width: 4),
          Text(
            'Deal',
            style: AppText.micro.copyWith(
              color: AppColors.coral,
              letterSpacing: 0,
              fontWeight: FontWeight.w700,
            ),
          ),
        ],
      ),
    );
  }

  Widget _priceRow() {
    return Wrap(
      crossAxisAlignment: WrapCrossAlignment.center,
      spacing: AppSpacing.sm,
      children: [
        Text(
          '\$${item.price.toStringAsFixed(2)}',
          style: AppText.bodyStrong.copyWith(fontWeight: FontWeight.w700),
        ),
        // Prices are typical US prices (Drive Thru Index, or a national
        // price survey), not a specific store's -- this says so, with the
        // month the price was checked, as the site does.
        if (priceNote(
              estimated: item.priceIsEstimated,
              observedAt: item.priceObservedAt,
            ) case final note?)
          Text(
            note,
            style: AppText.caption.copyWith(color: AppColors.inkFaint),
          ),
      ],
    );
  }

  Widget _macroChips() {
    final protein = item.proteinG;
    final calories = item.calories;

    return Wrap(
      crossAxisAlignment: WrapCrossAlignment.center,
      spacing: AppSpacing.sm,
      runSpacing: 4,
      children: [
        if (protein != null) _macroChip('${protein.round()}g protein'),
        if (calories != null) _macroChip('${calories.round()} kcal'),
        // Third-party-sourced, not the chain's own disclosure — see
        // ApiService's `nutritionIsEstimated` doc comment. Same treatment
        // `item.priceIsEstimated` already gets next to the price: labeled,
        // not hidden.
        if (item.nutritionIsEstimated)
          Text(
            'nutrition estimated',
            style: AppText.caption.copyWith(color: AppColors.inkFaint),
          ),
      ],
    );
  }

  Widget _macroChip(String label) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
      decoration: const BoxDecoration(
        color: AppColors.lilac,
        borderRadius: AppRadius.pill,
      ),
      child: Text(
        label,
        style: AppText.caption.copyWith(fontWeight: FontWeight.w500),
      ),
    );
  }
}
