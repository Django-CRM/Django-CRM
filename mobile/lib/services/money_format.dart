/// A shortened amount with a K or M suffix.
///
/// The unit is picked after rounding to whole thousands, so 999,600 reads as
/// 1.0M instead of 1000K. Amounts from 1,000 up to 9,950 keep one decimal
/// (1.2K). From 9,950 the K figure is whole, so 9,999 reads 10K and never
/// 10.0K. [symbol] is placed before the number.
String formatCompactMoney(double value, {String symbol = ''}) {
  final absolute = value.abs();
  if (absolute >= 999500) {
    return '$symbol${(value / 1000000).toStringAsFixed(1)}M';
  }
  if (absolute >= 1000) {
    final decimals = absolute < 9950 ? 1 : 0;
    return '$symbol${(value / 1000).toStringAsFixed(decimals)}K';
  }
  return '$symbol${value.toStringAsFixed(0)}';
}
