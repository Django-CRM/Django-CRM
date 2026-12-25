import 'dart:convert';

import 'package:bottle_crm/config/api_config.dart';
import 'package:bottle_crm/core/theme/theme.dart';
import 'package:bottle_crm/providers/dashboard_provider.dart';
import 'package:bottle_crm/screens/tasks/task_detail_screen.dart';
import 'package:bottle_crm/services/api_service.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

/// Finishing a follow-up: the message says what happened, Home asks again, and
/// the person it is about is one tap away.
void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  final taskPath = Uri.parse('${ApiConfig.tasks}t1/').path;
  final homePath = Uri.parse(ApiConfig.dashboard).path;
  late String status;
  late List<Map<String, String>> contacts;
  late int homeRequests;

  setUp(() {
    status = 'New';
    contacts = [
      {'id': 'c1', 'first_name': 'Ravi', 'last_name': 'Shah', 'email': ''},
    ];
    homeRequests = 0;
    ApiService().setClientForTesting(
      MockClient((request) async {
        if (request.url.path == homePath) {
          homeRequests++;
          return http.Response('{}', 200);
        }
        if (request.url.path != taskPath) return http.Response('{}', 404);
        if (request.method == 'PATCH') {
          status = (jsonDecode(request.body) as Map)['status'] as String;
          return http.Response('{"error": false}', 200);
        }
        return http.Response(
          jsonEncode({
            'task_obj': {
              'id': 't1',
              'title': 'Call back',
              'status': status,
              'priority': 'Medium',
              'contacts': contacts,
              'created_at': '2026-10-01T09:00:00Z',
            },
          }),
          200,
        );
      }),
    );
  });

  tearDown(() => ApiService().setClientForTesting(http.Client()));

  Future<void> open(WidgetTester tester) async {
    tester.view.devicePixelRatio = 1.0;
    tester.view.physicalSize = const Size(400, 900);
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final router = GoRouter(
      initialLocation: '/',
      routes: [
        GoRoute(
          path: '/',
          // Home stays under the task, watching its own data.
          builder: (_, _) => Consumer(
            builder: (_, ref, _) {
              ref.watch(dashboardProvider);
              return const Scaffold(body: Text('home'));
            },
          ),
        ),
        GoRoute(
          path: '/here',
          builder: (_, _) => const TaskDetailScreen(taskId: 't1'),
        ),
        GoRoute(
          path: '/contacts/:id',
          builder: (_, state) =>
              Scaffold(body: Text('contact ${state.pathParameters['id']}')),
        ),
      ],
    );
    await tester.pumpWidget(
      ProviderScope(
        child: MaterialApp.router(theme: AppTheme.light, routerConfig: router),
      ),
    );
    await tester.pumpAndSettle();
    router.push('/here');
    await tester.pumpAndSettle();
  }

  testWidgets('completing says completed, reopening says incomplete', (
    tester,
  ) async {
    await open(tester);
    await tester.tap(find.text('Complete'));
    await tester.pumpAndSettle();
    expect(status, 'Completed');
    expect(find.text('Task completed'), findsOneWidget);
    expect(find.text('Task marked as incomplete'), findsNothing);
  });

  testWidgets('reopening a finished task says incomplete', (tester) async {
    status = 'Completed';
    await open(tester);
    await tester.tap(find.textContaining(RegExp('Reopen|Incomplete')).last);
    await tester.pumpAndSettle();
    expect(status, 'New');
    expect(find.text('Task marked as incomplete'), findsOneWidget);
  });

  testWidgets('completing makes Home load its tasks again', (tester) async {
    await open(tester);
    expect(homeRequests, 1);
    await tester.tap(find.text('Complete'));
    await tester.pumpAndSettle();
    Navigator.of(tester.element(find.byType(TaskDetailScreen))).pop();
    await tester.pumpAndSettle();
    expect(homeRequests, 2);
  });

  testWidgets('the person it is about opens from the task', (tester) async {
    await open(tester);
    await tester.tap(find.text('Ravi Shah'));
    await tester.pumpAndSettle();
    expect(find.text('contact c1'), findsOneWidget);
  });

  testWidgets('a task about nobody shows no people', (tester) async {
    contacts = [];
    await open(tester);
    expect(find.text('PEOPLE'), findsNothing);
  });
}
