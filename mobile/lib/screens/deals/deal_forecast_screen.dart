import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:intl/intl.dart';

import '../../core/theme/theme.dart';
import '../../data/models/deal.dart' show Currency;
import '../../data/models/deal_forecast.dart';
import '../../providers/auth_provider.dart';
import '../../providers/deal_forecast_provider.dart';
import '../../providers/settings_provider.dart';

/// Sales expected each month beside what was won, and one month split by
/// person for an admin. Tapping a month picks the one split.
class DealForecastScreen extends ConsumerStatefulWidget {
  const DealForecastScreen({super.key});

  @override
  ConsumerState<DealForecastScreen> createState() => _DealForecastScreenState();
}

class _DealForecastScreenState extends ConsumerState<DealForecastScreen> {
  String? _month;
  DealForecast? _shown;

  @override
  Widget build(BuildContext context) {
    ref.listen(selectedOrgProvider.select((o) => o?.id), (prev, next) {
      if (prev != next) {
        setState(() {
          _month = null;
          _shown = null;
        });
      }
    });
    final async = ref.watch(dealForecastProvider(_month));
    // The last answer stays up while another month loads, so picking one does
    // not lose the reader's place.
    final forecast = async.hasError ? null : async.value ?? _shown;
    if (async.hasValue && !async.isLoading) _shown = async.value;

    return Scaffold(
      backgroundColor: AppColors.surfaceDim,
      appBar: AppBar(
        title: const Text('Forecast'),
        backgroundColor: AppColors.surface,
        elevation: 0,
        scrolledUnderElevation: 1,
      ),
      body: forecast != null
          ? RefreshIndicator(
              onRefresh: () => ref.refresh(dealForecastProvider(_month).future),
              child: _body(forecast),
            )
          : async.hasError && !async.isLoading
          ? _Centred(
              title: 'Could not load the forecast',
              action: FilledButton(
                onPressed: () => ref.invalidate(dealForecastProvider(_month)),
                child: const Text('Try again'),
              ),
            )
          : const Center(child: CircularProgressIndicator()),
    );
  }

  Widget _body(DealForecast forecast) {
    if (forecast.isEmpty) {
      return ListView(
        children: const [
          _Centred(
            title: 'Nothing to forecast yet',
            body:
                'Give a deal an amount and an expected close date, and it '
                'shows here in the month it should close.',
          ),
        ],
      );
    }
    final isAdmin = ref.watch(isOrgAdminProvider);
    final symbol =
        ref.watch(orgSettingsProvider).value?.currencySymbol ??
        Currency.usd.symbol;
    final late = forecast.overdue;
    final undated = forecast.noDate;
    return ListView(
      padding: const EdgeInsets.fromLTRB(16, 16, 16, 32),
      children: [
        const _Note(
          'Expected is what was won, plus open deals at their probability. '
          'Best case is every open deal won.',
        ),
        if (late.openDeals > 0)
          _Note(
            '${_deals(late.openDeals)} still open after the month they were '
            'due (${_each(late, (m) => m.bestCase, symbol)}). Not counted in '
            'any month until their close dates are updated.',
          ),
        if (undated.openDeals > 0)
          _Note(
            '${_deals(undated.openDeals)} with no close date '
            '(${_each(undated, (m) => m.bestCase, symbol)}). Not counted in '
            'any month until they have one.',
          ),
        const _Heading('By month'),
        for (final m in forecast.months) ...[
          _Card(
            title: _monthName(m.month),
            detail: m.month == forecast.thisMonth ? 'this month' : null,
            figures: m.figures,
            symbol: symbol,
            selected: isAdmin && m.month == forecast.peopleMonth,
            onTap: isAdmin ? () => setState(() => _month = m.month) : null,
          ),
          if (isAdmin && m.month == forecast.peopleMonth)
            Padding(
              padding: const EdgeInsets.only(left: 16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  if (forecast.people.isEmpty)
                    const _Note('No deals this month, so nobody to show.'),
                  for (final p in forecast.people)
                    _Card(
                      title: p.name ?? 'Nobody assigned',
                      figures: p.figures,
                      symbol: symbol,
                    ),
                ],
              ),
            ),
        ],
        _Note(
          isAdmin
              ? 'Tap a month to see its people. A deal shared by two people '
                    'counts in full for both, so their rows can add up to more '
                    'than the month.'
              : 'These figures cover the deals you can open.',
        ),
      ],
    );
  }
}

String _deals(int n) => '$n ${n == 1 ? 'deal' : 'deals'}';

String _monthName(String iso) {
  final date = DateTime.tryParse(iso);
  return date == null ? iso : DateFormat('MMMM yyyy').format(date);
}

/// One amount per currency, never added together.
String _each(
  ForecastFigures figures,
  double Function(ForecastMoney) amount,
  String orgSymbol,
) {
  String text(double value, String symbol) =>
      NumberFormat.currency(symbol: symbol, decimalDigits: 0).format(value);
  if (figures.money.isEmpty) return text(0, orgSymbol);
  return [
    for (final m in figures.money)
      text(amount(m), Currency.symbolFor(m.currency)),
  ].join(' · ');
}

class _Card extends StatelessWidget {
  const _Card({
    required this.title,
    required this.figures,
    required this.symbol,
    this.detail,
    this.selected = false,
    this.onTap,
  });

  final String title;
  final String? detail;
  final ForecastFigures figures;
  final String symbol;
  final bool selected;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    final counts = figures.isEmpty
        ? 'No deals'
        : '${figures.wonDeals} won, ${figures.openDeals} open';
    return Padding(
      padding: const EdgeInsets.only(bottom: 8),
      child: Material(
        color: AppColors.surface,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(8),
          side: BorderSide(
            color: selected ? AppColors.primary600 : AppColors.border,
          ),
        ),
        clipBehavior: Clip.antiAlias,
        child: Semantics(
          button: onTap != null,
          selected: onTap == null ? null : selected,
          child: InkWell(
            onTap: onTap,
            child: Padding(
              padding: const EdgeInsets.all(14),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    title,
                    style: const TextStyle(
                      fontWeight: FontWeight.w600,
                      fontSize: 14,
                    ),
                  ),
                  const SizedBox(height: 2),
                  Text(
                    detail == null ? counts : '$counts · $detail',
                    style: TextStyle(
                      fontSize: 12,
                      color: AppColors.textSecondary,
                    ),
                  ),
                  const SizedBox(height: 10),
                  Row(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      _Figure(
                        'Won',
                        _each(figures, (m) => m.won, symbol),
                        color: AppColors.success600,
                      ),
                      _Figure(
                        'Expected',
                        _each(figures, (m) => m.expected, symbol),
                        bold: true,
                      ),
                      _Figure(
                        'Best case',
                        _each(figures, (m) => m.bestCase, symbol),
                      ),
                    ],
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class _Figure extends StatelessWidget {
  const _Figure(this.label, this.value, {this.color, this.bold = false});

  final String label;
  final String value;
  final Color? color;
  final bool bold;

  @override
  Widget build(BuildContext context) => Expanded(
    child: Padding(
      padding: const EdgeInsets.only(right: 8),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            label,
            style: TextStyle(fontSize: 11, color: AppColors.textSecondary),
          ),
          const SizedBox(height: 2),
          Text(
            value,
            style: TextStyle(
              fontSize: 13,
              color: color,
              fontWeight: bold ? FontWeight.w700 : FontWeight.w500,
            ),
          ),
        ],
      ),
    ),
  );
}

class _Heading extends StatelessWidget {
  const _Heading(this.text);

  final String text;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(top: 16, bottom: 10),
    child: Text(
      text,
      style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w600),
    ),
  );
}

class _Note extends StatelessWidget {
  const _Note(this.text);

  final String text;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(bottom: 8),
    child: Text(
      text,
      style: TextStyle(fontSize: 12, color: AppColors.textSecondary),
    ),
  );
}

class _Centred extends StatelessWidget {
  const _Centred({required this.title, this.body, this.action});

  final String title;
  final String? body;
  final Widget? action;

  @override
  Widget build(BuildContext context) => Center(
    child: Padding(
      padding: const EdgeInsets.all(32),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Text(
            title,
            textAlign: TextAlign.center,
            style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w600),
          ),
          if (body != null) ...[
            const SizedBox(height: 6),
            Text(
              body!,
              textAlign: TextAlign.center,
              style: TextStyle(fontSize: 13, color: AppColors.textSecondary),
            ),
          ],
          if (action != null) ...[const SizedBox(height: 12), action!],
        ],
      ),
    ),
  );
}
