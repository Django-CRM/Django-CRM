import 'dart:convert';

import 'package:bottle_crm/core/theme/theme.dart';
import 'package:bottle_crm/services/api_service.dart';
import 'package:bottle_crm/widgets/common/record_buttons.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;

const _record = '3f2b8c1e-5a4d-4e8b-9c3a-1d2e3f4a5b6c';
const _rule = '11111111-1111-1111-1111-111111111111';

class _Client extends http.BaseClient {
  List<Map<String, dynamic>> buttons = [];
  int listStatus = 200;
  int clickStatus = 200;
  String clickBody = '{"status": "done"}';
  final List<http.BaseRequest> lists = [];
  final List<String> clicks = [];

  @override
  Future<http.StreamedResponse> send(http.BaseRequest request) async {
    final body = utf8.decode(await request.finalize().toBytes());
    final click = request.url.path == '/api/automation/buttons/$_rule/click/';
    click ? clicks.add(body) : lists.add(request);
    return http.StreamedResponse(
      Stream.value(
        utf8.encode(click ? clickBody : jsonEncode({'results': buttons})),
      ),
      click ? clickStatus : listStatus,
      request: request,
    );
  }
}

late _Client _client;
late int _reloads;

Map<String, dynamic> _button({bool confirm = false, String? ask}) => {
  'id': _rule,
  'label': 'Qualify',
  'confirm': confirm,
  'ask': ask,
};

Future<void> _pump(WidgetTester tester, {Object record = 'as loaded'}) async {
  await tester.pumpWidget(
    MaterialApp(
      theme: AppTheme.light,
      home: Scaffold(
        body: RecordButtons(
          object: 'lead',
          recordId: _record,
          record: record,
          onDone: () async => _reloads++,
        ),
      ),
    ),
  );
  await tester.pumpAndSettle();
}

void main() {
  setUp(() {
    _client = _Client();
    _reloads = 0;
    ApiService().setClientForTesting(_client);
  });

  testWidgets('draws nothing without buttons or when they cannot be read', (
    tester,
  ) async {
    await _pump(tester);
    expect(find.byType(OutlinedButton), findsNothing);
    expect(_client.lists.single.url.queryParameters, {
      'object': 'lead',
      'record': _record,
    });

    _client
      ..buttons = [_button()]
      ..listStatus = 404;
    await _pump(tester, record: 'reloaded');
    expect(find.byType(OutlinedButton), findsNothing);
  });

  testWidgets('a tap runs it at once and reloads the screen', (tester) async {
    _client.buttons = [_button()];
    await _pump(tester);
    expect(
      tester.getSize(find.byType(OutlinedButton)).height,
      greaterThanOrEqualTo(44),
    );
    await tester.tap(find.text('Qualify'));
    await tester.pumpAndSettle();

    expect(jsonDecode(_client.clicks.single), {
      'record_id': _record,
      'answer': '',
    });
    expect(find.text('Qualify: done.'), findsOneWidget);
    expect(_reloads, 1);
  });

  testWidgets('asks for the answer first and will not send it empty', (
    tester,
  ) async {
    _client.buttons = [_button(ask: 'Reason')];
    await _pump(tester);
    await tester.tap(find.text('Qualify'));
    await tester.pumpAndSettle();
    final send = find.widgetWithText(FilledButton, 'Qualify');
    expect(tester.widget<FilledButton>(send).onPressed, isNull);

    await tester.enterText(find.byType(TextField), ' Budget ');
    await tester.pump();
    await tester.tap(send);
    await tester.pumpAndSettle();
    expect(jsonDecode(_client.clicks.single)['answer'], 'Budget');
  });

  testWidgets('cancelling a confirmation runs nothing', (tester) async {
    _client.buttons = [_button(confirm: true)];
    await _pump(tester);
    await tester.tap(find.text('Qualify'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Cancel'));
    await tester.pumpAndSettle();
    expect(_client.clicks, isEmpty);
    expect(_reloads, 0);
  });

  testWidgets('a refusal is shown in the server\'s words', (tester) async {
    _client
      ..buttons = [_button()]
      ..clickStatus = 409
      ..clickBody = '{"detail": "Needs an amount."}';
    await _pump(tester);
    await tester.tap(find.text('Qualify'));
    await tester.pumpAndSettle();
    expect(find.text('Needs an amount.'), findsOneWidget);
    expect(_reloads, 0);
  });

  testWidgets('asks again when the record is reloaded', (tester) async {
    await _pump(tester);
    _client.buttons = [_button()];
    await _pump(tester, record: 'reloaded');
    expect(find.text('Qualify'), findsOneWidget);
  });
}
