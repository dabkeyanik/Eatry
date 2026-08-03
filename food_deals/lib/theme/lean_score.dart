/// Lower bound of the lean-score scale, in grams of protein per calorie.
///
/// 0.02 g/kcal is roughly a fries-and-soda basket — nothing below this reads as
/// a lean choice.
const double kLeanScoreFloor = 0.02;

/// Upper bound. 0.10 g/kcal is about a grilled-chicken-breast-only order, which
/// is close to the practical ceiling for fast food.
const double kLeanScoreCeiling = 0.10;

/// Converts protein-per-calorie into the 0–100 "Lean score" the redesign shows.
///
/// Deliberately a **fixed** scale rather than normalising against whatever
/// deals happen to be on screen: a deal must score the same in the ranked list,
/// on its detail page, and tomorrow. A relative scale would make the same
/// burger read 100 in one list and 60 in another.
///
/// Returns null when the input is missing, so callers can hide the score rather
/// than render a misleading zero.
///
/// Lives here, apart from the API layer, so it can move into `get_top_deals` /
/// `get_deal_detail` later without changing call sites.
int? leanScore(double? proteinPerCalorie) {
  if (proteinPerCalorie == null || proteinPerCalorie <= 0) {
    return null;
  }

  const span = kLeanScoreCeiling - kLeanScoreFloor;
  final normalised = (proteinPerCalorie - kLeanScoreFloor) / span;
  return (normalised * 100).clamp(0, 100).round();
}
