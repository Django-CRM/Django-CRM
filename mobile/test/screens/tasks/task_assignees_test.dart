import 'package:bottle_crm/core/theme/theme.dart';
import 'package:bottle_crm/data/models/lookup_models.dart';
import 'package:bottle_crm/data/models/task.dart';
import 'package:bottle_crm/providers/lookup_provider.dart';
import 'package:bottle_crm/providers/tasks_provider.dart';
import 'package:bottle_crm/screens/tasks/task_form_screen.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';

/// Saving a task keeps the people already on it (#1038). The API replaces every
/// assignee with what is sent, and the people list may not hold them all: it
/// leaves out deactivated members, and is empty until it has loaded.
void main() {
  late List<Map<String, dynamic>> sent;

  Future<void> pump(WidgetTester tester, List<UserLookup> users) async {
    sent = [];
    final router = GoRouter(
      initialLocation: '/edit',
      routes: [
        GoRoute(
          path: '/',
          builder: (_, _) => const SizedBox(),
          routes: [
            GoRoute(
              path: 'edit',
              builder: (_, _) =>
                  TaskFormScreen(taskId: 't1', initialTask: _task),
            ),
          ],
        ),
      ],
    );
    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          usersProvider.overrideWithValue(users),
          tasksProvider.overrideWith(() => _FakeTasks(sent)),
        ],
        child: MaterialApp.router(theme: AppTheme.light, routerConfig: router),
      ),
    );
    await tester.pumpAndSettle();
  }

  Future<void> save(WidgetTester tester) async {
    final button = find.text('Update Task');
    await tester.ensureVisible(button);
    await tester.tap(button);
    await tester.pumpAndSettle();
  }

  testWidgets('an edit that leaves the people alone does not send them', (
    tester,
  ) async {
    await pump(tester, const []);
    await tester.enterText(find.byType(TextFormField).first, 'Call back');
    await save(tester);
    expect(sent.single['title'], 'Call back');
    expect(sent.single, isNot(contains('assigned_to')));
  });

  testWidgets('people missing from the list show, and stay when one is added', (
    tester,
  ) async {
    await pump(tester, const [_peer]);
    expect(find.text('Ann'), findsOneWidget);

    await tester.ensureVisible(find.text('Ann'));
    await tester.tap(find.text('Ann'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Peer').last);
    await tester.pumpAndSettle();
    await tester.tap(find.textContaining('Done').last);
    await tester.pumpAndSettle();
    await save(tester);
    expect(sent.single['assigned_to'], unorderedEquals(['ann', 'peer']));
  });
}

const _peer = UserLookup(
  id: 'peer',
  email: 'peer@x.test',
  name: 'Peer',
  role: 'USER',
  isActive: true,
);

final _task = Task.fromJson({
  'id': 't1',
  'title': 'Call',
  'status': 'New',
  'priority': 'Medium',
  'created_at': '2026-12-01T00:00:00Z',
  'assigned_to': [
    {
      'id': 'ann',
      'role': 'USER',
      'is_active': false,
      'user_details': {'id': 'u1', 'email': 'ann@x.test', 'name': 'Ann'},
    },
  ],
});

class _FakeTasks extends TasksNotifier {
  _FakeTasks(this.sent);
  final List<Map<String, dynamic>> sent;

  @override
  Future<ApiResponse<Map<String, dynamic>>> updateTask(
    String id,
    Map<String, dynamic> data,
  ) async {
    sent.add(data);
    return ApiResponse(success: true, data: const {}, statusCode: 200);
  }
}
