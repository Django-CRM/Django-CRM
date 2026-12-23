import 'dart:convert';

import 'package:bottle_crm/config/api_config.dart';
import 'package:bottle_crm/core/theme/theme.dart';
import 'package:bottle_crm/data/models/models.dart';
import 'package:bottle_crm/providers/tasks_provider.dart';
import 'package:bottle_crm/screens/tasks/task_detail_screen.dart';
import 'package:bottle_crm/screens/tasks/task_form_screen.dart';
import 'package:bottle_crm/services/api_service.dart';
import 'package:bottle_crm/widgets/cards/task_row.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

/// Subtasks on a phone: seen, ticked and added from the main task, and asked
/// about before the main task is deleted.
void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  final tasksPath = Uri.parse(ApiConfig.tasks).path;
  late List<http.Request> sent;
  late bool canOpenParent;

  Map<String, dynamic> row(
    String id,
    String title, {
    String status = 'New',
    Map<String, dynamic>? parent,
    Map<String, dynamic>? progress,
  }) => {
    'id': id,
    'title': title,
    'status': status,
    'priority': 'Medium',
    'created_at': '2026-10-01T09:00:00Z',
    'parent': parent,
    'subtask_progress': progress,
  };
  const main = {'id': 'main', 'title': 'Launch'};

  http.Response answer(http.Request request) {
    sent.add(request);
    if (request.method != 'GET') return http.Response('{}', 200);
    final path = request.url.path;
    Object body = {};
    if (path == '${tasksPath}main/') {
      body = {
        'task_obj': row('main', 'Launch'),
        'subtasks': [
          row('s1', 'Write copy', status: 'Completed', parent: main),
          row('s2', 'Send emails', parent: main),
        ],
        'can_open_parent': false,
      };
    } else if (path == '${tasksPath}s2/') {
      body = {
        'task_obj': row('s2', 'Send emails', parent: main),
        'subtasks': const [],
        'can_open_parent': canOpenParent,
      };
    } else if (path == tasksPath) {
      body = {
        'tasks': [
          row('main', 'Launch', progress: {'done': 1, 'total': 2}),
          row('s2', 'Send emails', parent: main),
        ],
        'tasks_count': 2,
      };
    }
    return http.Response(jsonEncode(body), 200);
  }

  setUp(() {
    sent = [];
    canOpenParent = true;
    ApiService().setClientForTesting(MockClient((r) async => answer(r)));
  });
  tearDown(() => ApiService().setClientForTesting(http.Client()));

  Future<void> open(WidgetTester tester, String location) async {
    tester.view.devicePixelRatio = 1.0;
    tester.view.physicalSize = const Size(390, 1600);
    addTearDown(tester.view.reset);
    final router = GoRouter(
      initialLocation: '/',
      routes: [
        GoRoute(
          path: '/',
          builder: (_, _) => const Scaffold(body: Text('home')),
        ),
        GoRoute(
          path: '/tasks/create',
          builder: (_, state) =>
              TaskFormScreen(parentTaskId: state.uri.queryParameters['parent']),
        ),
        GoRoute(
          path: '/tasks/:id',
          builder: (_, state) =>
              TaskDetailScreen(taskId: state.pathParameters['id']!),
        ),
        GoRoute(
          path: '/tasks/:id/edit',
          builder: (_, state) =>
              TaskFormScreen(taskId: state.pathParameters['id']),
        ),
      ],
    );
    await tester.pumpWidget(
      ProviderScope(
        child: MaterialApp.router(theme: AppTheme.light, routerConfig: router),
      ),
    );
    router.push(location);
    await tester.pumpAndSettle();
  }

  Iterable<http.Request> writes() => sent.where((r) => r.method != 'GET');

  testWidgets('a main task lists its subtasks and how many are done', (
    tester,
  ) async {
    await open(tester, '/tasks/main');

    expect(find.text('SUBTASKS: 1 OF 2 DONE'), findsOneWidget);
    expect(find.text('Write copy'), findsOneWidget);
    expect(find.text('Send emails'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });

  testWidgets('ticking one changes that subtask', (tester) async {
    await open(tester, '/tasks/main');

    await tester.tap(find.byTooltip('Complete Send emails'));
    await tester.pumpAndSettle();

    final write = writes().single;
    expect(write.url.path, '${tasksPath}s2/');
    expect(jsonDecode(write.body), {'status': 'Completed'});
  });

  testWidgets('a subtask opens its main task, and has no subtasks card', (
    tester,
  ) async {
    await open(tester, '/tasks/s2');

    expect(find.text('Add subtask'), findsNothing);
    await tester.tap(find.text('Launch'));
    await tester.pumpAndSettle();

    expect(find.text('SUBTASKS: 1 OF 2 DONE'), findsOneWidget);
  });

  testWidgets('a main task they cannot open is named, not linked', (
    tester,
  ) async {
    canOpenParent = false;
    await open(tester, '/tasks/s2');

    await tester.tap(find.text('Launch'));
    await tester.pumpAndSettle();

    expect(find.text('PART OF'), findsOneWidget);
    expect(sent.where((r) => r.url.path == '${tasksPath}main/'), isEmpty);
  });

  testWidgets('adding one names the main task and no linked record', (
    tester,
  ) async {
    await open(tester, '/tasks/main');
    await tester.tap(find.text('Add subtask'));
    await tester.pumpAndSettle();

    expect(find.text('New Subtask'), findsOneWidget);
    expect(find.text('Not linked'), findsNothing);
    await tester.enterText(find.byType(TextFormField).first, 'Book a room');
    await tester.ensureVisible(find.text('Create Task'));
    await tester.tap(find.text('Create Task'));
    await tester.pumpAndSettle();

    final write = writes().single;
    final body = jsonDecode(write.body) as Map<String, dynamic>;
    expect(write.url.path, tasksPath);
    expect(body['title'], 'Book a room');
    expect(body['parent'], 'main');
    expect(body.keys, isNot(contains('account')));
  });

  testWidgets('editing one leaves its link and main task alone', (
    tester,
  ) async {
    await open(tester, '/tasks/s2/edit');

    expect(find.text('The same as its main task, Launch.'), findsOneWidget);
    await tester.ensureVisible(find.text('Update Task'));
    await tester.tap(find.text('Update Task'));
    await tester.pumpAndSettle();

    final body = jsonDecode(writes().single.body) as Map<String, dynamic>;
    expect(body.keys, isNot(contains('parent')));
    expect(body.keys, isNot(contains('account')));
  });

  for (final (label, query) in [
    ('Delete, keep subtasks', ''),
    ('Delete with subtasks', 'subtasks=delete'),
  ]) {
    testWidgets('$label sends "$query"', (tester) async {
      await open(tester, '/tasks/main');
      await tester.tap(find.byTooltip('More options'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Delete Task'));
      await tester.pumpAndSettle();
      await tester.tap(find.text(label));
      await tester.pumpAndSettle();

      expect(writes().single.method, 'DELETE');
      expect(writes().single.url.query, query);
    });
  }

  testWidgets('a task without subtasks is only asked once', (tester) async {
    await open(tester, '/tasks/s2');
    await tester.tap(find.byTooltip('More options'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Delete Task'));
    await tester.pumpAndSettle();

    expect(find.text('Delete'), findsOneWidget);
    expect(find.text('Delete with subtasks'), findsNothing);
    await tester.tap(find.text('Cancel'));
    await tester.pumpAndSettle();
    expect(writes(), isEmpty);
  });

  test('the list asks for every subtask, and a tick moves the count', () async {
    final container = ProviderContainer();
    addTearDown(container.dispose);
    final list = await container.read(tasksProvider.future);
    expect(sent.single.url.queryParameters['subtasks'], 'all');

    await container
        .read(tasksProvider.notifier)
        .toggleTaskStatus(list.tasks.last);

    final launch = container.read(tasksProvider).value!.tasks.first;
    expect((launch.subtasksDone, launch.subtasksTotal), (2, 2));
  });

  testWidgets('a row says what it is part of, or its progress', (tester) async {
    Future<void> show(Map<String, dynamic> json) => tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.light,
        home: Scaffold(body: TaskRow(task: Task.fromJson(json))),
      ),
    );

    await show(row('s2', 'Send emails', parent: main));
    expect(find.text('Part of Launch'), findsOneWidget);
    await show(row('main', 'Launch', progress: {'done': 1, 'total': 2}));
    expect(find.text('1 of 2 subtasks done'), findsOneWidget);
    await show(row('x', 'Plain'));
    expect(find.textContaining('subtasks done'), findsNothing);
  });
}
