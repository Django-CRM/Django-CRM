import 'package:bottle_crm/core/theme/theme.dart';
import 'package:bottle_crm/data/models/automation.dart';
import 'package:bottle_crm/data/models/scoring_rule.dart';
import 'package:bottle_crm/providers/lead_board_provider.dart';
import 'package:bottle_crm/providers/leads_provider.dart';
import 'package:bottle_crm/providers/scoring_rules_provider.dart';
import 'package:bottle_crm/screens/settings/automation/scoring_rule_screen.dart';
import 'package:bottle_crm/screens/settings/automation/scoring_rules_screen.dart';
import 'package:bottle_crm/services/automation_text.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';

import '../../support/automation_fixtures.dart';

const _id = '11111111-1111-4111-8111-111111111111';

const _fields = [RuleField(key: 'phone', label: 'Phone')];
const _fieldKey = 'phone';

ScoringRule _rule({bool active = true, String? problem}) =>
    ScoringRule.fromJson({
      'id': _id,
      'name': 'Needs a phone',
      'match': 'all',
      'conditions': [
        {'field': _fieldKey, 'op': 'empty', 'value': null},
      ],
      'points': 20,
      'is_active': active,
      'problem': problem,
    });

class _FakeApi extends ScoringRulesApi {
  _FakeApi(this.answer);

  final RuleErrors? answer;
  final List<(String?, Map<String, dynamic>)> saved = [];
  final List<String> deleted = [];

  @override
  Future<RuleErrors?> save(String? id, Map<String, dynamic> body) async {
    saved.add((id, body));
    return answer;
  }

  @override
  Future<String?> delete(String id) async {
    deleted.add(id);
    return null;
  }
}

/// The leads already loaded when a rule changes.
class _Leads extends LeadsNotifier {
  int refreshes = 0;

  @override
  Future<LeadsListData> build() async => const LeadsListData();

  @override
  Future<void> refresh() async => refreshes++;
}

class _Board extends LeadBoardNotifier {
  int refreshes = 0;

  @override
  Future<LeadBoardData> build() async => throw StateError('not under test');

  @override
  Future<void> refresh() async => refreshes++;
}

(_Leads, _Board) _openLeads(WidgetTester tester, Type screen) {
  final scope = ProviderScope.containerOf(tester.element(find.byType(screen)));
  return (
    scope.read(leadsProvider.notifier) as _Leads,
    scope.read(leadBoardProvider.notifier) as _Board,
  );
}

Future<_FakeApi> _pump(
  WidgetTester tester,
  Widget screen, {
  bool admin = true,
  List<ScoringRule> rules = const [],
  RuleErrors? answer,
  double scale = 1,
}) async {
  final fake = _FakeApi(answer);
  tester.view.devicePixelRatio = 1;
  tester.view.physicalSize = const Size(390, 1600);
  addTearDown(tester.view.reset);
  final router = GoRouter(
    initialLocation: '/start/screen',
    routes: [
      GoRoute(
        path: '/start',
        builder: (_, _) => const Text('Left'),
        routes: [GoRoute(path: 'screen', builder: (_, _) => screen)],
      ),
    ],
  );
  addTearDown(router.dispose);
  await tester.pumpWidget(
    ProviderScope(
      overrides: [
        ...automationOverrides(admin: admin),
        scoringRulesProvider.overrideWith(
          (ref) async => ScoringRules(rules: rules, fields: _fields),
        ),
        scoringRulesApiProvider.overrideWithValue(fake),
        leadsProvider.overrideWith(_Leads.new),
        leadBoardProvider.overrideWith(_Board.new),
      ],
      child: MaterialApp.router(
        theme: AppTheme.light,
        routerConfig: router,
        builder: (context, child) => MediaQuery(
          data: MediaQuery.of(
            context,
          ).copyWith(textScaler: TextScaler.linear(scale)),
          child: child!,
        ),
      ),
    ),
  );
  await tester.pumpAndSettle();
  return fake;
}

void main() {
  testWidgets('the list shows each rule and its state', (tester) async {
    await _pump(
      tester,
      const ScoringRulesScreen(),
      rules: [
        _rule(),
        _rule(active: false),
        _rule(problem: 'This field is not available.'),
      ],
    );
    expect(find.text('Needs a phone'), findsNWidgets(3));
    expect(find.textContaining('+20 points'), findsNWidgets(3));
    expect(find.textContaining(', On'), findsOneWidget);
    expect(find.textContaining(', Off'), findsOneWidget);
    expect(find.textContaining(', Not counted'), findsOneWidget);
  });

  testWidgets('a member is told it is for admins', (tester) async {
    for (final screen in const [ScoringRulesScreen(), ScoringRuleScreen()]) {
      await _pump(tester, screen, admin: false);
      expect(find.textContaining('Only an organization admin'), findsOneWidget);
      expect(find.byTooltip('New rule'), findsNothing);
      await tester.pumpWidget(const SizedBox());
    }
  });

  testWidgets('an edit sends the whole rule', (tester) async {
    final fake = await _pump(
      tester,
      const ScoringRuleScreen(ruleId: _id),
      rules: [_rule()],
    );
    final (leads, board) = _openLeads(tester, ScoringRuleScreen);
    await tester.enterText(find.byType(TextField).last, '-15');
    await tester.tap(find.byType(Switch));
    await tester.tap(find.text('Save'));
    await tester.pumpAndSettle();
    final (id, body) = fake.saved.single;
    expect(id, _id);
    expect(body, {
      'name': 'Needs a phone',
      'match': 'all',
      'conditions': [
        {'field': _fieldKey, 'op': 'empty', 'value': null},
      ],
      'points': -15,
      'is_active': false,
    });
    expect(find.text('Left'), findsOneWidget);
    expect(leads.refreshes, 1, reason: 'loaded leads carry the old scores');
    expect(board.refreshes, 1);
  });

  testWidgets('a refused save stays and says why', (tester) async {
    final fake = await _pump(
      tester,
      const ScoringRuleScreen(),
      answer: RuleErrors(
        rows: {
          'name': 'Give it a name.',
          'conditions': 'Add at least one condition.',
          'points': 'Enter points other than 0.',
        },
      ),
    );
    final (leads, board) = _openLeads(tester, ScoringRuleScreen);
    await tester.tap(find.text('Save'));
    await tester.pumpAndSettle();
    expect(fake.saved.single.$1, isNull);
    expect(find.text('Give it a name.'), findsOneWidget);
    expect(find.text('Add at least one condition.'), findsOneWidget);
    expect(find.text('Enter points other than 0.'), findsOneWidget);
    expect(find.text('Left'), findsNothing);
    expect(leads.refreshes, 0);
    expect(board.refreshes, 0);
  });

  testWidgets('deleting asks first', (tester) async {
    final fake = await _pump(
      tester,
      const ScoringRuleScreen(ruleId: _id),
      rules: [_rule()],
    );
    final (leads, board) = _openLeads(tester, ScoringRuleScreen);
    await tester.tap(find.text('Delete rule'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Keep it'));
    await tester.pumpAndSettle();
    expect(fake.deleted, isEmpty);
    await tester.tap(find.text('Delete rule'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Delete permanently'));
    await tester.pumpAndSettle();
    expect(fake.deleted, [_id]);
    expect(leads.refreshes, 1);
    expect(board.refreshes, 1);
  });

  testWidgets('both screens fit a phone at a large font', (tester) async {
    await _pump(
      tester,
      const ScoringRuleScreen(ruleId: _id),
      rules: [_rule()],
      scale: 1.5,
    );
    expect(tester.takeException(), isNull);
    await tester.pumpWidget(const SizedBox());
    await _pump(
      tester,
      const ScoringRulesScreen(),
      rules: [_rule()],
      scale: 1.5,
    );
    expect(tester.takeException(), isNull);
  });

  test('points carry their sign', () {
    expect([pointsText(5), pointsText(-5)], ['+5', '\u22125']);
  });
}
