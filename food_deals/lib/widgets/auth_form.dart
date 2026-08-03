import 'package:flutter/material.dart';

import '../theme/tokens.dart';
import 'responsive.dart';

/// The page a login or signup form sits on.
///
/// Phone: a plain white page, form near the top. Desktop: the same form
/// centred in a card on the lilac background, which is what [FormCard] already
/// builds. Both screens used to carry their own copy of the peach circles the
/// old landing page had; the redesign drops them, so the layout lives here
/// once instead of twice.
class AuthScaffold extends StatelessWidget {
  const AuthScaffold({required this.children, super.key});

  final List<Widget> children;

  @override
  Widget build(BuildContext context) {
    final wide = isWideLayout(context);

    return Scaffold(
      backgroundColor: wide ? AppColors.lilac : AppColors.surface,
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.symmetric(
              horizontal: AppSpacing.xl,
              vertical: AppSpacing.xxl,
            ),
            child: FormCard(
              child: Padding(
                padding: EdgeInsets.symmetric(vertical: wide ? 20 : 0),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  mainAxisSize: MainAxisSize.min,
                  children: children,
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}

/// Title and one line of orientation, at the top of an auth form.
class AuthHeading extends StatelessWidget {
  const AuthHeading({required this.title, required this.subtitle, super.key});

  final String title;
  final String subtitle;

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      mainAxisSize: MainAxisSize.min,
      children: [
        Text(title, style: AppText.heading),
        const SizedBox(height: AppSpacing.xs),
        Text(
          subtitle,
          style: AppText.body.copyWith(color: AppColors.inkSecondary),
        ),
      ],
    );
  }
}

/// A hairline with a label in the middle — "or continue with".
class LabelledDivider extends StatelessWidget {
  const LabelledDivider({required this.label, super.key});

  final String label;

  @override
  Widget build(BuildContext context) {
    return Row(
      children: [
        const Expanded(child: Divider(color: AppColors.hairline)),
        Padding(
          padding: const EdgeInsets.symmetric(horizontal: AppSpacing.md),
          child: Text(label, style: AppText.micro.copyWith(letterSpacing: 0.4)),
        ),
        const Expanded(child: Divider(color: AppColors.hairline)),
      ],
    );
  }
}

/// Outlined button carrying an identity provider's mark and name.
class SocialButton extends StatelessWidget {
  const SocialButton({
    required this.label,
    required this.asset,
    this.onPressed,
    super.key,
  });

  final String label;
  final String asset;
  final VoidCallback? onPressed;

  @override
  Widget build(BuildContext context) {
    return Expanded(
      child: OutlinedButton(
        onPressed: onPressed,
        style: OutlinedButton.styleFrom(
          backgroundColor: AppColors.surface,
          foregroundColor: AppColors.ink,
          minimumSize: const Size(0, 48),
          side: const BorderSide(color: AppColors.hairline),
          shape: const RoundedRectangleBorder(
            borderRadius: AppRadius.blockBorder,
          ),
        ),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Image.asset(asset, height: 18, width: 18, fit: BoxFit.contain),
            const SizedBox(width: AppSpacing.sm),
            Text(
              label,
              style: AppText.bodyStrong.copyWith(fontWeight: FontWeight.w600),
            ),
          ],
        ),
      ),
    );
  }
}

/// "New here? Create account" — the line that swaps between the two forms.
class AuthSwitchLine extends StatelessWidget {
  const AuthSwitchLine({
    required this.prompt,
    required this.actionLabel,
    required this.onPressed,
    super.key,
  });

  final String prompt;
  final String actionLabel;
  final VoidCallback onPressed;

  @override
  Widget build(BuildContext context) {
    return Row(
      mainAxisAlignment: MainAxisAlignment.center,
      children: [
        Text(
          prompt,
          style: AppText.body.copyWith(color: AppColors.inkSecondary),
        ),
        TextButton(
          onPressed: onPressed,
          style: TextButton.styleFrom(
            padding: const EdgeInsets.symmetric(horizontal: AppSpacing.sm),
            minimumSize: Size.zero,
            tapTargetSize: MaterialTapTargetSize.shrinkWrap,
          ),
          child: Text(
            actionLabel,
            style: AppText.body.copyWith(
              color: AppColors.coral,
              fontWeight: FontWeight.w700,
            ),
          ),
        ),
      ],
    );
  }
}
