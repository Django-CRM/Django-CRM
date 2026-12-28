import 'dart:async';

import 'package:bottle_crm/core/theme/theme.dart';
import 'package:bottle_crm/data/models/auth_response.dart';
import 'package:bottle_crm/data/models/deal_forecast.dart';
import 'package:bottle_crm/data/models/org_settings.dart';
import 'package:bottle_crm/providers/auth_provider.dart';
import 'package:bottle_crm/providers/deal_forecast_provider.dart';
import 'package:bottle_crm/providers/settings_provider.dart';
import 'package:bottle_crm/screens/deals/deal_forecast_screen.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

Map<String, dynamic> _figures({
  int won = 0,
  int open = 0,
  List<List<String>> money = const [],
}) => {
  'won_deals': won,
  'open_deals': open,
  'by_currency': [
    for (final [currency, won, expected, best] in money)
      {
        'currency': currency,
        'won': won,
        'expected': expected,
        'best_case': best,
      },
  ],
};

Map<String, dynamic> _answer({
  Map<String, dynamic>? december,
  Map<String, dynamic>? overdue,
  Map<String, dynamic>? noDate,
  String peopleMonth = '2026-12-01',
  List<Map<String, dynamic>> people = const [],
}) => {
  'this_month': '2026-12-01',
  'months': [
    {'month': '2026-12-01', 'figures': december ?? _figures()},
    {'month': '2027-01-01', 'figures': _figures()},
  ],
  'overdue': overdue ?? _figures(),
  'no_date': noDate ?? _figures(),
  'people_month': peopleMonth,
  'people': people,
};

final _december = _figures(
  won: 1,
  open: 2,
  money: [
    ['EUR', '10.00', '15.00', '20.00'],
    ['USD', '1250000.00', '1300000.00', '1400000.00'],
  ],
);

class _Settings extends OrgSettingsNotifier {
  @override
  Future<OrgSettings> build() => Completer<OrgSettings>().future;
}

late List<String?> _asked;

Future<void> _open(
  WidgetTester tester, {
  bool admin = true,
  required Map<String, dynamic> Function(String? month) answer,
}) async {
  _asked = [];
  tester.view.devicePixelRatio = 3.0;
  tester.view.physicalSize = const Size(360 * 3, 2000 * 3);
  addTearDown(tester.view.reset);
  await tester.pumpWidget(
    ProviderScope(
      overrides: [
        isOrgAdminProvider.overrideWithValue(admin),
        selectedOrgProvider.overrideWithValue(
          const Organization(id: 'org-1', name: 'Acme'),
        ),
        orgSettingsProvider.overrideWith(_Settings.new),
        dealForecastProvider.overrideWith((ref, month) async {
          _asked.add(month);
          return DealForecast.fromJson(answer(month));
        }),
      ],
      child: MaterialApp(theme: AppTheme.light, home: DealForecastScreen()),
    ),
  );
  await tester.pumpAndSettle();
}

void main() {
  testWidgets('shows each month in full amounts, a currency at a time', (
    tester,
  ) async {
    await _open(tester, answer: (_) => _answer(december: _december));
    expect(find.text('December 2026'), findsOneWidget);
    expect(find.text('1 won, 2 open · this month'), findsOneWidget);
    expect(find.text('€10 · \$1,250,000'), findsOneWidget);
    expect(find.text('€15 · \$1,300,000'), findsOneWidget);
    expect(find.text('€20 · \$1,400,000'), findsOneWidget);
    expect(find.text('January 2027'), findsOneWidget);
  });

  testWidgets('an admin taps a month to see its people', (tester) async {
    await _open(
      tester,
      answer: (month) => _answer(
        december: _december,
        peopleMonth: month ?? '2026-12-01',
        people: month == null
            ? []
            : [
                {
                  'user': {'id': 'p1', 'name': 'Asha'},
                  'figures': _figures(open: 1),
                },
                {'user': null, 'figures': _figures(open: 1)},
              ],
      ),
    );
    expect(find.textContaining('nobody to show'), findsOneWidget);

    await tester.tap(find.text('January 2027'));
    await tester.pumpAndSettle();

    expect(_asked, [null, '2027-01-01']);
    expect(find.textContaining('nobody to show'), findsNothing);
    double top(String text) => tester.getTopLeft(find.text(text)).dy;
    expect(top('Asha'), greaterThan(top('January 2027')));
    expect(find.text('Nobody assigned'), findsOneWidget);
  });

  testWidgets('a member sees no people and cannot pick a month', (
    tester,
  ) async {
    await _open(
      tester,
      admin: false,
      answer: (_) => _answer(december: _december),
    );
    expect(find.textContaining('nobody to show'), findsNothing);
    expect(find.text('These figures cover the deals you can open.'), findsOne);
    await tester.tap(find.text('January 2027'));
    await tester.pumpAndSettle();
    expect(_asked, [null]);
  });

  testWidgets('says which open deals no month counts', (tester) async {
    await _open(
      tester,
      answer: (_) => _answer(
        overdue: _figures(
          open: 1,
          money: [
            ['USD', '0.00', '50.00', '100.00'],
          ],
        ),
        noDate: _figures(open: 3),
      ),
    );
    expect(find.textContaining('1 deal still open after'), findsOneWidget);
    expect(find.textContaining('(\$100)'), findsOneWidget);
    expect(find.textContaining('3 deals with no close date'), findsOneWidget);
  });

  testWidgets('an org with no deals is told how to start', (tester) async {
    await _open(tester, answer: (_) => _answer());
    expect(find.text('Nothing to forecast yet'), findsOneWidget);
  });

  testWidgets('a failure offers another try', (tester) async {
    var fail = true;
    await _open(
      tester,
      answer: (_) =>
          fail ? throw Exception('no') : _answer(december: _december),
    );
    expect(find.text('Could not load the forecast'), findsOneWidget);
    fail = false;
    await tester.tap(find.text('Try again'));
    await tester.pumpAndSettle();
    expect(find.text('December 2026'), findsOneWidget);
  });
}
