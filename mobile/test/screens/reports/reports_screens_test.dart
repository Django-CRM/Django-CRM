import 'package:bottle_crm/core/theme/theme.dart';
import 'package:bottle_crm/data/models/lookup_models.dart';
import 'package:bottle_crm/data/models/report.dart';
import 'package:bottle_crm/providers/lookup_provider.dart';
import 'package:bottle_crm/screens/reports/report_chart_views.dart';
import 'package:bottle_crm/screens/reports/report_dashboard_form_screen.dart';
import 'package:bottle_crm/screens/reports/report_dashboard_screen.dart';
import 'package:bottle_crm/screens/reports/report_form_screen.dart';
import 'package:bottle_crm/screens/reports/report_screen.dart';
import 'package:bottle_crm/screens/reports/reports_list_screen.dart';
import 'package:bottle_crm/services/api_service.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';

import '../../support/reports_fixtures.dart';

const _id = FakeReportsServer.id;

class _Users extends UsersLookupNotifier {
  static bool fail = false;

  @override
  Future<List<UserLookup>> build() async {
    if (fail) throw Exception('Down.');
    return const [
      UserLookup(
        id: FakeReportsServer.ada,
        email: 'ada@example.com',
        name: 'Ada Lovelace',
        role: 'USER',
        isActive: true,
      ),
    ];
  }

  @override
  Future<void> refresh() async => ref.invalidateSelf();
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  late FakeReportsServer server;

  setUp(() {
    server = FakeReportsServer();
    ApiService().setClientForTesting(server.client);
    _Users.fail = false;
  });

  Future<void> open(
    WidgetTester tester,
    String location, {
    Object? extra,
    double textScale = 1.0,
  }) async {
    tester.view.devicePixelRatio = 3.0;
    tester.view.physicalSize = const Size(390 * 3, 844 * 3);
    tester.platformDispatcher.textScaleFactorTestValue = textScale;
    addTearDown(tester.view.reset);
    addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
    final router = GoRouter(
      initialLocation: location,
      initialExtra: extra,
      routes: [
        GoRoute(path: '/reports', builder: (_, _) => const ReportsListScreen()),
        GoRoute(
          path: '/reports/new',
          builder: (_, s) => ReportFormScreen(start: s.extra as StartingPoint?),
        ),
        GoRoute(
          path: '/reports/dashboards/new',
          builder: (_, _) => const ReportDashboardFormScreen(),
        ),
        GoRoute(
          path: '/reports/dashboards/:id',
          builder: (_, s) =>
              ReportDashboardScreen(dashboardId: s.pathParameters['id']!),
        ),
        GoRoute(
          path: '/reports/dashboards/:id/edit',
          builder: (_, s) =>
              ReportDashboardFormScreen(dashboardId: s.pathParameters['id']!),
        ),
        GoRoute(
          path: '/reports/:id',
          builder: (_, s) => ReportScreen(reportId: s.pathParameters['id']!),
        ),
        GoRoute(
          path: '/reports/:id/edit',
          builder: (_, s) =>
              ReportFormScreen(reportId: s.pathParameters['id']!),
        ),
      ],
    );
    addTearDown(router.dispose);
    await tester.pumpWidget(
      ProviderScope(
        retry: (_, _) => null,
        overrides: [usersLookupProvider.overrideWith(_Users.new)],
        child: MaterialApp.router(theme: AppTheme.light, routerConfig: router),
      ),
    );
    await tester.pumpAndSettle();
  }

  Future<void> tap(WidgetTester tester, Finder finder) async {
    await tester.ensureVisible(finder);
    await tester.pumpAndSettle();
    await tester.tap(finder);
    await tester.pumpAndSettle();
  }

  Future<void> pick(WidgetTester tester, String label, String choice) async {
    await tap(
      tester,
      find.ancestor(
        of: find.text(label),
        matching: find.byType(DropdownButtonFormField<String>),
      ),
    );
    await tester.tap(find.text(choice).last);
    await tester.pumpAndSettle();
  }

  group('the list', () {
    testWidgets('keeps own and shared apart, and opens one', (tester) async {
      server.reports = [
        FakeReportsServer.report(),
        FakeReportsServer.report(
          name: 'Team pipeline',
          module: 'opportunities',
          mine: false,
          shared: true,
          owner: 'Grace Hopper',
        ),
      ];
      await open(tester, '/reports');
      expect(find.text('Yours'), findsOneWidget);
      expect(find.text('Shared with you'), findsOneWidget);
      expect(find.text('Leads · Count · by Status'), findsOneWidget);
      expect(find.textContaining('From Grace Hopper'), findsOneWidget);

      await tap(tester, find.text('Leads by status'));
      expect(find.byType(ReportScreen), findsOneWidget);
    });

    testWidgets('a failure offers Try again, which works', (tester) async {
      server.refusals['GET /api/reports/'] = (500, {'detail': 'Down.'});
      await open(tester, '/reports');
      expect(find.text('Could not load the reports'), findsOneWidget);

      await tap(tester, find.text('Try again'));
      expect(find.text('Could not load the reports'), findsOneWidget);

      server.refusals.clear();
      await tap(tester, find.text('Try again'));
      expect(find.text('Leads by status'), findsOneWidget);
    });

    testWidgets('pulling asks again, and a failed pull still ends', (
      tester,
    ) async {
      await open(tester, '/reports');
      server.refusals['GET /api/reports/'] = (500, {'detail': 'Down.'});
      await tester.fling(
        find.text('Leads by status'),
        const Offset(0, 400),
        1000,
      );
      await tester.pumpAndSettle();
      expect(server.to('GET', '/api/reports/'), hasLength(2));
      expect(find.byType(RefreshProgressIndicator), findsNothing);
      expect(find.text('Could not load the reports'), findsOneWidget);
    });

    testWidgets('empty: starting points only for lists that are on', (
      tester,
    ) async {
      server
        ..reports = []
        ..lists = [FakeReportsServer.tickets, FakeReportsServer.accounts];
      await open(tester, '/reports');
      expect(find.text('No reports yet'), findsOneWidget);
      expect(find.text('Leads by source'), findsNothing);
      expect(find.text('Deal amounts by stage'), findsNothing);
      expect(find.text('Accounts by industry'), findsOneWidget);

      await tap(tester, find.text('Open tickets by person and status'));
      expect(find.byType(ReportFormScreen), findsOneWidget);
      expect(
        find.widgetWithText(TextField, 'Open tickets by person and status'),
        findsOneWidget,
      );
    });
  });

  group('a report', () {
    testWidgets('table: rows, total, and no notes that do not apply', (
      tester,
    ) async {
      await open(tester, '/reports/$_id');
      expect(find.text('1,200'), findsOneWidget);
      expect(find.text('1,500'), findsOneWidget);
      expect(
        tester.getTopRight(find.text('1,200')).dx,
        tester.getTopRight(find.byType(ListView)).dx - 16,
      );
      expect(find.byKey(const ValueKey('report-bar')), findsNothing);
      expect(find.textContaining('more than one row'), findsNothing);
      expect(find.textContaining('left out'), findsNothing);
      expect(find.textContaining('more groups'), findsNothing);
      expect(find.text('Only you can see this report'), findsOneWidget);
    });

    testWidgets('bars: currencies apart, each on its own scale, with notes', (
      tester,
    ) async {
      server
        ..data = FakeReportsServer.money
        ..reports = [
          FakeReportsServer.report(
            module: 'opportunities',
            groupBy: ['person', 'stage'],
            measure: 'sum',
            amount: 'amount',
            display: 'bar',
          ),
        ];
      await open(tester, '/reports/$_id');
      // The euro row and the euro total; dollars never join them.
      expect(find.text('€4,200.00'), findsNWidgets(2));
      expect(find.text('\$1,000.00'), findsOneWidget);
      final bars = tester
          .widgetList<FractionallySizedBox>(
            find.byKey(const ValueKey('report-bar'), skipOffstage: false),
          )
          .map((b) => b.widthFactor);
      expect(bars, containsAllInOrder([1.0, 1.0, 0.25, 0.5]));

      await tester.drag(find.byType(ListView), const Offset(0, -900));
      await tester.pumpAndSettle();
      expect(find.text('\$1,250.00'), findsOneWidget);
      expect(find.textContaining('more than one row'), findsOneWidget);
      expect(find.text('2 records left out: no amount.'), findsOneWidget);
      expect(find.textContaining('more groups'), findsOneWidget);
    });

    testWidgets('number: one figure per currency', (tester) async {
      server
        ..data = FakeReportsServer.money
        ..reports = [FakeReportsServer.report(display: 'number', groupBy: [])];
      await open(tester, '/reports/$_id');
      expect(find.text('€4,200.00'), findsOneWidget);
      expect(find.text('\$1,250.00'), findsOneWidget);
      expect(find.text('Nobody'), findsNothing);
    });

    testWidgets('no rows says so', (tester) async {
      server.data = {...FakeReportsServer.counted, 'rows': [], 'totals': []};
      await open(tester, '/reports/$_id');
      expect(find.text('No records match this report.'), findsOneWidget);
    });

    for (final (mine, canDelete) in [
      (true, true),
      (false, true),
      (false, false),
    ]) {
      testWidgets('mine $mine, can delete $canDelete: only those buttons', (
        tester,
      ) async {
        server.reports = [
          FakeReportsServer.report(
            mine: mine,
            canDelete: canDelete,
            shared: true,
          ),
        ];
        await open(tester, '/reports/$_id');
        expect(find.byTooltip('Export CSV'), findsOneWidget);
        expect(find.byTooltip('Edit'), mine ? findsOneWidget : findsNothing);
        expect(
          find.byTooltip('Delete'),
          canDelete ? findsOneWidget : findsNothing,
        );
      });
    }

    testWidgets('delete asks first, and a refusal keeps the report', (
      tester,
    ) async {
      await open(tester, '/reports');
      await tap(tester, find.text('Leads by status'));
      await tap(tester, find.byTooltip('Delete'));
      await tap(tester, find.text('Keep it'));
      expect(server.to('DELETE', '/$_id/'), isEmpty);

      server.refusals['DELETE /$_id/'] = (403, {'detail': 'Not yours.'});
      await tap(tester, find.byTooltip('Delete'));
      await tap(tester, find.widgetWithText(TextButton, 'Delete'));
      expect(find.text('Not yours.'), findsOneWidget);
      expect(find.byType(ReportScreen), findsOneWidget);

      server.refusals.clear();
      server.reports = [];
      await tap(tester, find.byTooltip('Delete'));
      await tap(tester, find.widgetWithText(TextButton, 'Delete'));
      expect(find.byType(ReportScreen), findsNothing);
      expect(find.text('No reports yet'), findsOneWidget);
    });

    testWidgets('gone, or on a list switched off: no Try again', (
      tester,
    ) async {
      server.refusals['GET /$_id/'] = (404, {'detail': 'Not found.'});
      await open(tester, '/reports/$_id');
      expect(find.text('This report is not available'), findsOneWidget);
      expect(find.text('Try again'), findsNothing);
      expect(find.byTooltip('Export CSV'), findsNothing);
    });

    testWidgets('figures that fail keep the header and offer Try again', (
      tester,
    ) async {
      server.refusals['GET /data/'] = (500, {'detail': 'Down.'});
      await open(tester, '/reports/$_id');
      expect(find.text('Leads by status'), findsOneWidget);
      server.refusals.clear();
      await tap(tester, find.text('Try again'));
      expect(find.text('1,200'), findsOneWidget);
    });
  });

  group('the form', () {
    testWidgets('previews, then saves what was previewed', (tester) async {
      await open(tester, '/reports/new');
      await tester.enterText(find.byType(TextField).first, 'By person');
      await pick(tester, 'As', 'Bar chart');
      await pick(tester, 'Then by', 'Status');
      await pick(tester, 'Measure', 'Total');
      expect(find.text('Opportunity amount'), findsOneWidget);

      await tap(tester, find.text('Preview'));
      final previewed = server.bodyOf(server.to('POST', '/preview/').single);
      expect(previewed, {
        'module': 'leads',
        'filters': <String, Object?>{},
        'group_by': ['person', 'status'],
        'measure': 'sum',
        'amount_field': 'opportunity_amount',
        'display': 'bar',
      });
      await tester.drag(find.byType(ListView), const Offset(0, -600));
      await tester.pumpAndSettle();
      expect(find.text('1,500'), findsOneWidget);

      await tap(tester, find.text('Save report'));
      expect(server.bodyOf(server.to('POST', '/api/reports/').single), {
        ...previewed,
        'name': 'By person',
        'is_shared': false,
      });
      expect(find.byType(ReportScreen), findsOneWidget);
    });

    testWidgets('leads: converted ones are a switch, sent only when on', (
      tester,
    ) async {
      await open(tester, '/reports/new');
      final toggle = find.widgetWithText(
        SwitchListTile,
        'Include converted leads',
      );
      expect(tester.widget<SwitchListTile>(toggle).value, isFalse);
      await tap(tester, toggle);
      await tap(tester, find.text('Preview'));
      await tap(tester, toggle);
      await tap(tester, find.text('Preview'));
      expect(
        [
          for (final r in server.to('POST', '/preview/'))
            server.bodyOf(r)['filters'],
        ],
        [
          {
            'converted': ['true'],
          },
          <String, Object?>{},
        ],
      );
      await tap(tester, toggle);
      await pick(tester, 'Records', 'Tickets');
      expect(toggle, findsNothing);
      await tap(tester, find.text('Preview'));
      expect(server.bodyOf(server.to('POST', '/preview/').last)['filters'], {
        'status': ['New', 'Assigned', 'Pending'],
      });
    });

    testWidgets('Leads by source starts with converted leads, and the report '
        'says so', (tester) async {
      server.reports = [];
      await open(tester, '/reports');
      await tap(tester, find.text('Leads by source'));
      expect(
        tester
            .widget<SwitchListTile>(
              find.widgetWithText(SwitchListTile, 'Include converted leads'),
            )
            .value,
        isTrue,
      );
      expect(find.textContaining('set on the web'), findsNothing);
      server.reports = [
        FakeReportsServer.report(
          filters: {
            'converted': ['true'],
          },
        ),
      ];
      await tap(tester, find.text('Save report'));
      expect(find.text('Includes leads that became customers'), findsOneWidget);
      expect(find.textContaining('Filtered by'), findsNothing);
    });

    testWidgets('changing anything takes the old preview away', (tester) async {
      await open(tester, '/reports/new');
      await tap(tester, find.text('Preview'));
      expect(find.text('Assigned', skipOffstage: false), findsOneWidget);
      await pick(tester, 'Group by', 'Source');
      expect(find.text('Assigned', skipOffstage: false), findsNothing);
    });

    testWidgets('a list with no amounts can only be counted, and a number '
        'has no groups', (tester) async {
      await open(tester, '/reports/new');
      await pick(tester, 'Records', 'Tickets');
      expect(find.text('Measure'), findsNothing);
      await pick(tester, 'As', 'Number');
      expect(find.text('Group by'), findsNothing);
      await tap(tester, find.text('Preview'));
      final body = server.bodyOf(server.to('POST', '/preview/').single);
      expect(body['module'], 'cases');
      expect(body['group_by'], isEmpty);
      expect(body['amount_field'], '');
    });

    testWidgets('no name is said here; a refusal is the server\'s sentence', (
      tester,
    ) async {
      await open(tester, '/reports/new');
      await tap(tester, find.text('Save report'));
      expect(
        find.text('Give the report a name.').hitTestable(),
        findsOneWidget,
      );
      expect(server.to('POST', '/api/reports/'), isEmpty);

      server.refusals['POST /api/reports/'] = (
        400,
        {
          'non_field_errors': ['You already have 100 reports.'],
        },
      );
      await tester.drag(find.byType(ListView), const Offset(0, 900));
      await tester.pumpAndSettle();
      await tester.enterText(find.byType(TextField).first, 'One more');
      await tester.pumpAndSettle();
      await tap(tester, find.text('Save report'));
      expect(find.text('You already have 100 reports.'), findsOneWidget);
      expect(find.byType(ReportFormScreen), findsOneWidget);
    });

    testWidgets('filters: pick people, keep one set on the web', (
      tester,
    ) async {
      server.reports = [
        FakeReportsServer.report(
          filters: {
            'campaign': [FakeReportsServer.campaign],
            'cf_budget': ['high', 'low'],
          },
        ),
      ];
      await open(tester, '/reports/$_id');
      await tap(tester, find.byTooltip('Edit'));
      expect(find.text('1 chosen (set on the web)'), findsOneWidget);
      expect(find.text('high, low (set on the web)'), findsOneWidget);

      await tap(tester, find.text('Add filter'));
      await tap(tester, find.text('Assigned to').last);
      await tap(tester, find.text('Ada Lovelace'));
      await tap(tester, find.text('Done'));
      expect(find.text('Ada Lovelace'), findsOneWidget);

      await tap(tester, find.text('Add filter'));
      await tap(tester, find.text('Unanswered only'));
      await tap(tester, find.text('Save report'));
      final body = server.bodyOf(server.to('PATCH', '/$_id/').single);
      expect(body['filters'], {
        'campaign': [FakeReportsServer.campaign],
        'cf_budget': ['high', 'low'],
        'assigned_to': [FakeReportsServer.ada],
        'unanswered': ['true'],
      });
      expect(body.containsKey('module'), isFalse);
      // Back on the report, which is read again.
      expect(find.byType(ReportFormScreen), findsNothing);
      expect(server.to('GET', '/data/'), hasLength(2));
    });

    testWidgets('a filter can be taken off, an unlisted person stays', (
      tester,
    ) async {
      const left = '44444444-4444-4444-8444-444444444444';
      server.reports = [
        FakeReportsServer.report(
          filters: {
            'assigned_to': [left],
            'cf_budget': ['high'],
          },
        ),
      ];
      await open(tester, '/reports/$_id');
      await tap(tester, find.byTooltip('Edit'));
      await tap(tester, find.byTooltip('Remove Budget'));
      await tap(tester, find.text('1 chosen'));
      expect(find.text('No longer listed'), findsOneWidget);
      await tap(tester, find.text('Ada Lovelace'));
      await tap(tester, find.text('Done'));
      await tap(tester, find.text('Save report'));
      expect(server.bodyOf(server.to('PATCH', '/$_id/').single)['filters'], {
        'assigned_to': [left, FakeReportsServer.ada],
      });
    });

    testWidgets('choices that fail to load offer Try again', (tester) async {
      _Users.fail = true;
      await open(tester, '/reports/new');
      await tap(tester, find.text('Add filter'));
      await tap(tester, find.text('Assigned to').last);
      expect(find.text('Could not load the choices.'), findsOneWidget);
      _Users.fail = false;
      await tap(tester, find.text('Try again'));
      expect(find.text('Ada Lovelace'), findsOneWidget);
    });

    testWidgets('a text and a backwards amount range', (tester) async {
      server.lists = [FakeReportsServer.deals];
      await open(tester, '/reports/new');
      await tap(tester, find.text('Add filter'));
      await tap(tester, find.text('Amount'));
      final boxes = find.descendant(
        of: find.byType(AlertDialog),
        matching: find.byType(TextField),
      );
      await tester.enterText(boxes.first, '900');
      await tester.enterText(boxes.last, '100');
      await tap(tester, find.text('Done'));
      expect(find.text('The first is after the second.'), findsOneWidget);
      await tester.enterText(boxes.last, '');
      await tap(tester, find.text('Done'));
      expect(find.text('From 900'), findsOneWidget);
      await tap(tester, find.text('Preview'));
      expect(server.bodyOf(server.to('POST', '/preview/').single)['filters'], {
        'amount__gte': ['900'],
      });
    });

    testWidgets("somebody else's report cannot be edited", (tester) async {
      server.reports = [FakeReportsServer.report(mine: false, shared: true)];
      await open(tester, '/reports/$_id/edit');
      expect(find.text('You cannot change this report'), findsOneWidget);
      expect(find.text('Save report'), findsNothing);
    });

    testWidgets('no list on', (tester) async {
      server.lists = [];
      await open(tester, '/reports/new');
      expect(find.text('There is nothing to report on'), findsOneWidget);
    });

    testWidgets('options that fail offer Try again', (tester) async {
      server.refusals['GET /options/'] = (500, {'detail': 'Down.'});
      await open(tester, '/reports/new');
      expect(find.text('Could not open the report'), findsOneWidget);
      server.refusals.clear();
      await tap(tester, find.text('Try again'));
      expect(find.text('Save report', skipOffstage: false), findsOneWidget);
    });

    testWidgets('leaving with changes asks first', (tester) async {
      await open(tester, '/reports');
      await tap(tester, find.byTooltip('New report'));
      await tester.enterText(find.byType(TextField).first, 'Half done');
      await tap(tester, find.byTooltip('Back'));
      expect(find.text('Discard changes?'), findsOneWidget);
    });
  });

  group('charts', () {
    Map<String, Object?> monthly(List<Map<String, Object?>> rows) => {
      ...FakeReportsServer.counted,
      'groups': [
        {'key': 'created_month', 'label': 'Month created'},
        {'key': 'stage', 'label': 'Stage'},
      ],
      'rows': rows,
    };

    for (final scale in [1.0, 2.0]) {
      testWidgets('line at text scale $scale: legend, notes, rows below', (
        tester,
      ) async {
        server
          ..data = monthly([
            FakeReportsServer.row(['2026-01', 'Won'], '4'),
            FakeReportsServer.row(['2026-03', 'Lost'], '2'),
            {
              ...FakeReportsServer.row(['No date', 'Won'], '1'),
              'groups': [
                {'value': null, 'label': 'No date'},
                {'value': 'won', 'label': 'Won'},
              ],
            },
          ])
          ..reports = [FakeReportsServer.report(display: 'line')];
        await open(tester, '/reports/$_id', textScale: scale);
        expect(find.byType(ReportLineView), findsOneWidget);
        expect(find.textContaining('1 record has no date'), findsOneWidget);
        expect(find.text('Mar 2026'), findsOneWidget);
        await tester.drag(find.byType(ListView), const Offset(0, -900));
        await tester.pumpAndSettle();
        expect(find.text('1,500'), findsOneWidget);
      });

      testWidgets('pie at text scale $scale: every slice has its figure', (
        tester,
      ) async {
        server.reports = [FakeReportsServer.report(display: 'pie')];
        await open(tester, '/reports/$_id', textScale: scale);
        expect(find.byType(ReportPieView), findsOneWidget);
        expect(find.text('1,200'), findsOneWidget);
        expect(find.text('80%'), findsOneWidget);
        // Figures end together, however long they are.
        expect(
          tester.getTopRight(find.text('300').first).dx,
          tester.getTopRight(find.text('1,200')).dx,
        );
        // Listed beside the chart, so not a second time below it.
        expect(find.text('Assigned'), findsOneWidget);
      });
    }

    testWidgets('choosing a line groups by month, a pie by one thing', (
      tester,
    ) async {
      server
        ..lists = [FakeReportsServer.deals]
        ..data = monthly([
          FakeReportsServer.row(['2026-01', 'Won'], '4'),
        ]);
      await open(tester, '/reports/new');
      await pick(tester, 'Measure', 'Average');
      await pick(tester, 'As', 'Line chart');
      await tap(tester, find.text('Preview'));
      var body = server.bodyOf(server.to('POST', '/preview/').last);
      expect(body['group_by'], ['created_month', 'person']);

      await tester.drag(find.byType(ListView), const Offset(0, 900));
      await pick(tester, 'As', 'Pie chart');
      expect(find.text('Then by'), findsNothing);
      await tap(tester, find.text('Preview'));
      body = server.bodyOf(server.to('POST', '/preview/').last);
      expect(body['group_by'], ['created_month']);
      expect(body['measure'], 'sum');
    });
  });

  group('dashboards', () {
    const other = '66666666-6666-4666-8666-666666666666';
    const path = '/reports/dashboards/${FakeReportsServer.dashboardId}';
    Map<String, Object?> second({bool shared = false}) => {
      ...FakeReportsServer.report(name: 'Tickets', shared: shared),
      'id': other,
    };

    testWidgets('are listed above the reports, and one opens', (tester) async {
      server.dashboards = [FakeReportsServer.dashboard()];
      await open(tester, '/reports');
      expect(find.text('1 report · Only you'), findsOneWidget);
      await tap(tester, find.text('Monday'));
      expect(find.byType(ReportDashboardScreen), findsOneWidget);
      expect(find.text('1,200'), findsOneWidget);
    });

    testWidgets('that fail to load leave the reports, with a retry', (
      tester,
    ) async {
      server.dashboards = [FakeReportsServer.dashboard()];
      server.refusals['GET /dashboards/'] = (500, {'detail': 'Down.'});
      await open(tester, '/reports');
      expect(find.text('Leads by status'), findsOneWidget);
      server.refusals.clear();
      await tap(tester, find.text('Could not load the dashboards'));
      expect(find.text('Monday'), findsOneWidget);
    });

    testWidgets('one report failing leaves the others, and can be retried', (
      tester,
    ) async {
      server.dashboards = [
        FakeReportsServer.dashboard(
          reports: [second(), FakeReportsServer.report()],
        ),
      ];
      server.refusals['GET /$other/data/'] = (500, {'detail': 'Down.'});
      await open(tester, path);
      expect(find.text('Could not load the figures'), findsOneWidget);
      expect(find.text('1,200', skipOffstage: false), findsOneWidget);
      server.refusals.clear();
      await tap(tester, find.text('Try again'));
      expect(find.text('1,200', skipOffstage: false), findsNWidgets(2));
    });

    testWidgets('cut a long table, and say so', (tester) async {
      server.dashboards = [FakeReportsServer.dashboard()];
      server.dataFor[_id] = {
        ...FakeReportsServer.counted,
        'rows': [
          for (var i = 0; i < 12; i++) FakeReportsServer.row(['G$i'], '$i'),
        ],
      };
      await open(tester, path);
      expect(find.text('G7', skipOffstage: false), findsOneWidget);
      expect(find.text('G8', skipOffstage: false), findsNothing);
      expect(
        find.textContaining('The first 8 of 12 rows', skipOffstage: false),
        findsOneWidget,
      );
    });

    testWidgets("somebody else's has no Edit or Delete", (tester) async {
      server.dashboards = [
        FakeReportsServer.dashboard(mine: false, shared: true),
      ];
      await open(tester, path);
      expect(find.byTooltip('Edit'), findsNothing);
      expect(find.byTooltip('Delete'), findsNothing);
      await open(tester, '$path/edit');
      expect(find.text('You cannot change this dashboard'), findsOneWidget);
    });

    testWidgets('nothing left on it, and gone', (tester) async {
      server.dashboards = [FakeReportsServer.dashboard(reports: [])];
      await open(tester, path);
      expect(find.text('Nothing to show here'), findsOneWidget);
      server.refusals['GET ${path.substring(8)}/'] = (404, {'detail': 'No.'});
      await open(tester, '/reports');
      await open(tester, path);
      expect(find.text('This dashboard is not available'), findsOneWidget);
    });

    testWidgets('delete asks first', (tester) async {
      server.dashboards = [FakeReportsServer.dashboard()];
      await open(tester, '/reports');
      await tap(tester, find.text('Monday'));
      await tap(tester, find.byTooltip('Delete'));
      server.dashboards = [];
      await tap(tester, find.widgetWithText(TextButton, 'Delete'));
      expect(find.byType(ReportDashboardScreen), findsNothing);
      expect(find.text('Dashboards'), findsNothing);
      expect(find.text('Leads by status'), findsOneWidget);
    });

    testWidgets('are made from reports, in the order chosen', (tester) async {
      server.reports = [FakeReportsServer.report(), second()];
      await open(tester, '/reports');
      await tap(tester, find.byTooltip('New dashboard'));
      await tap(tester, find.text('Save dashboard'));
      expect(find.text('Give the dashboard a name.'), findsOneWidget);
      await tester.enterText(find.byType(TextField), 'Monday');
      await tap(tester, find.text('Save dashboard'));
      expect(find.text('Choose at least one report.'), findsOneWidget);

      for (final name in ['Leads by status', 'Tickets']) {
        await tap(tester, find.text('Add a report'));
        await tap(tester, find.text(name).last);
      }
      expect(find.text('Every report is on it'), findsOneWidget);
      await tap(tester, find.byTooltip('Move Tickets up'));
      server.dashboards = [FakeReportsServer.dashboard()];
      await tap(tester, find.text('Save dashboard'));
      expect(server.bodyOf(server.to('POST', '/dashboards/').single), {
        'name': 'Monday',
        'is_shared': false,
        'reports': [other, _id],
      });
      expect(find.byType(ReportDashboardScreen), findsOneWidget);
    });

    testWidgets('a refusal shows the server\'s sentence and keeps the form', (
      tester,
    ) async {
      server.dashboards = [FakeReportsServer.dashboard()];
      await open(tester, '/reports');
      await tap(tester, find.text('Monday'));
      await tap(tester, find.byTooltip('Edit'));
      await tap(tester, find.byType(SwitchListTile));
      server.refusals['PATCH ${path.substring(8)}/'] = (
        400,
        {
          'reports': ['Only you can see: Leads by status.'],
        },
      );
      await tap(tester, find.text('Save dashboard'));
      expect(find.text('Only you can see: Leads by status.'), findsOneWidget);
      server.refusals.clear();
      await tap(tester, find.text('Save dashboard'));
      expect(find.byType(ReportDashboardFormScreen), findsNothing);
      expect(server.bodyOf(server.to('PATCH', '/').last)['is_shared'], isTrue);
    });
  });
}
