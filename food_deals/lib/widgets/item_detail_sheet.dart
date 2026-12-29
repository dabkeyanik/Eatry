import 'package:flutter/material.dart';

import '../models/price_note.dart';
import '../routing.dart';
import '../screens/brand_screen.dart';
import '../services/api_service.dart';
import '../theme/tokens.dart';
import 'controls.dart';

/// The lightweight nutrition/price sheet for an item with no active deal
/// right now. There is no standalone item detail screen yet (§2.4/§2.5) —
/// this is the minimum that does not dead-end a tap on such an item.
///
/// Shared by the Search tab and [BrandScreen] so both open the same sheet for
/// the same item, and it carries the one link between the two: "See full
/// menu at {brand}", omitted when the sheet is already opened from that
/// brand's own page.
Future<void> showItemDetailSheet(
  BuildContext context,
  ItemSummary item, {
  required String accessToken,
  ApiService? apiService,
  String? currentBrandSlug,
}) {
  return showModalBottomSheet<void>(
    context: context,
    isScrollControlled: true,
    builder: (sheetContext) => SafeArea(
      child: Padding(
        padding: const EdgeInsets.all(AppSpacing.xl),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(item.brandName.toUpperCase(), style: AppText.micro),
            const SizedBox(height: 4),
            Text(item.title, style: AppText.heading),
            const SizedBox(height: AppSpacing.md),
            Text(
              '\$${item.price.toStringAsFixed(2)}',
              style: AppText.subhead,
            ),
            if (priceNote(
                  estimated: item.priceIsEstimated,
                  observedAt: item.priceObservedAt,
                ) case final note?) ...[
              const SizedBox(height: 2),
              Text(
                item.priceIsEstimated
                    ? '$note, your store may differ'
                    : note,
                style: AppText.caption.copyWith(color: AppColors.inkTertiary),
              ),
            ],
            const SizedBox(height: AppSpacing.lg),
            Wrap(
              spacing: AppSpacing.md,
              runSpacing: AppSpacing.sm,
              children: [
                if (item.calories != null)
                  _itemStatChip('${item.calories!.round()} kcal'),
                if (item.proteinG != null)
                  _itemStatChip('${item.proteinG!.round()}g protein'),
                if (item.carbsG != null)
                  _itemStatChip('${item.carbsG!.round()}g carbs'),
                if (item.fatG != null)
                  _itemStatChip('${item.fatG!.round()}g fat'),
              ],
            ),
            if (item.nutritionSourceName?.isNotEmpty == true) ...[
              const SizedBox(height: AppSpacing.lg),
              Text(
                'Nutrition from ${item.nutritionSourceName}',
                style: AppText.caption,
              ),
            ],
            const SizedBox(height: AppSpacing.lg),
            Text(
              'No active deal for this item right now.',
              style: AppText.caption.copyWith(color: AppColors.inkSecondary),
            ),
            if (item.brandSlug.isNotEmpty &&
                item.brandSlug != currentBrandSlug) ...[
              const SizedBox(height: AppSpacing.lg),
              PillButton(
                label: 'See full menu at ${item.brandName}',
                variant: PillVariant.secondary,
                onPressed: () {
                  Navigator.pop(sheetContext);
                  Navigator.push(
                    context,
                    MaterialPageRoute<void>(
                      settings: RouteSettings(
                        name: brandPath(item.brandSlug),
                      ),
                      builder: (_) => BrandScreen(
                        brandSlug: item.brandSlug,
                        brandName: item.brandName,
                        accessToken: accessToken,
                        apiService: apiService,
                      ),
                    ),
                  );
                },
              ),
            ],
            SizedBox(
              height: MediaQuery.of(sheetContext).padding.bottom +
                  AppSpacing.md,
            ),
          ],
        ),
      ),
    ),
  );
}

Widget _itemStatChip(String label) {
  return Container(
    padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
    decoration: BoxDecoration(
      color: AppColors.lilac,
      borderRadius: AppRadius.pill,
    ),
    child: Text(
      label,
      style: AppText.caption.copyWith(fontWeight: FontWeight.w600),
    ),
  );
}
