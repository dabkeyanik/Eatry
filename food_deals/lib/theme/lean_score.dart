/// Lower bound of the lean-score scale, in grams of protein per calorie.
///
/// 0.01 g/kcal is where the desserts and the fries sit: a Baked Apple Pie is
/// 0.0087, Value Fries 0.0091, a Chocolate Chip Cookie 0.0118. Nothing at or
/// below this reads as a lean choice, and five of 97 confirmed items score 0.
const double kLeanScoreFloor = 0.01;

/// Upper bound. 0.08 g/kcal is a little above the leanest thing anyone can
/// currently order: McCrispy Strips at 0.0775, then the Sourdough Grilled
/// Chicken Club at 0.0660. Nothing hits 100 today, which is the point — a
/// perfect score should be something to find, not the default for the top row.
const double kLeanScoreCeiling = 0.08;

/// Converts protein-per-calorie into the 0–100 "Lean score" the redesign shows.
///
/// ## Where these bounds come from — re-derived 2026-08-04
///
/// The previous scale ran 0.02 → 0.10 and was picked against deal data that
/// turned out to be per 100 g (roadmap §1.4), so it was calibrated on a
/// quantity roughly 2.3× off. Measured against the 97 confirmed, per-serving,
/// ranking-eligible items now in the database, it behaved like this:
///
///     percentile   protein/kcal   old score   new score
///     p10             0.0139           0           6
///     p25             0.0245           6          21
///     p50             0.0383          23          40
///     p75             0.0480          35          54
///     p90             0.0561          45          66
///     best            0.0775          72          96
///
/// Sixteen percent of the menu scored exactly 0, the median item scored 23,
/// and **no item on any menu could score above 72** — the top of the scale was
/// unreachable, so the number read as a verdict on fast food rather than a
/// comparison between two things you might actually order. 0.01 → 0.08 spends
/// the whole range on the items that exist: median 40, best 96, and the five
/// items that floor at 0 are desserts and fries.
///
/// Still a **fixed** scale rather than one normalised against whatever is on
/// screen: an item must score the same in the ranked list, on its detail page,
/// and tomorrow. A relative scale would make the same burger read 100 in one
/// list and 60 in another.
///
/// The ceiling has headroom for three brands, not for every brand. A chain
/// selling plain grilled chicken clears it outright — Chick-fil-A's grilled
/// nuggets are near 0.19 g/kcal — and would clamp at 100. That is the right
/// reading (nothing in fast food is leaner) and it does not disturb the order,
/// because `get_top_items` and `get_top_deals` both sort on raw
/// protein-per-calorie server-side and this function only formats. Re-check
/// the ceiling anyway when a grilled-chicken brand passes the harness.
///
/// Returns null when the input is missing, so callers can hide the score rather
/// than render a misleading zero.
///
/// Lives here, apart from the API layer, so deals and menu items score
/// identically — `get_top_items` deliberately returns raw protein-per-calorie
/// rather than a second copy of this arithmetic in SQL.
int? leanScore(double? proteinPerCalorie) {
  if (proteinPerCalorie == null || proteinPerCalorie <= 0) {
    return null;
  }

  const span = kLeanScoreCeiling - kLeanScoreFloor;
  final normalised = (proteinPerCalorie - kLeanScoreFloor) / span;
  return (normalised * 100).clamp(0, 100).round();
}
