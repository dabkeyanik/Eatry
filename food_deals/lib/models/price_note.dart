/// The few words shown next to a menu price, matching the site: most prices
/// are typical US prices (Drive Thru Index, or a national price survey), not
/// a specific store's, and each carries the month it was last checked.
///
/// `priceNote(estimated: true, observedAt: DateTime(2026, 12, 28))` →
/// `typical price · Dec 2026`. Null when there is nothing worth saying.
String? priceNote({required bool estimated, DateTime? observedAt}) {
  final month = observedAt == null ? null : monthLabel(observedAt);
  if (estimated && month != null) return 'typical price · $month';
  if (estimated) return 'typical price';
  return month;
}

const _months = [
  'Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun',
  'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec',
];

/// `Dec 2026`, the same label the site's generator prints (`_month_label`).
/// Uses the date as stored (UTC from the database), so a price checked late
/// on the last day of a month doesn't slip into the next one by time zone.
String monthLabel(DateTime when) {
  final utc = when.toUtc();
  return '${_months[utc.month - 1]} ${utc.year}';
}
