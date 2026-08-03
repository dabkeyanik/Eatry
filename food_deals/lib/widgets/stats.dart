import 'package:flutter/material.dart';

import '../theme/lean_score.dart';
import '../theme/tokens.dart';

/// A labelled figure on a tinted block — protein, calories, protein-per-dollar
/// on the deal detail. Sits in a Row, so it expands to share the width.
class StatBlock extends StatelessWidget {
  const StatBlock({
    required this.label,
    required this.value,
    required this.unit,
    this.color = AppColors.coral,
    super.key,
  });

  final String label;
  final String value;
  final String unit;
  final Color color;

  @override
  Widget build(BuildContext context) {
    return Expanded(
      child: Container(
        padding: const EdgeInsets.all(AppSpacing.md),
        decoration: const BoxDecoration(
          color: AppColors.lilac,
          borderRadius: AppRadius.blockBorder,
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(
              label.toUpperCase(),
              style: AppText.micro,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
            ),
            const SizedBox(height: 6),
            FittedBox(
              fit: BoxFit.scaleDown,
              alignment: Alignment.centerLeft,
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.baseline,
                textBaseline: TextBaseline.alphabetic,
                mainAxisSize: MainAxisSize.min,
                children: [
                  Text(value, style: AppText.metric(22, color: color)),
                  const SizedBox(width: 3),
                  Text(unit, style: AppText.micro.copyWith(letterSpacing: 0)),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// The 0–100 lean score with a peach→coral progress track.
///
/// The score is derived, not stored — see [leanScore] for the scale and why it
/// is fixed rather than relative to the current list.
class LeanScoreBar extends StatelessWidget {
  const LeanScoreBar({required this.score, super.key});

  /// 0–100.
  final int score;

  @override
  Widget build(BuildContext context) {
    final clamped = score.clamp(0, 100);

    return Container(
      padding: const EdgeInsets.all(AppSpacing.lg),
      decoration: const BoxDecoration(
        color: AppColors.surface,
        borderRadius: AppRadius.blockBorder,
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        mainAxisSize: MainAxisSize.min,
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Text('LEAN SCORE', style: AppText.micro),
              Text('$clamped/100', style: AppText.metric(18, weight: 700)),
            ],
          ),
          const SizedBox(height: AppSpacing.sm),
          ClipRRect(
            borderRadius: AppRadius.pill,
            child: Stack(
              children: [
                Container(height: 8, color: AppColors.chip),
                LayoutBuilder(
                  builder: (context, constraints) => Container(
                    height: 8,
                    width: constraints.maxWidth * (clamped / 100),
                    decoration: const BoxDecoration(
                      gradient: LinearGradient(
                        colors: [AppColors.peach, AppColors.coral],
                      ),
                    ),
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
