import 'dart:math' as math;

import 'report.dart';

/// What a line chart and a pie chart of a report draw. The web app's
/// `report-charts.ts` follows the same rules.

/// Lines or slices drawn at most. The colors are told apart up to here.
const mostSeries = 5;

/// Beyond ten years, one wrong date would flatten the rest, so gaps close up.
const _longest = 120;

class ReportLine {
  const ReportLine(this.name, this.values);

  final String name;

  /// One per month, null where there is nothing to average.
  final List<double?> values;
}

class ReportLineChart {
  const ReportLineChart({
    required this.months,
    required this.lines,
    required this.more,
    required this.undated,
  });

  /// `YYYY-MM`, the empty ones between the first and the last too.
  final List<String> months;
  final List<ReportLine> lines;

  /// Lines left out because there are more than [mostSeries].
  final int more;

  /// Records with no date, which have no place on the line.
  final int undated;
}

int _index(String month) {
  final [year, number] = month.split('-').map(int.parse).toList();
  return year * 12 + number - 1;
}

String _key(int index) =>
    '${'${index ~/ 12}'.padLeft(4, '0')}-${'${index % 12 + 1}'.padLeft(2, '0')}';

String monthLabel(String month) {
  const names = [
    'Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', //
    'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec',
  ];
  return '${names[_index(month) % 12]} ${month.split('-').first}';
}

double reportValue(ReportRow row) =>
    double.tryParse(row.figure.value ?? '') ?? 0;

/// [rows] are those of one currency.
ReportLineChart lineChartOf(ReportData data, List<ReportRow> rows) {
  final dated = [
    for (final r in rows)
      if (r.firstKey != null) r,
  ];
  final found = {for (final r in dated) r.firstKey!}.toList()..sort();
  var months = found;
  if (found.isNotEmpty) {
    final from = _index(found.first);
    final span = _index(found.last) - from;
    if (span < _longest) {
      months = [for (var i = 0; i <= span; i++) _key(from + i)];
    }
  }
  final parts = <String?, List<ReportRow>>{};
  for (final r in dated) {
    parts.putIfAbsent(r.keys.elementAtOrNull(1), () => []).add(r);
  }
  double size(List<ReportRow> part) =>
      part.fold(0, (sum, r) => sum + reportValue(r).abs());
  final biggest = parts.values.toList()
    ..sort((a, b) => size(b).compareTo(size(a)));
  // A month without records adds up to zero, and averages to nothing.
  final double? empty = data.measure == 'average' ? null : 0;
  return ReportLineChart(
    months: months,
    lines: [
      for (final part in biggest.take(mostSeries))
        ReportLine(part.first.labels.elementAtOrNull(1) ?? data.measureLabel, [
          for (final month in months)
            switch (part.where((r) => r.firstKey == month).firstOrNull) {
              final row? when row.figure.value != null => reportValue(row),
              _ => empty,
            },
        ]),
    ],
    more: math.max(0, parts.length - mostSeries),
    undated: rows
        .where((r) => r.firstKey == null)
        .fold(0, (n, r) => n + r.figure.count),
  );
}

/// The gap between the round numbers of a value axis.
double axisStep(double low, double high, {required bool whole}) {
  final rough = (high - low) / 4;
  if (rough <= 0) return 1;
  final power = math.pow(10, (math.log(rough) / math.ln10).floor()).toDouble();
  final step =
      power *
      [1, 2, 5, 10].firstWhere((n) => n * power >= rough, orElse: () => 10);
  return whole ? math.max(1, step.roundToDouble()) : step;
}

class ReportSlice {
  const ReportSlice(this.label, this.value, this.share, {this.color});

  final String label;
  final double value;

  /// Its part of the whole, 0 to 1, or null when it cannot be a slice.
  final double? share;

  /// Which chart color it takes, or null for the gray of the rest.
  final int? color;

  String get percent => switch (share) {
    null => '',
    final s when s < 0.01 => 'under 1%',
    final s => '${(s * 100).round()}%',
  };
}

/// The biggest groups, then the rest as one. An amount below zero is no part
/// of a whole, so it is listed without a share. [rows] are one currency's.
List<ReportSlice> slicesOf(List<ReportRow> rows) {
  final parts = [
    for (final r in rows)
      if (reportValue(r) > 0) r,
  ]..sort((a, b) => reportValue(b).compareTo(reportValue(a)));
  final whole = parts.fold<double>(0, (sum, r) => sum + reportValue(r));
  // A last group on its own is named, not gathered.
  final kept = parts.length > mostSeries + 1 ? mostSeries : parts.length;
  final rest = parts.skip(kept).toList();
  final left = rest.fold<double>(0, (sum, r) => sum + reportValue(r));
  return [
    for (final (i, r) in parts.take(kept).indexed)
      ReportSlice(
        r.labels.firstOrNull ?? '',
        reportValue(r),
        reportValue(r) / whole,
        color: i < mostSeries ? i : null,
      ),
    if (rest.isNotEmpty)
      ReportSlice('The other ${rest.length}', left, left / whole),
    for (final r in rows)
      if (reportValue(r) < 0)
        ReportSlice(r.labels.firstOrNull ?? '', reportValue(r), null),
  ];
}
