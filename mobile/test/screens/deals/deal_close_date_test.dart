import 'dart:convert';

import 'package:bottle_crm/core/theme/theme.dart';
import 'package:bottle_crm/config/api_config.dart';
import 'package:bottle_crm/screens/deals/deal_detail_screen.dart';
import 'package:bottle_crm/services/api_service.dart';
import 'package:bottle_crm/services/org_date.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

const _deal = {
  'id': 'd1',
  'name': 'Harbour Road flat',
  'pipeline': 'p1',
  'stage': 'DEMO',
  'amount': '250000',
  'currency': 'GBP',
  'closed_on': '2099-01-22',
  'created_at': '2026-10-01T09:00:00Z',
};

const _pipelines = {
  'pipelines': [
    {
      'id': 'p1',
      'name': 'Sales',
      'is_default': true,
      'stages': [
        {'id': 's1', 'code': 'DEMO', 'label': 'Demo', 'kind': 'open'},
        {
          'id': 's2',
          'code': 'SIGNED',
          'label': 'Signed',
          'kind': 'won',
          'order': 1,
        },
        {
          'id': 's3',
          'code': 'LOST',
          'label': 'Lost',
          'kind': 'lost',
          'order': 2,
        },
      ],
    },
  ],
};

/// Closing a deal from its own page asks which day it closed, so a deal won
/// before its expected date counts in the month it was won.
void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  late List<Map<String, dynamic>> moves;
  final dealPath = Uri.parse('${ApiConfig.opportunities}d1/').path;

  setUp(() {
    moves = [];
    ApiService().setClientForTesting(
      MockClient((request) async {
        final path = request.url.path;
        if (request.method == 'PATCH' && path == '${dealPath}move/') {
          moves.add(jsonDecode(request.body) as Map<String, dynamic>);
          return http.Response('{"error": false}', 200);
        }
        if (path == dealPath) {
          return http.Response(jsonEncode({'opportunity_obj': _deal}), 200);
        }
        if (path.endsWith('/pipelines/')) {
          return http.Response(jsonEncode(_pipelines), 200);
        }
        return http.Response('{}', 404);
      }),
    );
  });

  tearDown(() => ApiService().setClientForTesting(http.Client()));

  Future<void> open(WidgetTester tester, {double scale = 1}) async {
    tester.view.physicalSize = const Size(390, 844);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    await tester.pumpWidget(
      ProviderScope(
        child: MaterialApp(
          theme: AppTheme.light,
          builder: (context, child) => MediaQuery(
            data: MediaQuery.of(
              context,
            ).copyWith(textScaler: TextScaler.linear(scale)),
            child: child!,
          ),
          home: const DealDetailScreen(dealId: 'd1'),
        ),
      ),
    );
    await tester.pumpAndSettle();
  }

  String iso(DateTime d) => d.toIso8601String().substring(0, 10);

  testWidgets('winning saves today unless another day is picked', (
    tester,
  ) async {
    await open(tester);
    await tester.tap(find.text('Signed').first);
    await tester.pumpAndSettle();
    expect(find.text('Closed on'), findsOneWidget);
    await tester.tap(find.text('Mark Won'));
    await tester.pumpAndSettle();
    expect(moves.single, {'column_id': 'SIGNED', 'closed_on': iso(orgToday())});
  });

  testWidgets('losing saves the day that was picked', (tester) async {
    await open(tester);
    await tester.tap(find.text('Mark as Lost'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Closed on'));
    await tester.pumpAndSettle();
    await tester.tap(find.byTooltip('Previous month'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('15'));
    await tester.tap(find.text('OK'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Mark Lost'));
    await tester.pumpAndSettle();
    final today = orgToday();
    expect(moves.single, {
      'column_id': 'LOST',
      'closed_on': iso(DateTime(today.year, today.month - 1, 15)),
    });
  });

  testWidgets('cancelling moves nothing', (tester) async {
    await open(tester);
    await tester.tap(find.text('Mark as Lost'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Cancel'));
    await tester.pumpAndSettle();
    expect(moves, isEmpty);
  });

  testWidgets('the question fits a 390px phone at large text', (tester) async {
    await open(tester, scale: 1.3);
    await tester.ensureVisible(find.text('Signed').first);
    await tester.tap(find.text('Signed').first);
    await tester.pumpAndSettle();
    expect(find.text('Closed on'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });
}
