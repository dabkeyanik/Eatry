import 'package:flutter/material.dart';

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
