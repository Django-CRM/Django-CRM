import 'dart:async';
import 'dart:convert';

import 'package:bottle_crm/config/api_config.dart';
import 'package:bottle_crm/core/theme/theme.dart';
import 'package:bottle_crm/screens/tasks/task_detail_screen.dart';
import 'package:bottle_crm/services/api_service.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

/// Pulling down on the task detail screen reloads it in place: the task stays
/// on screen while the request is out, and stays there if the request fails.
void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  final taskPath = Uri.parse('${ApiConfig.tasks}t1/').path;
  var requests = 0;
  late http.Response Function() reloadAnswer;

  http.Response task(String title) => http.Response(
    jsonEncode({
      'task_obj': {
        'id': 't1',
        'title': title,
        'status': 'New',
        'priority': 'Medium',
        'created_at': '2026-10-01T09:00:00Z',
      },
      'custom_field_definitions': const [],
    }),
    200,
  );

  setUp(() {
    requests = 0;
    reloadAnswer = () => task('Call back again');
    ApiService().setClientForTesting(
      MockClient((request) async {
        if (request.url.path != taskPath) return http.Response('{}', 404);
        requests++;
        if (requests == 1) return task('Call back');
        // The pull down: held for two seconds of test time, so the screen can
        // be looked at while the reload is still out.
        await Future<void>.delayed(const Duration(seconds: 2));
        return reloadAnswer();
      }),
    );
  });

  tearDown(() => ApiService().setClientForTesting(http.Client()));

  Future<void> open(WidgetTester tester) async {
    tester.view.devicePixelRatio = 1.0;
    tester.view.physicalSize = const Size(800, 600);
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final router = GoRouter(
      initialLocation: '/',
      routes: [
        GoRoute(
          path: '/',
          builder: (_, _) => const Scaffold(body: Text('home')),
        ),
        GoRoute(
          path: '/here',
          builder: (_, _) => const TaskDetailScreen(taskId: 't1'),
        ),
      ],
    );
    await tester.pumpWidget(
      ProviderScope(
        child: MaterialApp.router(theme: AppTheme.light, routerConfig: router),
      ),
    );
    router.push('/here');
    await tester.pumpAndSettle();
  }

  /// Starts the same reload a pull down does, then lets the request go out.
  Future<void> pullDown(WidgetTester tester) async {
    unawaited(
      tester.state<RefreshIndicatorState>(find.byType(RefreshIndicator)).show(),
    );
    for (var i = 0; i < 20 && requests < 2; i++) {
      await tester.pump(const Duration(milliseconds: 100));
    }
  }

  testWidgets('pulling down reloads without blanking the screen', (
    tester,
  ) async {
    await open(tester);
    final scroll = tester.widget<CustomScrollView>(
      find.byType(CustomScrollView),
    );
    expect(scroll.physics, isA<AlwaysScrollableScrollPhysics>());
    expect(find.text('Call back'), findsOneWidget);

    await pullDown(tester);

    // The reload is still out: the task is on screen, not a spinner page.
    expect(requests, 2);
    expect(find.text('Call back'), findsOneWidget);
    expect(find.byType(CustomScrollView), findsOneWidget);

    await tester.pumpAndSettle();

    expect(find.text('Call back again'), findsOneWidget);
    expect(find.text('Call back'), findsNothing);
  });

  testWidgets('a failed reload keeps the task and says so', (tester) async {
    reloadAnswer = () => http.Response('{}', 500);
    await open(tester);

    await pullDown(tester);
    await tester.pumpAndSettle();

    expect(find.text('Call back'), findsOneWidget);
    expect(find.text('Task not found'), findsNothing);
    expect(find.text('Failed to refresh task'), findsOneWidget);
  });
}
