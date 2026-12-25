/// A shortened amount with a K or M suffix.
///
/// The unit is picked after rounding to whole thousands, so 999,600 reads as
/// 1.0M instead of 1000K. [symbol] is placed before the number, and
/// [kDecimals] keeps the lead views' one decimal under 10,000 without changing
/// the K/M boundary.
String formatCompactMoney(
  double value, {
  String symbol = '',
  int kDecimals = 0,
}) {
  final absolute = value.abs();
  if (absolute >= 999500) {
    return '$symbol${(value / 1000000).toStringAsFixed(1)}M';
  }
  if (absolute >= 1000) {
    return '$symbol${(value / 1000).toStringAsFixed(kDecimals)}K';
  }
  return '$symbol${value.toStringAsFixed(0)}';
}
