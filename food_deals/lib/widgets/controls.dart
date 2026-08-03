import 'package:flutter/material.dart';

import '../models/rank_mode.dart';
import '../theme/tokens.dart';

/// Emphasis levels for [PillButton].
enum PillVariant {
  /// Coral fill. One per screen.
  primary,

  /// Peach fill.
  secondary,

  /// Outlined on white — the delivery buttons.
  tertiary,
}

/// The fully-rounded button used throughout the redesign.
///
/// Shows a spinner in place of the label while [loading], keeping its height so
/// the layout does not jump, and blocks taps while it does.
class PillButton extends StatelessWidget {
  const PillButton({
    required this.label,
    this.onPressed,
    this.variant = PillVariant.primary,
    this.icon,
    this.loading = false,
    this.expand = true,
    super.key,
  });

  final String label;
  final VoidCallback? onPressed;
  final PillVariant variant;
  final IconData? icon;
  final bool loading;

  /// Fill the available width. Off for buttons sitting side by side in a Row.
  final bool expand;

  @override
  Widget build(BuildContext context) {
    final enabled = onPressed != null && !loading;

    final (background, foreground, border) = switch (variant) {
      PillVariant.primary => (AppColors.coral, Colors.white, null),
      PillVariant.secondary => (AppColors.peach, AppColors.ink, null),
      PillVariant.tertiary => (
        AppColors.surface,
        AppColors.ink,
        const BorderSide(color: AppColors.hairline),
      ),
    };

    final child = loading
        ? SizedBox(
            height: 20,
            width: 20,
            child: CircularProgressIndicator(strokeWidth: 2, color: foreground),
          )
        : Row(
            mainAxisSize: MainAxisSize.min,
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              if (icon != null) ...[
                Icon(icon, size: 16),
                const SizedBox(width: AppSpacing.sm),
              ],
              Flexible(
                child: Text(
                  label,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: AppText.bodyStrong.copyWith(
                    color: enabled
                        ? foreground
                        : foreground.withValues(alpha: 0.5),
                    fontWeight: FontWeight.w700,
                  ),
                ),
              ),
            ],
          );

    final button = ElevatedButton(
      onPressed: enabled ? onPressed : null,
      style: ElevatedButton.styleFrom(
        backgroundColor: background,
        foregroundColor: foreground,
        disabledBackgroundColor: background.withValues(alpha: 0.5),
        elevation: 0,
        side: border,
        minimumSize: const Size(0, 52),
        padding: const EdgeInsets.symmetric(horizontal: AppSpacing.lg),
        shape: const RoundedRectangleBorder(borderRadius: AppRadius.pill),
      ),
      child: child,
    );

    return expand ? SizedBox(width: double.infinity, child: button) : button;
  }
}

/// Peach-filled input matching the design's form fields.
///
/// An obscured field gets a reveal toggle for free — the design puts one on the
/// login password, and a password box with no way to check what you typed is
/// the reason people get locked out.
class AppTextField extends StatefulWidget {
  const AppTextField({
    required this.hint,
    this.controller,
    this.icon,
    this.obscureText = false,
    this.keyboardType,
    this.errorText,
    this.onSubmitted,
    super.key,
  });

  final String hint;
  final TextEditingController? controller;
  final IconData? icon;
  final bool obscureText;
  final TextInputType? keyboardType;
  final String? errorText;
  final ValueChanged<String>? onSubmitted;

  @override
  State<AppTextField> createState() => _AppTextFieldState();
}

class _AppTextFieldState extends State<AppTextField> {
  bool _revealed = false;

  @override
  Widget build(BuildContext context) {
    return TextField(
      controller: widget.controller,
      obscureText: widget.obscureText && !_revealed,
      keyboardType: widget.keyboardType,
      onSubmitted: widget.onSubmitted,
      style: AppText.body.copyWith(fontWeight: FontWeight.w500),
      decoration: InputDecoration(
        hintText: widget.hint,
        errorText: widget.errorText,
        prefixIcon: widget.icon == null
            ? null
            : Icon(widget.icon, size: 18, color: AppColors.inkTertiary),
        suffixIcon: widget.obscureText
            ? IconButton(
                onPressed: () => setState(() => _revealed = !_revealed),
                tooltip: _revealed ? 'Hide password' : 'Show password',
                icon: Icon(
                  _revealed
                      ? Icons.visibility_off_outlined
                      : Icons.visibility_outlined,
                  size: 18,
                  color: AppColors.inkTertiary,
                ),
              )
            : null,
      ),
    );
  }
}

/// Pill tabs — coral when selected, neutral chip when not.
///
/// The design's tab control everywhere except the ranking selector, which sits
/// on the coral hero and so needs its own on-accent palette.
class ChipTabs extends StatelessWidget {
  const ChipTabs({
    required this.labels,
    required this.selectedIndex,
    required this.onChanged,
    super.key,
  });

  final List<String> labels;
  final int selectedIndex;
  final ValueChanged<int> onChanged;

  @override
  Widget build(BuildContext context) {
    return Wrap(
      spacing: AppSpacing.sm,
      runSpacing: AppSpacing.sm,
      children: [
        for (var i = 0; i < labels.length; i++)
          _tab(labels[i], i, isSelected: i == selectedIndex),
      ],
    );
  }

  Widget _tab(String label, int index, {required bool isSelected}) {
    return Material(
      color: isSelected ? AppColors.coral : AppColors.chip,
      borderRadius: AppRadius.pill,
      child: InkWell(
        onTap: () => onChanged(index),
        borderRadius: AppRadius.pill,
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
          child: Text(
            label,
            style: AppText.caption.copyWith(
              color: isSelected ? Colors.white : AppColors.ink,
              fontWeight: FontWeight.w700,
            ),
          ),
        ),
      ),
    );
  }
}

/// Segmented chips selecting how deals are ranked.
///
/// [onDark] is for the coral hero card on the search screen, where the chips
/// sit on the accent colour rather than on the page background.
class RankModeSelector extends StatelessWidget {
  const RankModeSelector({
    required this.selected,
    required this.onChanged,
    this.onDark = false,
    super.key,
  });

  final RankMode selected;
  final ValueChanged<RankMode> onChanged;
  final bool onDark;

  @override
  Widget build(BuildContext context) {
    return Wrap(
      spacing: AppSpacing.sm,
      runSpacing: AppSpacing.sm,
      children: [
        for (final mode in RankMode.values)
          _chip(mode, isSelected: mode == selected),
      ],
    );
  }

  Widget _chip(RankMode mode, {required bool isSelected}) {
    final Color background;
    final Color foreground;

    if (onDark) {
      background = isSelected
          ? Colors.white
          : Colors.white.withValues(alpha: 0.2);
      foreground = isSelected ? AppColors.coral : Colors.white;
    } else {
      background = isSelected ? AppColors.coral : AppColors.surface;
      foreground = isSelected ? Colors.white : AppColors.inkSecondary;
    }

    return Material(
      color: background,
      borderRadius: AppRadius.pill,
      child: InkWell(
        onTap: () => onChanged(mode),
        borderRadius: AppRadius.pill,
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
          child: Text(
            mode.label,
            style: AppText.caption.copyWith(
              color: foreground,
              fontWeight: FontWeight.w700,
            ),
          ),
        ),
      ),
    );
  }
}
