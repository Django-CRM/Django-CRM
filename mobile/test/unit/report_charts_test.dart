import 'package:bottle_crm/data/models/report.dart';
import 'package:bottle_crm/data/models/report_charts.dart';
import 'package:flutter_test/flutter_test.dart';

ReportRow row(List<String?> keys, String? value, {int count = 1}) => ReportRow(
  keys: keys,
  labels: [for (final k in keys) k ?? 'No date'],
  figure: ReportFigure(count: count, value: value),
);

ReportData data(List<ReportRow> rows, {String measure = 'count'}) =>
    ReportData(rows: rows, measure: measure, measureLabel: 'Count');

void main() {
  test('a line fills the months between with zero, across a new year', () {
    final rows = [
      row(['2026-11'], '4'),
      row(['2027-01'], '2'),
    ];
    final chart = lineChartOf(data(rows), rows);
    expect(chart.months, ['2026-11', '2026-12', '2027-01']);
    expect(chart.lines.single.values, [4, 0, 2]);
    expect(chart.lines.single.name, 'Count');
    expect(monthLabel('2026-12'), 'Dec 2026');
    expect(lineChartOf(data(rows, measure: 'average'), rows).lines[0].values, [
      4,
      null,
      2,
    ]);
  });

  test('the biggest lines are drawn, and what is left out is counted', () {
    final rows = [
      for (var i = 0; i < 7; i++) row(['2026-01', 'P$i'], '${i + 1}'),
      row([null, 'P1'], '3', count: 3),
    ];
    final chart = lineChartOf(data(rows), rows);
    expect(chart.lines.map((l) => l.name), ['P6', 'P5', 'P4', 'P3', 'P2']);
    expect((chart.more, chart.undated), (2, 3));
  });

  test('one wrong date does not stretch the line over centuries', () {
    final rows = [
      row(['0202-01'], '1'),
      row(['2026-01'], '1'),
    ];
    expect(lineChartOf(data(rows), rows).months, ['0202-01', '2026-01']);
  });

  test('axis steps are round, and whole for a count', () {
    expect(axisStep(0, 870, whole: false), 500);
    expect(axisStep(0, 2, whole: true), 1);
    expect(axisStep(0, 0, whole: true), 1);
  });

  test('a pie gathers the small groups and lists those below zero', () {
    final slices = slicesOf([
      for (final (i, v) in ['9', '8', '7', '6', '5', '4', '1', '-2'].indexed)
        row(['G$i'], v),
    ]);
    expect(slices.map((s) => s.label), [
      'G0', 'G1', 'G2', 'G3', 'G4', 'The other 2', 'G7', //
    ]);
    expect(slices[5].value, 5);
    expect(slices.map((s) => s.share ?? 0).reduce((a, b) => a + b), 1);
    expect((slices.last.share, slices.last.percent), (null, ''));
    expect(
      slicesOf([
        row(['A'], '999'),
        row(['B'], '1'),
      ])[1].percent,
      'under 1%',
    );
  });
}
