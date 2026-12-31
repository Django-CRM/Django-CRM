import 'package:fl_chart/fl_chart.dart';
import 'package:flutter/material.dart';
import 'package:intl/intl.dart';

import '../../core/theme/theme.dart';
import '../../data/models/report_charts.dart';

/// Lines and slices, in this order only: neighbors stay apart when color
/// blind. The web app uses the same five.
const _colors = [
  Color(0xFF257DE0),
  Color(0xFFF47230),
  Color(0xFF00B894),
  Color(0xFFF2A600),
  Color(0xFFEE7FAC),
];

final _compact = NumberFormat.compact(locale: 'en_US');

/// One currency's lines over the months. A touch shows that month's figures;
/// the rows below the chart have them all.
class ReportLineView extends StatelessWidget {
  const ReportLineView({
    super.key,
    required this.chart,
    required this.text,
    required this.whole,
  });

  final ReportLineChart chart;
  final String Function(double value) text;

  /// Counts, so the axis has no halves.
  final bool whole;

  @override
  Widget build(BuildContext context) {
    final caption = AppTypography.caption.copyWith(
      color: AppColors.textSecondary,
    );
    final months = chart.months;
    if (months.isEmpty) {
      return Container(
        color: AppColors.surface,
        padding: const EdgeInsets.all(16),
        child: Text(
          'None of these records has a date, so there is no line to draw.',
          style: caption,
        ),
      );
    }
    final values = [0.0, for (final l in chart.lines) ...l.values.nonNulls];
    final low = values.reduce((a, b) => a < b ? a : b);
    final high = values.reduce((a, b) => a > b ? a : b);
    final step = axisStep(low, high, whole: whole);
    final last = months.length - 1;
    return Container(
      color: AppColors.surface,
      padding: const EdgeInsets.fromLTRB(16, 16, 16, 12),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Semantics(
            label: 'Line chart by month. The figures are listed below.',
            excludeSemantics: true,
            child: SizedBox(
              height: 200,
              child: LayoutBuilder(
                builder: (context, box) {
                  // Month names that fit, counted back from the last.
                  final scale = MediaQuery.textScalerOf(context).scale(1);
                  final every = (months.length / (box.maxWidth / (80 * scale)))
                      .ceil()
                      .clamp(1, months.length);
                  return LineChart(
                    LineChartData(
                      minX: last == 0 ? -1 : 0,
                      maxX: last == 0 ? 1 : last.toDouble(),
                      minY: (low / step).floor() * step,
                      maxY: high == low ? step : (high / step).ceil() * step,
                      // The grid leaves out its first and last line.
                      borderData: FlBorderData(
                        border: const Border.symmetric(
                          horizontal: BorderSide(color: AppColors.gray200),
                        ),
                      ),
                      gridData: FlGridData(
                        drawVerticalLine: false,
                        horizontalInterval: step,
                        getDrawingHorizontalLine: (_) => const FlLine(
                          color: AppColors.gray200,
                          strokeWidth: 1,
                        ),
                      ),
                      titlesData: FlTitlesData(
                        topTitles: const AxisTitles(),
                        rightTitles: const AxisTitles(),
                        leftTitles: AxisTitles(
                          sideTitles: SideTitles(
                            showTitles: true,
                            interval: step,
                            reservedSize: 44 * scale,
                            getTitlesWidget: (value, meta) => SideTitleWidget(
                              meta: meta,
                              child: Text(
                                _compact.format(value),
                                style: caption,
                              ),
                            ),
                          ),
                        ),
                        bottomTitles: AxisTitles(
                          sideTitles: SideTitles(
                            showTitles: true,
                            interval: 1,
                            reservedSize: 28 * scale,
                            getTitlesWidget: (value, meta) {
                              final i = value.round();
                              if (value != i ||
                                  i < 0 ||
                                  i > last ||
                                  (last - i) % every != 0) {
                                return const SizedBox.shrink();
                              }
                              return SideTitleWidget(
                                meta: meta,
                                fitInside: SideTitleFitInsideData.fromTitleMeta(
                                  meta,
                                  distanceFromEdge: 0,
                                ),
                                child: Text(
                                  monthLabel(months[i]),
                                  style: caption,
                                ),
                              );
                            },
                          ),
                        ),
                      ),
                      lineTouchData: LineTouchData(
                        touchTooltipData: LineTouchTooltipData(
                          fitInsideHorizontally: true,
                          fitInsideVertically: true,
                          maxContentWidth: 220,
                          getTooltipColor: (_) => AppColors.gray900,
                          getTooltipItems: (spots) => [
                            for (final (n, spot) in spots.indexed)
                              LineTooltipItem(
                                [
                                  if (n == 0)
                                    '${monthLabel(months[spot.x.round()])}\n',
                                  text(spot.y),
                                  if (chart.lines.length > 1)
                                    '  ${chart.lines[spot.barIndex].name}',
                                ].join(),
                                AppTypography.caption.copyWith(
                                  color: Colors.white,
                                ),
                              ),
                          ],
                        ),
                      ),
                      lineBarsData: [
                        for (final (n, line) in chart.lines.indexed)
                          LineChartBarData(
                            color: _colors[n],
                            barWidth: 2,
                            isStrokeCapRound: true,
                            isStrokeJoinRound: true,
                            spots: [
                              for (final (i, v) in line.values.indexed)
                                v == null
                                    ? FlSpot.nullSpot
                                    : FlSpot(i.toDouble(), v),
                            ],
                            dotData: FlDotData(
                              // The last, and one with no line to be seen by.
                              checkToShowDot: (spot, _) {
                                final i = spot.x.round();
                                return i == last ||
                                    (line.values.elementAtOrNull(i + 1) ==
                                            null &&
                                        (i == 0 || line.values[i - 1] == null));
                              },
                              getDotPainter: (_, _, _, _) => FlDotCirclePainter(
                                radius: 4,
                                color: _colors[n],
                                strokeWidth: 2,
                                strokeColor: AppColors.surface,
                              ),
                            ),
                          ),
                      ],
                    ),
                    duration: Duration.zero,
                  );
                },
              ),
            ),
          ),
          if (chart.lines.length > 1) ...[
            const SizedBox(height: 12),
            Wrap(
              spacing: 16,
              runSpacing: 6,
              children: [
                for (final (n, line) in chart.lines.indexed)
                  Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      _Swatch(_colors[n]),
                      const SizedBox(width: 6),
                      Flexible(
                        child: Text(line.name, style: AppTypography.caption),
                      ),
                    ],
                  ),
              ],
            ),
          ],
          if (chart.more > 0) ...[
            const SizedBox(height: 8),
            Text(
              'The ${chart.lines.length} biggest lines are drawn. '
              '${chart.more} more ${chart.more == 1 ? 'is' : 'are'} listed.',
              style: caption,
            ),
          ],
          if (chart.undated > 0) ...[
            const SizedBox(height: 8),
            Text(
              '${chart.undated == 1 ? '1 record has' : '${chart.undated} records have'} '
              'no date and ${chart.undated == 1 ? 'is' : 'are'} not on the line.',
              style: caption,
            ),
          ],
        ],
      ),
    );
  }
}

/// One currency's parts of a whole, each named beside its figure.
class ReportPieView extends StatelessWidget {
  const ReportPieView({super.key, required this.slices, required this.text});

  final List<ReportSlice> slices;
  final String Function(double value) text;

  static Color _colorOf(ReportSlice slice) => switch (slice.color) {
    final n? => _colors[n],
    null => AppColors.gray400,
  };

  @override
  Widget build(BuildContext context) {
    final drawn = [
      for (final s in slices)
        if (s.share != null) s,
    ];
    final secondary = AppTypography.caption.copyWith(
      color: AppColors.textSecondary,
    );
    return Container(
      color: AppColors.surface,
      padding: const EdgeInsets.fromLTRB(16, 16, 16, 8),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          if (drawn.isNotEmpty) ...[
            ExcludeSemantics(
              child: SizedBox(
                height: 180,
                child: PieChart(
                  PieChartData(
                    startDegreeOffset: -90,
                    sectionsSpace: 2,
                    centerSpaceRadius: 50,
                    sections: [
                      for (final s in drawn)
                        PieChartSectionData(
                          value: s.share,
                          color: _colorOf(s),
                          radius: 38,
                          showTitle: false,
                        ),
                    ],
                  ),
                  duration: Duration.zero,
                ),
              ),
            ),
            const SizedBox(height: 12),
          ],
          for (final s in slices)
            Padding(
              padding: const EdgeInsets.symmetric(vertical: 6),
              child: Row(
                children: [
                  _Swatch(s.share == null ? Colors.transparent : _colorOf(s)),
                  const SizedBox(width: 8),
                  Expanded(child: Text(s.label, style: AppTypography.body)),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Text(
                      text(s.value),
                      textAlign: TextAlign.end,
                      style: AppTypography.body.copyWith(
                        fontWeight: FontWeight.w500,
                      ),
                    ),
                  ),
                  if (s.share != null) ...[
                    const SizedBox(width: 8),
                    ConstrainedBox(
                      constraints: const BoxConstraints(minWidth: 40),
                      child: Text(
                        s.percent,
                        textAlign: TextAlign.end,
                        style: secondary,
                      ),
                    ),
                  ],
                ],
              ),
            ),
          if (drawn.length < slices.length)
            Text(
              'An amount below zero is listed but is not a slice.',
              style: secondary,
            ),
        ],
      ),
    );
  }
}

class _Swatch extends StatelessWidget {
  const _Swatch(this.color);

  final Color color;

  @override
  Widget build(BuildContext context) => Container(
    width: 10,
    height: 10,
    decoration: BoxDecoration(
      color: color,
      borderRadius: BorderRadius.circular(3),
    ),
  );
}
