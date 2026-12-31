import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';

import '../../core/theme/theme.dart';
import '../../data/models/deal.dart' show Currency;
import '../../data/models/report.dart';
import '../../data/models/report_charts.dart';
import '../invoices/invoice_format.dart';
import 'report_chart_views.dart';

final _whole = NumberFormat('#,##0');

String reportFigureText(ReportFigure figure, {required bool isMoney}) {
  final value = figure.value;
  if (value == null) return 'No amount';
  final number = double.tryParse(value);
  if (number == null) return value;
  return isMoney
      ? money(number, Currency.symbolFor(figure.currency ?? ''))
      : _whole.format(number);
}

String _text(ReportData data, String? currency, double value) =>
    reportFigureText(
      ReportFigure(currency: currency, value: '$value'),
      isMoney: data.isMoney,
    );

String _records(int count) =>
    count == 1 ? '1 record' : '${_whole.format(count)} records';

/// A report's figures as rows for a `ListView`, so a long report builds only
/// what is on screen. The report page and the form's preview both use it.
///
/// Currencies are never added together: each gets its own block, its own total
/// and, in a chart, its own scale.
///
/// [most] is for a dashboard: a table or bars stop after that many rows, and a
/// line comes without the rows below it.
List<Widget> reportFigureRows(ReportData data, String display, {int? most}) {
  final cut =
      most != null &&
      data.rows.length > most &&
      (display == 'table' || display == 'bar');
  final rows = cut ? data.rows.take(most).toList() : data.rows;
  final notes = [
    if (cut)
      'The first $most of ${_whole.format(data.rows.length)} rows. Open the '
          'report for the rest.',
    if (data.overlapping && display != 'number')
      'A record can count in more than one row, so the rows can add up to more '
          'than the total.',
    if (data.withoutAmount > 0)
      '${_records(data.withoutAmount)} left out: no amount.',
    if (data.truncated)
      'There are more groups than shown here. The CSV of a saved report has '
          'them all.',
  ];
  return [
    if (display == 'number')
      _BigFigures(data: data)
    else if (data.rows.isEmpty)
      Padding(
        padding: const EdgeInsets.all(24),
        child: Text(
          'No records match this report.',
          textAlign: TextAlign.center,
          style: AppTypography.body.copyWith(color: AppColors.textSecondary),
        ),
      )
    else
      for (final currency in {for (final r in rows) r.figure.currency})
        ..._block(data, rows, display, currency, withRows: most == null),
    for (final note in notes) _Note(note),
  ];
}

List<Widget> _block(
  ReportData data,
  List<ReportRow> shown,
  String display,
  String? currency, {
  required bool withRows,
}) {
  final rows = [
    for (final r in shown)
      if (r.figure.currency == currency) r,
  ];
  var largest = 0.0;
  for (final r in rows) {
    final size = (double.tryParse(r.figure.value ?? '') ?? 0).abs();
    if (size > largest) largest = size;
  }
  final total = data.totals.where((t) => t.currency == currency).firstOrNull;
  final out = <Widget>[
    _Band(
      left: [
        ?currency,
        data.groupLabels.join(', then '),
      ].where((t) => t.isNotEmpty).join(' · '),
      right: data.measureLabel,
    ),
    if (display == 'line')
      ReportLineView(
        chart: lineChartOf(data, rows),
        text: (value) => _text(data, currency, value),
        whole: !data.isMoney,
      ),
    if (display == 'pie')
      ReportPieView(
        slices: slicesOf(rows),
        text: (value) => _text(data, currency, value),
      ),
  ];
  // A line's rows follow it, as its table. A pie lists its slices itself.
  final listed = display == 'pie' || (display == 'line' && !withRows)
      ? const <ReportRow>[]
      : rows;
  for (final (i, row) in listed.indexed) {
    final nested = row.labels.length > 1;
    if (nested && (i == 0 || rows[i - 1].firstKey != row.firstKey)) {
      out.add(_Heading(row.labels.first));
    }
    final value = double.tryParse(row.figure.value ?? '') ?? 0;
    out.add(
      _FigureRow(
        label: row.labels.lastOrNull ?? '',
        value: reportFigureText(row.figure, isMoney: data.isMoney),
        records: data.isMoney ? _records(row.figure.count) : null,
        indented: nested,
        share: display == 'bar'
            ? (largest == 0 ? 0 : value.abs() / largest)
            : null,
        negative: value < 0,
      ),
    );
  }
  if (total != null) {
    out.add(
      _FigureRow(
        label: data.measure == 'average' ? 'Average overall' : 'Total',
        value: reportFigureText(total, isMoney: data.isMoney),
        records: data.isMoney ? _records(total.count) : null,
        strong: true,
      ),
    );
  }
  return out;
}

class _Band extends StatelessWidget {
  const _Band({required this.left, required this.right});

  final String left;
  final String right;

  @override
  Widget build(BuildContext context) {
    final style = AppTypography.caption.copyWith(
      color: AppColors.textSecondary,
    );
    return Container(
      color: AppColors.gray50,
      padding: const EdgeInsets.fromLTRB(16, 12, 16, 8),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.end,
        children: [
          Expanded(child: Text(left, style: style)),
          const SizedBox(width: 12),
          Expanded(
            child: Text(right, style: style, textAlign: TextAlign.end),
          ),
        ],
      ),
    );
  }
}

class _Heading extends StatelessWidget {
  const _Heading(this.text);

  final String text;

  @override
  Widget build(BuildContext context) => Container(
    color: AppColors.surface,
    padding: const EdgeInsets.fromLTRB(16, 12, 16, 4),
    child: Text(text, style: AppTypography.label),
  );
}

class _FigureRow extends StatelessWidget {
  const _FigureRow({
    required this.label,
    required this.value,
    this.records,
    this.share,
    this.indented = false,
    this.negative = false,
    this.strong = false,
  });

  final String label;
  final String value;
  final String? records;

  /// This row's part of the largest one, 0 to 1, or null for no bar.
  final double? share;
  final bool indented;
  final bool negative;
  final bool strong;

  @override
  Widget build(BuildContext context) {
    final weight = strong ? FontWeight.w600 : null;
    return Container(
      decoration: const BoxDecoration(
        color: AppColors.surface,
        border: Border(bottom: BorderSide(color: AppColors.gray100)),
      ),
      padding: EdgeInsets.fromLTRB(indented ? 28 : 16, 10, 16, 10),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Expanded(
                child: Text(
                  label,
                  style: AppTypography.body.copyWith(fontWeight: weight),
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.end,
                  children: [
                    Text(
                      value,
                      textAlign: TextAlign.end,
                      style: AppTypography.body.copyWith(
                        fontWeight: weight ?? FontWeight.w500,
                      ),
                    ),
                    if (records != null)
                      Text(
                        records!,
                        style: AppTypography.caption.copyWith(
                          color: AppColors.textSecondary,
                        ),
                      ),
                  ],
                ),
              ),
            ],
          ),
          if (share != null) ...[
            const SizedBox(height: 6),
            Align(
              alignment: AlignmentDirectional.centerStart,
              child: FractionallySizedBox(
                key: const ValueKey('report-bar'),
                widthFactor: share!.clamp(0.0, 1.0),
                child: Container(
                  height: 8,
                  decoration: BoxDecoration(
                    color: negative
                        ? AppColors.danger500
                        : AppColors.primary500,
                    borderRadius: BorderRadius.circular(AppLayout.radiusXs),
                  ),
                ),
              ),
            ),
          ],
        ],
      ),
    );
  }
}

class _BigFigures extends StatelessWidget {
  const _BigFigures({required this.data});

  final ReportData data;

  @override
  Widget build(BuildContext context) {
    return Container(
      color: AppColors.surface,
      padding: const EdgeInsets.all(24),
      child: Column(
        children: [
          Text(
            data.measureLabel,
            style: AppTypography.caption.copyWith(
              color: AppColors.textSecondary,
            ),
          ),
          for (final total in data.totals) ...[
            const SizedBox(height: 12),
            FittedBox(
              fit: BoxFit.scaleDown,
              child: Text(
                reportFigureText(total, isMoney: data.isMoney),
                style: AppTypography.numberLarge,
              ),
            ),
            if (data.isMoney)
              Text(
                [?total.currency, _records(total.count)].join(' · '),
                style: AppTypography.caption.copyWith(
                  color: AppColors.textSecondary,
                ),
              ),
          ],
        ],
      ),
    );
  }
}

class _Note extends StatelessWidget {
  const _Note(this.text);

  final String text;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 12, 16, 0),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Icon(LucideIcons.info, size: 16, color: AppColors.gray500),
          const SizedBox(width: 8),
          Expanded(
            child: Text(
              text,
              style: AppTypography.caption.copyWith(
                color: AppColors.textSecondary,
              ),
            ),
          ),
        ],
      ),
    );
  }
}
