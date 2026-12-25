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

  Future<void> pump(
    WidgetTester tester,
    List<UserLookup> users, {
    bool create = false,
    int contactsFail = 0,
  }) async {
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
              builder: (_, _) => create
                  ? const TaskFormScreen()
                  : TaskFormScreen(taskId: 't1', initialTask: _task),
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
          contactsLookupProvider.overrideWith(
            () => _FakeContacts(() {
              return contactsFail-- > 0;
            }),
          ),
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

  Future<void> tapText(WidgetTester tester, String text) async {
    await tester.ensureVisible(find.text(text).last);
    await tester.tap(find.text(text).last);
    await tester.pumpAndSettle();
  }

  testWidgets('a new task names the person it is about', (tester) async {
    await pump(tester, const [], create: true);
    await tester.enterText(find.byType(TextFormField).first, 'Call back');
    await tapText(tester, 'No contact');
    await tapText(tester, 'Ravi Shah');
    await tester.tap(find.textContaining('Done').last);
    await tester.pumpAndSettle();
    expect(find.text('Ravi Shah'), findsOneWidget);
    await tapText(tester, 'Create Task');
    expect(sent.single['contacts'], ['c1']);
  });

  testWidgets('an edit that leaves the contacts alone does not send them', (
    tester,
  ) async {
    await pump(tester, const []);
    await save(tester);
    expect(sent.single, isNot(contains('contacts')));
  });

  testWidgets('a contact the list does not hold stays when one is added', (
    tester,
  ) async {
    await pump(tester, const []);
    await tapText(tester, 'Old Friend');
    await tapText(tester, 'Mei Lin');
    await tester.tap(find.textContaining('Done').last);
    await tester.pumpAndSettle();
    await save(tester);
    expect(sent.single['contacts'], unorderedEquals(['old', 'c2']));
  });

  testWidgets('says so at once when the contacts do not load, and asks again', (
    tester,
  ) async {
    await pump(tester, const [], create: true, contactsFail: 2);
    await tester.ensureVisible(find.text('No contact'));
    for (var ask = 0; ask < 2; ask++) {
      await tester.tap(find.text('No contact'));
      await tester.pump();
      await tester.pump(const Duration(milliseconds: 50));
      expect(find.text('No contact'), findsOneWidget);
      expect(find.text('Could not load contacts'), findsOneWidget);
    }

    await tapText(tester, 'No contact');
    expect(find.text('Ravi Shah'), findsOneWidget);
  });
}

final _contacts = [
  const ContactLookup(id: 'c1', firstName: 'Ravi', lastName: 'Shah'),
  const ContactLookup(id: 'c2', firstName: 'Mei', lastName: 'Lin'),
];

class _FakeContacts extends ContactsLookupNotifier {
  _FakeContacts(this.fails);

  final bool Function() fails;

  @override
  Future<List<ContactLookup>> build() async =>
      fails() ? throw Exception('offline') : _contacts;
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
  'contacts': [
    {'id': 'old', 'first_name': 'Old', 'last_name': 'Friend', 'email': ''},
  ],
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
  Future<ApiResponse<Map<String, dynamic>>> createTask(
    Map<String, dynamic> data,
  ) async {
    sent.add(data);
    return ApiResponse(success: true, data: const {}, statusCode: 200);
  }

  @override
  Future<ApiResponse<Map<String, dynamic>>> updateTask(
    String id,
    Map<String, dynamic> data,
  ) async {
    sent.add(data);
    return ApiResponse(success: true, data: const {}, statusCode: 200);
  }
}
