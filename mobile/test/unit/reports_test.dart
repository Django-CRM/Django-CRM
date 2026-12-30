import 'package:bottle_crm/data/models/report.dart';
import 'package:bottle_crm/providers/reports_provider.dart';
import 'package:bottle_crm/routes/module_routes.dart';
import 'package:bottle_crm/screens/reports/report_figures.dart';
import 'package:bottle_crm/screens/reports/report_filters.dart';
import 'package:bottle_crm/services/api_service.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import '../support/reports_fixtures.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  late FakeReportsServer server;
  late ProviderContainer container;

  setUp(() {
    server = FakeReportsServer();
    ApiService().setClientForTesting(server.client);
    container = ProviderContainer();
  });
  tearDown(() => container.dispose());

  group('models', () {
    test('a saved report keeps every filter it came with', () {
      final report = SavedReport.fromJson(
        FakeReportsServer.report(
          filters: {
            'status': ['assigned', 'closed'],
            'cf_budget': ['high'],
          },
          owner: '',
        ),
      );
      expect(report.question.toJson(), {
        'module': 'leads',
        'filters': {
          'status': ['assigned', 'closed'],
          'cf_budget': ['high'],
        },
        'group_by': ['status'],
        'measure': 'count',
        'amount_field': '',
        'display': 'table',
      });
      expect(report.ownerName, '');
    });

    test('an empty report claims no rights', () {
      final report = SavedReport.fromJson(const {});
      expect((report.isMine, report.canDelete), (false, false));
      expect(report.question.display, 'table');
    });

    test('figures keep their currency, and none is not zero', () {
      final data = ReportData.fromJson(FakeReportsServer.money);
      expect(data.isMoney, isTrue);
      expect(data.rows.first.labels, ['Ada Lovelace', 'Won']);
      expect(
        reportFigureText(data.rows.first.figure, isMoney: true),
        '€4,200.00',
      );
      expect(reportFigureText(data.rows[2].figure, isMoney: true), '-\$250.00');
      expect(
        reportFigureText(const ReportFigure(currency: 'USD'), isMoney: true),
        'No amount',
      );
      expect(
        reportFigureText(
          const ReportFigure(currency: 'KES', value: '5.00'),
          isMoney: true,
        ),
        'KES 5.00',
      );
      expect(
        reportFigureText(const ReportFigure(value: '1200'), isMoney: false),
        '1,200',
      );
    });

    test('describes itself with and without the options', () {
      const q = ReportQuestion(
        module: 'opportunities',
        groupBy: ['person', 'stage'],
        measure: 'sum',
        amountField: 'amount',
      );
      final lists = [ReportList.fromJson(FakeReportsServer.deals)];
      expect(
        describeQuestion(q, lists),
        'Deals · Total of Amount · by Assigned to, then Stage',
      );
      expect(
        describeQuestion(q, const []),
        'Opportunities · Total of Amount · by Person, then Stage',
      );
    });

    test('starting points are only for lists that are on', () {
      List<String> modules(List<Map<String, Object?>> lists) => [
        for (final p in startingPointsFor([
          for (final l in lists) ReportList.fromJson(l),
        ]))
          p.question.module,
      ];
      expect(modules(server.lists), ['leads', 'opportunities', 'cases']);
      expect(modules([FakeReportsServer.accounts]), ['accounts']);
      expect(modules([]), isEmpty);
    });

    test('a new ticket or contact report starts as its list does', () {
      expect(startingFilters('cases'), {
        'status': ['New', 'Assigned', 'Pending'],
      });
      expect(startingFilters('contacts'), {
        'is_active': ['true'],
      });
      expect(startingFilters('leads'), isEmpty);
      final start = startingPointsFor([
        ReportList.fromJson(FakeReportsServer.tickets),
      ]).single;
      expect(start.question.filters, startingFilters(start.question.module));
    });

    test('says what is missing before asking the server', () {
      const q = ReportQuestion(module: 'leads', groupBy: ['status']);
      expect(reportProblem('  ', q), 'Give the report a name.');
      expect(reportProblem('A', q), isNull);
      expect(
        questionProblem(const ReportQuestion(module: 'leads')),
        'Choose what to group by.',
      );
      expect(
        questionProblem(
          const ReportQuestion(module: 'leads', display: 'number'),
        ),
        isNull,
      );
      expect(
        questionProblem(
          const ReportQuestion(
            module: 'leads',
            groupBy: ['status'],
            measure: 'sum',
          ),
        ),
        'Choose which amount to use.',
      );
    });

    test('a filter with no editor is named, not hidden', () {
      final filters = {
        'status': ['assigned'],
        'campaign': ['x'],
        'cf_deal_size': ['big'],
      };
      expect(keptFilterKeys('leads', filters), ['campaign', 'cf_deal_size']);
      expect(filterNames('leads', filters), [
        'Status',
        'Campaign',
        'Deal size',
      ]);
    });

    test('reports need no module of their own', () {
      expect(needFor('/reports'), isNull);
      expect(needFor('/reports/new'), isNull);
    });
  });

  group('the API', () {
    test('reads the list, the options, a report and its figures', () async {
      container.listen(reportsProvider, (_, _) {});
      final rows = await container.read(reportsProvider.future);
      expect(rows.single.name, 'Leads by status');

      final options = await container.read(reportOptionsProvider.future);
      expect(
        [for (final l in options) l.label],
        ['Leads', 'Deals', 'Tickets', 'Accounts'],
      );
      expect(options[2].amounts, isEmpty);

      await container.read(reportProvider(FakeReportsServer.id).future);
      final data = await container.read(
        reportDataProvider(FakeReportsServer.id).future,
      );
      expect(data.totals.single.value, '1500');
    });

    test(
      'a failure ends at once, and a missing report reads as gone',
      () async {
        server.refusals['GET /api/reports/'] = (500, {'detail': 'Down.'});
        await expectLater(
          container.read(reportsProvider.future),
          throwsA(isA<Exception>()),
        );
        server.refusals['GET /${FakeReportsServer.id}/'] = (404, null);
        await expectLater(
          container.read(reportProvider(FakeReportsServer.id).future),
          throwsA(isA<ReportGone>()),
        );
      },
    );

    test('an older server is named as such', () async {
      server.refusals['GET /api/reports/'] = (404, null);
      await expectLater(
        container.read(reportsProvider.future),
        throwsA(predicate((e) => '$e'.contains('does not have reports yet'))),
      );
    });

    const q = ReportQuestion(
      module: 'leads',
      groupBy: ['status'],
      filters: {
        'cf_budget': ['high'],
      },
    );

    test('creates with the list, and changes without it', () async {
      final made = await ReportsApi().save(
        name: ' Mine ',
        isShared: true,
        question: q,
      );
      expect(made.error, isNull);
      expect(server.bodyOf(server.to('POST', '/api/reports/').single), {
        'name': 'Mine',
        'is_shared': true,
        'module': 'leads',
        'filters': {
          'cf_budget': ['high'],
        },
        'group_by': ['status'],
        'measure': 'count',
        'amount_field': '',
        'display': 'table',
      });

      await ReportsApi().save(
        id: FakeReportsServer.id,
        name: 'Mine',
        isShared: false,
        question: q,
      );
      final body = server.bodyOf(
        server.to('PATCH', '/${FakeReportsServer.id}/').single,
      );
      expect(body.containsKey('module'), isFalse);
      expect(body['filters'], {
        'cf_budget': ['high'],
      });
    });

    test("refusals read as the server's own sentences", () async {
      server.refusals['POST /preview/'] = (
        400,
        {
          'group_by': ['Leads cannot be grouped by stage.'],
        },
      );
      expect(
        (await ReportsApi().preview(q)).error,
        'Leads cannot be grouped by stage.',
      );
      server.refusals['PATCH /${FakeReportsServer.id}/'] = (
        403,
        {'detail': 'Only the person who made a report can change it.'},
      );
      final saved = await ReportsApi().save(
        id: FakeReportsServer.id,
        name: 'A',
        isShared: false,
        question: q,
      );
      expect(saved.report, isNull);
      expect(saved.error, 'Only the person who made a report can change it.');
      server.refusals['DELETE /${FakeReportsServer.id}/'] = (
        404,
        {'detail': 'No such saved report.'},
      );
      expect(
        await ReportsApi().delete(FakeReportsServer.id),
        'This report no longer exists.',
      );
    });

    test('deletes', () async {
      expect(await ReportsApi().delete(FakeReportsServer.id), isNull);
      expect(server.to('DELETE', '/${FakeReportsServer.id}/'), hasLength(1));
    });
  });
}
