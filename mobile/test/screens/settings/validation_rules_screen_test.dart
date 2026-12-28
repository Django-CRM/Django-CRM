import 'package:bottle_crm/core/theme/theme.dart';
import 'package:bottle_crm/data/models/validation_rule.dart';
import 'package:bottle_crm/providers/validation_rules_provider.dart';
import 'package:bottle_crm/screens/settings/automation/validation_rule_screen.dart';
import 'package:bottle_crm/screens/settings/automation/validation_rules_screen.dart';
import 'package:bottle_crm/services/automation_text.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';

import '../../support/automation_fixtures.dart';

const _id = '11111111-1111-4111-8111-111111111111';

final _objectKey = validationObjects(autoCatalogue).first.key;
final _fieldKey = validationObjects(autoCatalogue).first.fields.first.key;

ValidationRule _rule({bool active = true, String? problem}) =>
    ValidationRule.fromJson({
      'id': _id,
      'name': 'Needs a phone',
      'object_key': _objectKey,
      'match': 'all',
      'conditions': [
        {'field': _fieldKey, 'op': 'empty', 'value': null},
      ],
      'message': 'Add a phone number.',
      'field': _fieldKey,
      'is_active': active,
      'problem': problem,
    });

class _FakeApi extends ValidationRulesApi {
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

Future<_FakeApi> _pump(
  WidgetTester tester,
  Widget screen, {
  bool admin = true,
  List<ValidationRule> rules = const [],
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
        validationRulesProvider.overrideWith((ref) async => rules),
        validationRulesApiProvider.overrideWithValue(fake),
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
      const ValidationRulesScreen(),
      rules: [
        _rule(),
        _rule(active: false),
        _rule(problem: 'This field is not available.'),
      ],
    );
    expect(find.text('Needs a phone'), findsNWidgets(3));
    expect(find.textContaining(', On'), findsOneWidget);
    expect(find.textContaining(', Off'), findsOneWidget);
    expect(find.textContaining(', Not checked'), findsOneWidget);
  });

  testWidgets('a member is told it is for admins', (tester) async {
    for (final screen in const [
      ValidationRulesScreen(),
      ValidationRuleScreen(),
    ]) {
      await _pump(tester, screen, admin: false);
      expect(find.textContaining('Only an organization admin'), findsOneWidget);
      expect(find.byTooltip('New rule'), findsNothing);
      await tester.pumpWidget(const SizedBox());
    }
  });

  testWidgets('an edit sends the whole rule but its record type', (
    tester,
  ) async {
    final fake = await _pump(
      tester,
      const ValidationRuleScreen(ruleId: _id),
      rules: [_rule()],
    );
    await tester.enterText(find.byType(TextField).last, 'Phone, please.');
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
      'message': 'Phone, please.',
      'field': _fieldKey,
      'is_active': false,
    });
    expect(find.text('Left'), findsOneWidget);
  });

  testWidgets('a refused save stays and says why', (tester) async {
    final fake = await _pump(
      tester,
      const ValidationRuleScreen(),
      answer: RuleErrors(
        rows: {
          'name': 'Give it a name.',
          'conditions': 'Add at least one condition.',
        },
      ),
    );
    await tester.tap(find.text('Save'));
    await tester.pumpAndSettle();
    expect(fake.saved.single.$1, isNull);
    expect(fake.saved.single.$2['object_key'], _objectKey);
    expect(find.text('Give it a name.'), findsOneWidget);
    expect(find.text('Add at least one condition.'), findsOneWidget);
    expect(find.text('Left'), findsNothing);
  });

  testWidgets('deleting asks first', (tester) async {
    final fake = await _pump(
      tester,
      const ValidationRuleScreen(ruleId: _id),
      rules: [_rule()],
    );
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
  });

  testWidgets('a rule whose field is gone still opens', (tester) async {
    final gone = ValidationRule(
      id: _id,
      name: 'Old',
      objectKey: _objectKey,
      field: 'custom_fields.gone',
      problem: 'This field is not available.',
    );
    await _pump(tester, const ValidationRuleScreen(ruleId: _id), rules: [gone]);
    expect(find.textContaining('skipped until it is fixed'), findsOneWidget);
    expect(find.text('A field that is no longer available'), findsOneWidget);
  });

  testWidgets('both screens fit a phone at a large font', (tester) async {
    await _pump(
      tester,
      const ValidationRuleScreen(ruleId: _id),
      rules: [_rule()],
      scale: 1.5,
    );
    expect(tester.takeException(), isNull);
    await tester.pumpWidget(const SizedBox());
    await _pump(
      tester,
      const ValidationRulesScreen(),
      rules: [_rule()],
      scale: 1.5,
    );
    expect(tester.takeException(), isNull);
  });

  test('people fields and custom objects are not offered', () {
    final objects = validationObjects(autoCatalogue);
    expect(objects.where((o) => o.key.startsWith('obj:')), isEmpty);
    expect(
      objects.expand((o) => o.fields).where((f) => f.type == 'people'),
      isEmpty,
    );
  });
}
