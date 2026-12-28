import 'package:bottle_crm/core/theme/theme.dart';
import 'package:bottle_crm/data/api/schema.g.dart' as api;
import 'package:bottle_crm/data/models/custom_field_definition.dart';
import 'package:bottle_crm/providers/org_modules_provider.dart';
import 'package:bottle_crm/providers/settings_provider.dart';
import 'package:bottle_crm/screens/settings/custom_field_form_sheet.dart';
import 'package:bottle_crm/widgets/forms/custom_fields_section.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

const _double = CustomFieldDefinition(
  id: 'f1',
  targetModel: 'Account',
  key: 'double',
  label: 'Double',
  fieldType: CustomFieldType.number,
  formula: '{annual_revenue} * 2',
);

const _hours = CustomFieldDefinition(
  id: 'f2',
  targetModel: 'Account',
  key: 'hours',
  label: 'Hours',
  fieldType: CustomFieldType.number,
);

void main() {
  /// Opens the sheet; [answers] are what the server refuses, one per save.
  Future<List<Map<String, dynamic>>> open(
    WidgetTester tester, {
    CustomFieldDefinition? existing,
    List<String?> answers = const [null],
  }) async {
    tester.view.physicalSize = const Size(390, 844);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    final sent = <Map<String, dynamic>>[];
    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          moduleOnProvider.overrideWith((ref, module) => true),
          formulaFieldsProvider.overrideWith(
            (ref) async => [
              api.FormulaField.fromJson(const {
                'target_model': 'Account',
                'key': 'annual_revenue',
                'label': 'Annual revenue',
                'type': 'number',
                'values': [],
              }),
              api.FormulaField.fromJson(const {
                'target_model': 'Lead',
                'key': 'status',
                'label': 'Status',
                'type': 'text',
                'values': ['assigned'],
              }),
            ],
          ),
        ],
        child: MaterialApp(
          theme: AppTheme.light,
          home: Builder(
            builder: (context) => TextButton(
              onPressed: () => showCustomFieldFormSheet(
                context,
                existing,
                onSave: (body) async {
                  sent.add(body);
                  return answers[sent.length - 1];
                },
              ),
              child: const Text('open'),
            ),
          ),
        ),
      ),
    );
    await tester.tap(find.text('open'));
    await tester.pumpAndSettle();
    return sent;
  }

  Future<void> save(WidgetTester tester, String label) async {
    await tester.ensureVisible(find.text(label));
    await tester.tap(find.text(label));
    await tester.pumpAndSettle();
  }

  testWidgets('a refused formula stays in the sheet with the reason', (
    tester,
  ) async {
    final sent = await open(tester, answers: ['There is no field.', null]);
    await tester.enterText(find.widgetWithText(TextField, 'Label'), 'Double');
    await tester.tap(find.text('Text').last);
    await tester.pumpAndSettle();
    await tester.tap(find.text('Calculated (formula)').last);
    await tester.pumpAndSettle();
    expect(find.text('Required'), findsNothing);

    await save(tester, 'Add field');
    expect(find.text('Write the formula.'), findsOneWidget);
    expect(sent, isEmpty);

    await tester.ensureVisible(find.text('Add a field'));
    await tester.tap(find.text('Add a field'));
    await tester.pumpAndSettle();
    expect(find.text('Status'), findsNothing, reason: 'a lead field');
    await tester.tap(find.text('Annual revenue'));
    await tester.pumpAndSettle();
    expect(find.text('{annual_revenue}'), findsOneWidget);

    await save(tester, 'Add field');
    expect(find.text('There is no field.'), findsOneWidget);
    expect(find.text('{annual_revenue}'), findsOneWidget);
    expect(sent.single['formula'], '{annual_revenue}');
    expect(sent.single['is_required'], false);
    expect(sent.single.containsKey('field_type'), isFalse);

    await save(tester, 'Add field');
    expect(find.text('New custom field'), findsNothing);
    expect(tester.takeException(), isNull);
  });

  testWidgets('editing one shows its formula and its type', (tester) async {
    final sent = await open(tester, existing: _double);
    expect(find.text('Calculated number'), findsOneWidget);
    await tester.enterText(
      find.widgetWithText(TextField, 'Formula'),
      '{annual_revenue} * 3',
    );
    await save(tester, 'Save field');
    expect(sent.single['formula'], '{annual_revenue} * 3');
  });

  testWidgets('a plain field sends no formula', (tester) async {
    final sent = await open(tester, existing: _hours);
    expect(find.widgetWithText(TextField, 'Formula'), findsNothing);
    await save(tester, 'Save field');
    expect(sent.single.containsKey('formula'), isFalse);
  });

  Future<void> form(
    WidgetTester tester,
    List<CustomFieldDefinition> definitions,
  ) => tester.pumpWidget(
    ProviderScope(
      child: MaterialApp(
        theme: AppTheme.light,
        home: Scaffold(
          body: CustomFieldsSection(
            definitions: definitions,
            values: const {},
            errors: const {},
            onChanged: (_, _) {},
          ),
        ),
      ),
    ),
  );

  testWidgets('a record form asks for typed fields only', (tester) async {
    await form(tester, const [_hours, _double]);
    expect(find.textContaining('Hours'), findsWidgets);
    expect(find.textContaining('Double'), findsNothing);
    await form(tester, const [_double]);
    expect(find.text('Custom fields'), findsNothing);
  });

  test('an unticked calculated box is not sent as false', () {
    const box = CustomFieldDefinition(
      id: 'f3',
      targetModel: 'Account',
      key: 'late',
      label: 'Late',
      fieldType: CustomFieldType.checkbox,
      formula: '{hours} > 40',
    );
    expect(sendableCustomFields(const [_hours, box], const {}), isEmpty);
  });
}
