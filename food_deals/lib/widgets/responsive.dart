import 'package:flutter/material.dart';

/// Viewport width at or above which the desktop layouts take over.
const double kWideBreakpoint = 900;

/// Widest a phone-shaped screen is allowed to get.
const double kPhoneMaxWidth = 520;

/// Backdrop painted beside constrained content on large screens.
const Color kPageBackdrop = Color(0xFFF2F2F2);

/// Whether this viewport should use the desktop layout.
bool isWideLayout(BuildContext context) =>
    MediaQuery.of(context).size.width >= kWideBreakpoint;

/// Centres a phone-shaped screen in a fixed-width column on large screens.
///
/// Used for the screens that are genuinely phone UI — ranked lists, the deal
/// detail, the tabbed home — where stretching rows across a monitor makes them
/// unreadable rather than better.
///
/// The [MediaQuery] override matters as much as the width. Screens size
/// themselves off `MediaQuery.size.width`, so without it they would lay out for
/// the full window while being painted into a narrow column, and overflow.
class PhoneColumn extends StatelessWidget {
  const PhoneColumn({required this.child, super.key});

  final Widget child;

  @override
  Widget build(BuildContext context) {
    final media = MediaQuery.of(context);
    if (media.size.width <= kPhoneMaxWidth) {
      return child;
    }

    return ColoredBox(
      color: kPageBackdrop,
      child: Center(
        child: ClipRect(
          child: SizedBox(
            width: kPhoneMaxWidth,
            child: MediaQuery(
              data: media.copyWith(
                size: Size(kPhoneMaxWidth, media.size.height),
              ),
              child: child,
            ),
          ),
        ),
      ),
    );
  }
}

/// Centres a form in a card on large screens, and gets out of the way on
/// phones where the form already fills the width.
class FormCard extends StatelessWidget {
  const FormCard({required this.child, this.maxWidth = 460, super.key});

  final Widget child;
  final double maxWidth;

  @override
  Widget build(BuildContext context) {
    if (!isWideLayout(context)) {
      return child;
    }

    return Center(
      child: ConstrainedBox(
        constraints: BoxConstraints(maxWidth: maxWidth),
        child: Card(
          color: Colors.white,
          elevation: 8,
          shadowColor: Colors.black.withValues(alpha: 0.15),
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(24),
          ),
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 32, vertical: 12),
            child: child,
          ),
        ),
      ),
    );
  }
}
