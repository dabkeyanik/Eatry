import 'package:flutter/material.dart';

import '../models/rank_mode.dart';
import '../services/api_service.dart';
import '../theme/tokens.dart';

/// The friction attached to redeeming a deal.
enum DealBadge {
  appRequired('App required', Icons.smartphone),
  couponRequired('Coupon required', Icons.local_activity_outlined),
  loyaltyRequired('Loyalty required', Icons.star_outline);

  const DealBadge(this.label, this.icon);

  final String label;
  final IconData icon;

  /// The badge for [deal], or null when it can just be ordered.
  ///
  /// Only one is shown even when several apply — the card has room for one, and
  /// app-required is the most consequential for the user.
  static DealBadge? of(DealSummary deal) {
    if (deal.requiresApp) return appRequired;
    if (deal.dealType == 'coupon_image') return couponRequired;
    if (deal.requiresLoyalty) return loyaltyRequired;
    return null;
  }
}

/// Outlined pill naming a redemption requirement.
class BadgeChip extends StatelessWidget {
  const BadgeChip({required this.badge, super.key});

  final DealBadge badge;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
      decoration: BoxDecoration(
        borderRadius: AppRadius.pill,
        border: Border.all(color: const Color(0x26000000)),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(badge.icon, size: 10, color: AppColors.inkSecondary),
          const SizedBox(width: 4),
          Text(
            badge.label,
            style: AppText.micro.copyWith(
              color: AppColors.inkSecondary,
              letterSpacing: 0,
            ),
          ),
        ],
      ),
    );
  }
}

/// A metric value with its unit underneath, in mono.
class MetricValue extends StatelessWidget {
  const MetricValue({
    required this.value,
    required this.unit,
    this.size = 24,
    this.color = AppColors.coral,
    this.alignment = CrossAxisAlignment.end,
    super.key,
  });

  final String value;
  final String unit;
  final double size;
  final Color color;
  final CrossAxisAlignment alignment;

  @override
  Widget build(BuildContext context) {
    return Column(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: alignment,
      children: [
        Text(value, style: AppText.metric(size, color: color)),
        const SizedBox(height: 2),
        Text(unit, style: AppText.micro.copyWith(letterSpacing: 0)),
      ],
    );
  }
}

/// A ranked deal.
///
/// The layout is the point of the redesign: rank on the left, the metric value
/// on the right, both in mono at a size that dominates the row. Price and macros
/// are supporting detail. Previously every element read at the same weight and
/// the value score — the reason the product exists — was invisible until you
/// opened the deal.
class DealCard extends StatelessWidget {
  const DealCard({
    required this.deal,
    required this.rank,
    required this.mode,
    this.onTap,
    this.compact = false,
    super.key,
  });

  final DealSummary deal;

  /// 1-based position in the ranked list. Drives the numeral's colour.
  final int rank;
  final RankMode mode;
  final VoidCallback? onTap;

  /// Drops the badge and macro chips, for the map's bottom sheet.
  final bool compact;

  @override
  Widget build(BuildContext context) {
    final badge = DealBadge.of(deal);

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
              Expanded(child: _body(badge)),
              const SizedBox(width: AppSpacing.sm),
              MetricValue(value: mode.format(deal), unit: mode.unit),
            ],
          ),
        ),
      ),
    );
  }

  Widget _body(DealBadge? badge) {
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
                    deal.restaurant.toUpperCase(),
                    style: AppText.micro,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                  ),
                  const SizedBox(height: 2),
                  Text(
                    deal.subtitle,
                    style: AppText.bodyStrong,
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                  ),
                ],
              ),
            ),
            if (badge != null && !compact) ...[
              const SizedBox(width: AppSpacing.sm),
              BadgeChip(badge: badge),
            ],
          ],
        ),
        const SizedBox(height: 6),
        _priceRow(),
        if (!compact && (deal.proteinG != null || deal.calories != null)) ...[
          const SizedBox(height: 6),
          _macroChips(),
        ],
      ],
    );
  }

  Widget _priceRow() {
    final regular = deal.regularPrice;
    final savings = deal.savings;

    return Wrap(
      crossAxisAlignment: WrapCrossAlignment.center,
      spacing: AppSpacing.sm,
      children: [
        Text(
          '\$${deal.price.toStringAsFixed(2)}',
          style: AppText.bodyStrong.copyWith(fontWeight: FontWeight.w700),
        ),
        if (regular != null && regular > deal.price)
          Text(
            '\$${regular.toStringAsFixed(2)}',
            style: AppText.caption.copyWith(
              color: AppColors.inkFaint,
              decoration: TextDecoration.lineThrough,
            ),
          ),
        if (savings != null && savings > 0)
          Text(
            'Save \$${savings.toStringAsFixed(2)}',
            style: AppText.caption.copyWith(
              color: AppColors.green,
              fontWeight: FontWeight.w700,
            ),
          ),
      ],
    );
  }

  Widget _macroChips() {
    final protein = deal.proteinG;
    final calories = deal.calories;

    return Wrap(
      spacing: AppSpacing.sm,
      runSpacing: 4,
      children: [
        if (protein != null) _macroChip('${protein.round()}g protein'),
        if (calories != null) _macroChip('${calories.round()} kcal'),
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
