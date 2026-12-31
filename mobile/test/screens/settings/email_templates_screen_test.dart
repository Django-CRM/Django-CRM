import 'dart:convert';

import 'package:bottle_crm/config/api_config.dart';
import 'package:bottle_crm/core/theme/theme.dart';
import 'package:bottle_crm/screens/settings/email_templates_screen.dart';
import 'package:bottle_crm/services/api_service.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

Map<String, dynamic> _template(String id, {bool mine = true}) => {
  'id': id,
  'name': 'Template $id',
  'subject': 'Hello from %org_name%',
  'body': 'Hi %first_name%,\n\nA message.',
  'shared': !mine,
  'can_edit': mine,
  'filled': null,
};

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  late List<http.Request> sent;
  late List<Map<String, dynamic>> rows;
  late bool canShare;
  late http.Response Function() onSave;

  setUp(() {
    sent = [];
    rows = [_template('t1'), _template('t2', mine: false)];
    canShare = false;
    onSave = () => http.Response('{"id": "new"}', 201);
    ApiService().setClientForTesting(
      MockClient((request) async {
        if (request.method != 'GET') {
          sent.add(request);
          return request.method == 'DELETE' ? http.Response('', 204) : onSave();
        }
        return http.Response(
          jsonEncode({
            'results': rows,
            'fields': [
              {'token': '%first_name%', 'resolves': 'Their first name'},
            ],
            'can_share': canShare,
          }),
          200,
        );
      }),
    );
  });

  tearDown(() => ApiService().setClientForTesting(http.Client()));

  Future<void> open(WidgetTester tester, {double textScale = 1}) async {
    tester.view.devicePixelRatio = 3;
    tester.view.physicalSize = const Size(390 * 3, 844 * 3);
    tester.platformDispatcher.textScaleFactorTestValue = textScale;
    addTearDown(tester.view.reset);
    addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
    await tester.pumpWidget(
      ProviderScope(
        child: MaterialApp(
          theme: AppTheme.light,
          home: const EmailTemplatesScreen(),
        ),
      ),
    );
    await tester.pumpAndSettle();
  }

  Future<void> save(WidgetTester tester) async {
    await tester.ensureVisible(find.text('Save template'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Save template'));
    await tester.pumpAndSettle();
  }

  testWidgets('offers changes only where the server allows them', (
    tester,
  ) async {
    await open(tester, textScale: 1.3);
    expect(tester.takeException(), isNull);
    expect(find.text('Template t2'), findsOneWidget);
    expect(find.text('Edit'), findsOneWidget);
    expect(find.text('Delete'), findsOneWidget);
  });

  testWidgets('writes one, adding a field with a tap', (tester) async {
    rows = [];
    await open(tester);
    await tester.tap(find.text('Write a template'));
    await tester.pumpAndSettle();
    expect(find.text('Share with everyone'), findsNothing);
    await tester.enterText(find.byType(TextField).at(0), 'Hello');
    await tester.enterText(find.byType(TextField).at(2), 'Hi ');
    await tester.ensureVisible(find.text('Their first name'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Their first name'));
    await save(tester);
    expect(jsonDecode(sent.single.body), {
      'name': 'Hello',
      'subject': '',
      'body': 'Hi %first_name%',
      'shared': false,
    });
    expect(find.text('Template saved'), findsOneWidget);
  });

  testWidgets('a refusal keeps what was typed', (tester) async {
    canShare = true;
    onSave = () => http.Response(
      jsonEncode({
        'body': ['%nope% cannot be filled in. Check the spelling.'],
      }),
      400,
    );
    await open(tester);
    await tester.tap(find.text('Edit'));
    await tester.pumpAndSettle();
    expect(find.text('Share with everyone'), findsOneWidget);
    await tester.enterText(find.byType(TextField).at(2), 'Hi %nope%');
    await save(tester);
    expect(sent.single.method, 'PATCH');
    expect(find.textContaining('cannot be filled in'), findsOneWidget);
    expect(find.text('Hi %nope%'), findsOneWidget);
  });

  testWidgets('deleting asks first', (tester) async {
    await open(tester);
    await tester.tap(find.text('Delete'));
    await tester.pumpAndSettle();
    expect(sent, isEmpty);
    await tester.tap(find.text('Delete').last);
    await tester.pumpAndSettle();
    expect(sent.single.method, 'DELETE');
    expect(sent.single.url.toString(), ApiConfig.emailTemplate('t1'));
  });
}
