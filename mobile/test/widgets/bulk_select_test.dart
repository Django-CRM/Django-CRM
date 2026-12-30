import 'dart:convert';

import 'package:bottle_crm/config/api_config.dart';
import 'package:bottle_crm/core/theme/theme.dart';
import 'package:bottle_crm/data/api/schema.g.dart' as api;
import 'package:bottle_crm/data/models/lookup_models.dart';
import 'package:bottle_crm/providers/lookup_provider.dart';
import 'package:bottle_crm/screens/accounts/accounts_list_screen.dart';
import 'package:bottle_crm/screens/contacts/contacts_list_screen.dart';
import 'package:bottle_crm/screens/leads/leads_list_screen.dart';
import 'package:bottle_crm/screens/tasks/tasks_list_screen.dart';
import 'package:bottle_crm/services/api_service.dart';
import 'package:bottle_crm/widgets/common/bulk_select.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:shared_preferences/shared_preferences.dart';

const _stamp = '2026-12-01T10:00:00Z';

/// Answers each list with two rows and records every POST.
class _Api extends http.BaseClient {
  final List<(String url, Map<String, dynamic> body)> posts = [];
  Map<String, dynamic> reply = const {};
  int replyStatus = 200;

  /// How many records each list says it has, and what "select all" answers.
  int total = 2;
  Map<String, dynamic> matching = const {};
  final List<String> asked = [];

  /// Answers a POST itself, given its body, instead of with [reply].
  Map<String, dynamic>? Function(Map<String, dynamic> body)? onPost;

  Map<String, dynamic> _get(String path) {
    if (path.endsWith('/bulk/ids/')) return matching;
    if (path.contains('/leads/sources')) return {'sources': []};
    if (path.contains('/leads/')) {
      final rows = [
        for (final id in ['1', '2'])
          {
            'id': id,
            'first_name': 'Lead',
            'last_name': id,
            'status': 'assigned',
            'created_at': _stamp,
          },
      ];
      return {
        'open_leads': {
          'open_leads': rows,
          'leads_count': total,
          'offset': null,
        },
        'results': rows,
        'count': 2,
      };
    }
    if (path.contains('/contacts/')) {
      return {
        'contact_obj_list': [
          for (final id in ['1', '2'])
            {'id': id, 'first_name': 'Contact', 'last_name': id},
        ],
        'contacts_count': total,
        'offset': null,
      };
    }
    if (path.contains('/accounts/')) {
      return {
        'active_accounts': {
          'open_accounts': [
            for (final id in ['1', '2']) {'id': id, 'name': 'Account $id'},
          ],
          'open_accounts_count': total,
          'offset': null,
        },
      };
    }
    if (path.contains('/tasks/')) {
      return {
        'tasks': [
          for (final id in ['1', '2'])
            {
              'id': id,
              'title': 'Task $id',
              'status': 'New',
              'priority': 'Low',
              'created_at': _stamp,
            },
        ],
        'tasks_count': total,
        'offset': null,
      };
    }
    return {};
  }

  @override
  Future<http.StreamedResponse> send(http.BaseRequest request) async {
    final bytes = await request.finalize().toBytes();
    var status = 200;
    var body = _get(request.url.path);
    if (request.url.path.endsWith('/bulk/ids/')) {
      asked.add(request.url.toString());
    }
    if (request.method == 'POST') {
      posts.add((request.url.toString(), jsonDecode(utf8.decode(bytes))));
      body = onPost?.call(posts.last.$2) ?? reply;
      status = body.containsKey('errors') ? 400 : replyStatus;
    }
    return http.StreamedResponse(
      Stream.value(utf8.encode(jsonEncode(body))),
      status,
      headers: {'content-type': 'application/json'},
      request: request,
    );
  }
}

class _Users extends UsersLookupNotifier {
  _Users(this.ask);

  final void Function() ask;

  @override
  Future<List<UserLookup>> build() async {
    ask();
    return const [
      UserLookup(
        id: 'u1',
        email: 'uma@example.com',
        name: 'Uma',
        role: 'USER',
        isActive: true,
      ),
    ];
  }
}

class _Tags extends TagsLookupNotifier {
  _Tags(this.ask);

  final void Function() ask;

  @override
  Future<List<TagLookup>> build() async {
    ask();
    return const [TagLookup(id: 't1', name: 'Hot', slug: 'hot', color: 'red')];
  }
}

class _Teams extends TeamsLookupNotifier {
  _Teams(this.ask, this.teams);

  final void Function() ask;
  final List<TeamLookup> teams;

  @override
  Future<List<TeamLookup>> build() async {
    ask();
    return teams;
  }
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  late _Api client;
  late List<TeamLookup> teams;

  /// How many lookups to refuse, and how many were asked for.
  late int refusals;
  late int asks;
  void ask() {
    asks++;
    if (refusals-- > 0) throw Exception('Server error');
  }

  setUp(() {
    SharedPreferences.setMockInitialValues({});
    client = _Api();
    teams = const [];
    refusals = 0;
    asks = 0;
    ApiService().setClientForTesting(client);
  });
  tearDown(() => ApiService().setClientForTesting(http.Client()));

  /// Not `pumpAndSettle`: a list with more to load ends in a spinner.
  Future<void> settle(WidgetTester tester) async {
    for (var i = 0; i < 15; i++) {
      await tester.pump(const Duration(milliseconds: 100));
    }
  }

  Future<void> open(WidgetTester tester, Widget screen) async {
    tester.view.devicePixelRatio = 1;
    tester.view.physicalSize = const Size(390, 844);
    addTearDown(tester.view.reset);
    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          usersLookupProvider.overrideWith(() => _Users(ask)),
          tagsLookupProvider.overrideWith(() => _Tags(ask)),
          teamsLookupProvider.overrideWith(() => _Teams(ask, teams)),
        ],
        child: MaterialApp(theme: AppTheme.light, home: screen),
      ),
    );
    await settle(tester);
  }

  Future<void> choose(WidgetTester tester, String label) async {
    await tester.tap(find.text(label).last);
    await settle(tester);
  }

  final lists = <String, (Widget, String)>{
    'lead': (const LeadsListScreen(), ApiConfig.leads),
    'contact': (const ContactsListScreen(), ApiConfig.contacts),
    'account': (const AccountsListScreen(), ApiConfig.accounts),
    'task': (const TasksListScreen(), ApiConfig.tasks),
  };

  for (final MapEntry(key: noun, value: (screen, url)) in lists.entries) {
    testWidgets('${noun}s: select both, reassign, and say what happened', (
      tester,
    ) async {
      await open(tester, screen);
      expect(find.byType(Checkbox), findsNothing);
      await tester.tap(find.byTooltip('Select ${noun}s'));
      await settle(tester);
      expect(find.text('Actions'), findsNothing);
      await tester.tap(find.byType(Checkbox).first);
      await tester.tap(find.byType(Checkbox).last);
      await settle(tester);
      expect(find.text('2 selected'), findsOneWidget);

      client.reply = {
        'error': false,
        'updated': 1,
        'results': [
          {'id': '1', 'status': 'updated'},
          {
            'id': '2',
            'status': 'invalid',
            'detail': {
              'name': ['It needs a name.'],
            },
          },
        ],
      };
      await choose(tester, 'Actions');
      await choose(tester, 'Reassign');
      await choose(tester, 'Uma');

      final (postedTo, body) = client.posts.single;
      expect(postedTo, '${url}bulk/update/');
      expect((body['ids'] as List).toSet(), {'1', '2'});
      expect(body['fields'], {
        'assigned_to': ['u1'],
      });
      expect(
        find.text('1 updated · 1 invalid. It needs a name.'),
        findsOneWidget,
      );
      expect(find.byType(Checkbox), findsNothing);
      expect(tester.takeException(), isNull);
    });

    testWidgets('${noun}s: delete names the count and waits for a yes', (
      tester,
    ) async {
      await open(tester, screen);
      await tester.tap(find.byTooltip('Select ${noun}s'));
      await settle(tester);
      await tester.tap(find.byType(Checkbox).first);
      await settle(tester);
      await choose(tester, 'Actions');
      await choose(tester, 'Delete');
      expect(find.text('Delete 1 $noun?'), findsOneWidget);
      await choose(tester, 'Cancel');
      expect(client.posts, isEmpty);

      client.reply = {
        'error': false,
        'deleted': 0,
        'results': [
          {'id': '1', 'status': 'no_access'},
        ],
      };
      await choose(tester, 'Actions');
      await choose(tester, 'Delete');
      await choose(tester, 'Delete');
      expect(client.posts.single.$1, '${url}bulk/delete/');
      expect(find.text('0 deleted · 1 skipped (no access)'), findsOneWidget);
    });
  }

  for (final (action, what, row, field) in [
    ('Reassign', 'people', 'Uma', 'assigned_to'),
    ('Add to a team', 'teams', 'Sales', 'add_teams'),
    ('Add tags', 'tags', 'Hot', 'add_tags'),
    ('Remove tags', 'tags', 'Hot', 'remove_tags'),
  ]) {
    testWidgets('$action: a failed load offers "Try again", and the next tap '
        'asks again', (tester) async {
      teams = const [TeamLookup(id: 'm1', name: 'Sales')];
      await open(tester, const ContactsListScreen());
      await tester.tap(find.byTooltip('Select contacts'));
      await settle(tester);
      await tester.tap(find.byType(Checkbox).first);
      await settle(tester);

      asks = 0;
      refusals = 1;
      await choose(tester, 'Actions');
      await choose(tester, action);
      expect(find.text('Could not load the $what. Try again.'), findsOneWidget);
      expect(asks, 1);

      client.reply = {
        'error': false,
        'results': [
          {'id': '1', 'status': 'updated'},
        ],
      };
      await choose(tester, 'Actions');
      await choose(tester, action);
      expect(asks, greaterThan(1));
      await choose(tester, row);
      if (what == 'tags') {
        await tester.tap(find.textContaining('Done').last);
        await settle(tester);
      }
      expect((client.posts.single.$2['fields'] as Map).keys, [field]);
    });
  }

  /// Every id in the body, updated.
  Map<String, dynamic> allUpdated(Map<String, dynamic> body) => {
    'error': false,
    'results': [
      for (final id in body['ids'] as List) {'id': id, 'status': 'updated'},
    ],
  };

  Future<void> selectAll(
    WidgetTester tester,
    Widget screen,
    String noun,
  ) async {
    await open(tester, screen);
    await tester.tap(find.byTooltip('Select ${noun}s'));
    await settle(tester);
    expect(find.textContaining('Select all'), findsNothing);
    await tester.tap(find.byType(Checkbox).first);
    await settle(tester);
    await tester.tap(find.textContaining('Select all'));
    await settle(tester);
  }

  for (final MapEntry(key: noun, value: (screen, url)) in lists.entries) {
    testWidgets('${noun}s: every match goes, 200 at a time', (tester) async {
      final ids = [for (var i = 1; i <= 450; i++) '$i'];
      client
        ..total = 450
        ..matching = {'count': 450, 'ids': ids}
        ..onPost = allUpdated;
      await selectAll(tester, screen, noun);
      expect(client.asked.single, startsWith('${url}bulk/ids/'));
      expect(find.text('450 selected'), findsOneWidget);
      expect(find.textContaining('Select all'), findsNothing);

      await choose(tester, 'Actions');
      await choose(tester, 'Reassign');
      await choose(tester, 'Uma');
      final sent = [for (final (_, body) in client.posts) body['ids'] as List];
      expect(sent.map((batch) => batch.length), [200, 200, 50]);
      expect(sent.expand((batch) => batch), ids);
      expect(find.text('450 updated'), findsOneWidget);
      expect(tester.takeException(), isNull);
    });
  }

  testWidgets('a run that stops keeps what it did not reach', (tester) async {
    client
      ..total = 300
      ..matching = {
        'count': 300,
        'ids': [for (var i = 1; i <= 300; i++) '$i'],
      }
      ..onPost = (body) => client.posts.length == 1
          ? allUpdated(body)
          : {'error': true, 'errors': 'Not now.'};
    await selectAll(tester, const ContactsListScreen(), 'contact');
    await choose(tester, 'Actions');
    await choose(tester, 'Reassign');
    await choose(tester, 'Uma');
    expect(client.posts, hasLength(2));
    expect(
      find.text('200 updated. Stopped with 100 still selected: Not now.'),
      findsOneWidget,
    );
    expect(find.text('100 selected'), findsOneWidget);
  });

  testWidgets('a new search leaves only what is on screen', (tester) async {
    client
      ..total = 30
      ..matching = {
        'count': 30,
        'ids': [for (var i = 1; i <= 30; i++) '$i'],
      };
    await selectAll(tester, const ContactsListScreen(), 'contact');
    expect(find.text('30 selected'), findsOneWidget);
    await tester.enterText(find.byType(TextField).first, 'ada');
    await settle(tester);
    expect(find.text('2 selected'), findsOneWidget);
    await tester.tap(find.textContaining('Select all'));
    await settle(tester);
    expect(client.asked.last, endsWith('bulk/ids/?search=ada'));
  });

  testWidgets('more than one change can take is said', (tester) async {
    client
      ..total = 5000
      ..matching = {
        'count': 5000,
        'ids': ['1', '2', '3'],
      };
    await selectAll(tester, const AccountsListScreen(), 'account');
    expect(client.asked.single, endsWith('?is_active=true'));
    expect(find.text('3 selected'), findsOneWidget);
    expect(find.textContaining('newest 3 of 5,000'), findsOneWidget);
  });

  testWidgets('a lead can be given any status but converted', (tester) async {
    await open(tester, const LeadsListScreen());
    await tester.tap(find.byTooltip('Select leads'));
    await settle(tester);
    await tester.tap(find.byType(Checkbox).first);
    await settle(tester);
    await choose(tester, 'Actions');
    await choose(tester, 'Set status');
    expect(find.text('Converted'), findsNothing);
    await choose(tester, 'Recycled');
    expect(client.posts.single.$2['fields'], {'status': 'recycled'});
  });

  testWidgets('contacts and accounts are offered no status', (tester) async {
    await open(tester, const ContactsListScreen());
    await tester.tap(find.byTooltip('Select contacts'));
    await settle(tester);
    await tester.tap(find.byType(Checkbox).first);
    await settle(tester);
    await choose(tester, 'Actions');
    expect(find.text('Set status'), findsNothing);
    await choose(tester, 'Add to a team');
    expect(find.text('There are no teams to choose from.'), findsOneWidget);
  });

  testWidgets('a refused batch keeps the selection', (tester) async {
    await open(tester, const AccountsListScreen());
    await tester.tap(find.byTooltip('Select accounts'));
    await settle(tester);
    await tester.tap(find.byType(Checkbox).first);
    await settle(tester);
    client
      ..replyStatus = 400
      ..reply = {'error': true, 'errors': 'No such active member.'};
    await choose(tester, 'Actions');
    await choose(tester, 'Reassign');
    await choose(tester, 'Uma');
    expect(find.text('No such active member.'), findsOneWidget);
    expect(find.text('1 selected'), findsOneWidget);
  });

  test('a summary counts deletions and every kind of refusal', () {
    api.BulkOutcome row(String status, [Object? detail]) =>
        api.BulkOutcome.fromJson({'status': status, 'detail': ?detail});
    expect(
      bulkSummary([
        row('deleted'),
        row('no_access'),
        row('blocked', 'It has invoices.'),
      ], verb: 'delete'),
      '1 deleted · 1 skipped (no access) · '
      '1 kept (other records depend on them). It has invoices.',
    );
    expect(bulkSummary([row('updated')], verb: 'update'), '1 updated');
  });
}
