import 'dart:convert';

import 'package:bottle_crm/config/api_config.dart';
import 'package:bottle_crm/core/theme/theme.dart';
import 'package:bottle_crm/screens/deals/deal_detail_screen.dart';
import 'package:bottle_crm/services/api_service.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

/// The steps of a deal's stage on its page, at a phone width and large text.
void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  late List<(String, Object?)> writes;
  late bool ticked;
  late int status;
  late bool hasSteps;
  final dealPath = Uri.parse('${ApiConfig.opportunities}d1/').path;

  List<Map<String, Object?>> steps() => [
    {
      'id': 'a',
      'label': 'Budget confirmed by whoever signs it off at their end',
      'done': true,
      'done_by': 'Asha Rao',
      'done_at': '2026-12-20T09:00:00Z',
    },
    {
      'id': 'b',
      'label': 'Demo given',
      'done': ticked,
      'done_by': ticked ? 'Me' : '',
      'done_at': ticked ? '2026-12-31T09:00:00Z' : null,
    },
  ];

  setUp(() {
    writes = [];
    ticked = false;
    status = 200;
    hasSteps = true;
    ApiService().setClientForTesting(
      MockClient((request) async {
        final path = request.url.path;
        if (request.method == 'PUT') {
          final body = jsonDecode(request.body) as Map<String, dynamic>;
          writes.add((path, body['done']));
          if (status != 200) return http.Response('{}', status);
          ticked = body['done'] as bool;
          return http.Response(jsonEncode({'steps': steps()}), 200);
        }
        if (path == dealPath) {
          return http.Response(
            jsonEncode({
              'opportunity_obj': {
                'id': 'd1',
                'name': 'Harbour Road flat',
                'stage': 'DEMO',
                'stage_label': 'Demo',
                'stage_kind': 'open',
                'created_at': '2026-10-01T09:00:00Z',
              },
              if (hasSteps) 'steps': steps(),
            }),
            200,
          );
        }
        return http.Response('{}', 404);
      }),
    );
  });

  tearDown(() => ApiService().setClientForTesting(http.Client()));

  Future<void> open(WidgetTester tester) async {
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
            ).copyWith(textScaler: const TextScaler.linear(1.3)),
            child: child!,
          ),
          home: const DealDetailScreen(dealId: 'd1'),
        ),
      ),
    );
    await tester.pumpAndSettle();
  }

  testWidgets('a step is ticked and unticked', (tester) async {
    await open(tester);
    expect(find.text('STEPS IN DEMO'), findsOneWidget);
    expect(find.text('1 of 2'), findsOneWidget);
    expect(find.textContaining('Asha Rao, '), findsOneWidget);
    expect(find.text('Finish these before the deal moves on.'), findsOneWidget);

    await tester.ensureVisible(find.text('Demo given'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Demo given'));
    await tester.pumpAndSettle();
    expect(find.text('2 of 2'), findsOneWidget);
    expect(find.text('Finish these before the deal moves on.'), findsNothing);

    await tester.ensureVisible(find.text('Demo given'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Demo given'));
    await tester.pumpAndSettle();
    expect(find.text('1 of 2'), findsOneWidget);
    expect(writes, [
      ('${dealPath}steps/b/', true),
      ('${dealPath}steps/b/', false),
    ]);
    expect(tester.takeException(), isNull);
  });

  testWidgets('a refused tick says so and stays off', (tester) async {
    status = 404;
    await open(tester);
    await tester.ensureVisible(find.text('Demo given'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Demo given'));
    await tester.pumpAndSettle();
    expect(
      find.text('That step is gone, or the deal has moved.'),
      findsOneWidget,
    );
    expect(find.text('1 of 2'), findsOneWidget);
  });

  testWidgets('a stage without steps, or an older server, shows no card', (
    tester,
  ) async {
    hasSteps = false;
    await open(tester);
    expect(find.textContaining('STEPS IN'), findsNothing);
  });
}
