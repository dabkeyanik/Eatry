import 'package:flutter/material.dart';

/// Viewport width at or above which the desktop layouts take over.
const double kWideBreakpoint = 900;

/// Horizontal page gutter, which grows with the window so a full-bleed page
/// does not run its content into the screen edges.
double pageGutter(double width) {
  if (width < kWideBreakpoint) return 16;
  if (width < 1360) return 32;
  return 48;
}

/// Whether this viewport should use the desktop layout.
bool isWideLayout(BuildContext context) =>
    MediaQuery.of(context).size.width >= kWideBreakpoint;

/// Widest a single column of running text should get before it is hard to read.
///
/// Used to constrain prose and forms *within* a full-width page, rather than to
/// constrain the page itself.
const double kReadableMaxWidth = 720;

/// How many columns a card grid should use at [width].
///
/// Cards stay near phone width so their internal layout keeps working; the
/// window gets filled by adding columns rather than by stretching each card
/// into an unreadable band.
int gridColumnsFor(double width) {
  if (width < kWideBreakpoint) return 1;
  if (width < 1360) return 2;
  if (width < 1800) return 3;
  return 4;
}

/// Lays children out in a responsive grid that fills the width.
///
/// A [Wrap] rather than a GridView so rows size to their tallest card and the
/// whole thing still composes inside a scrolling ListView.
class CardGrid extends StatelessWidget {
  const CardGrid({required this.children, this.spacing = 16, super.key});

  final List<Widget> children;
  final double spacing;

  @override
  Widget build(BuildContext context) {
    if (children.isEmpty) return const SizedBox.shrink();

    return LayoutBuilder(
      builder: (context, constraints) {
        final columns = gridColumnsFor(constraints.maxWidth);
        if (columns == 1) {
          return Column(
            children: [
              for (var i = 0; i < children.length; i++) ...[
                if (i > 0) SizedBox(height: spacing),
                children[i],
              ],
            ],
          );
        }

        final itemWidth =
            (constraints.maxWidth - spacing * (columns - 1)) / columns;

        return Wrap(
          spacing: spacing,
          runSpacing: spacing,
          children: [
            for (final child in children)
              SizedBox(width: itemWidth, child: child),
          ],
        );
      },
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
