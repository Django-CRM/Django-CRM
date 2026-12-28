import 'dart:convert';

import 'package:bottle_crm/core/theme/theme.dart';
import 'package:bottle_crm/data/api/schema.g.dart' as api;
import 'package:bottle_crm/services/api_service.dart';
import 'package:bottle_crm/services/history_text.dart';
import 'package:bottle_crm/widgets/common/record_history.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;

const _record = '3f2b8c1e-5a4d-4e8b-9c3a-1d2e3f4a5b6c';

Map<String, dynamic> _entry(String id, String title) => {
  'id': id,
  'created_at': '2026-12-23T09:00:00Z',
  'actor': 'Maria',
  'source': 'person',
  'source_name': '',
  'changes': [
    {
      'field': 'title',
      'label': 'Title',
      'type': 'text',
      'old': null,
      'new': title,
    },
  ],
};

class _Client extends http.BaseClient {
  int status = 200;
  List<Map<String, dynamic>> entries = [_entry('1', 'Roof')];
  int? next;
  final List<Uri> asked = [];

  @override
  Future<http.StreamedResponse> send(http.BaseRequest request) async {
    asked.add(request.url);
    final later = request.url.queryParameters.containsKey('offset');
    return http.StreamedResponse(
      Stream.value(
        utf8.encode(
          jsonEncode({
            'results': later ? [_entry('2', 'Older')] : entries,
            'next': later ? null : next,
            'fields': [
              {'field': 'title', 'label': 'Title'},
              {'field': 'status', 'label': 'Status'},
            ],
          }),
        ),
      ),
      status,
      request: request,
    );
  }
}

late _Client _client;

Future<void> _pump(WidgetTester tester, {Object record = 'as loaded'}) async {
  await tester.pumpWidget(
    MaterialApp(
      theme: AppTheme.light,
      home: Scaffold(
        body: SingleChildScrollView(
          child: RecordHistory(
            object: 'lead',
            recordId: _record,
            record: record,
          ),
        ),
      ),
    ),
  );
  await tester.pumpAndSettle();
}

Future<void> _open(WidgetTester tester) async {
  await tester.tap(find.text('Change history'));
  await tester.pumpAndSettle();
}

void main() {
  setUp(() {
    _client = _Client();
    ApiService().setClientForTesting(_client);
  });

  testWidgets('asks only once it is opened, and shows who and what', (
    tester,
  ) async {
    await _pump(tester);
    expect(_client.asked, isEmpty);

    await _open(tester);

    expect(_client.asked.single.path, '/api/activities/history/lead/$_record/');
    expect(find.textContaining('Title  empty changed to Roof'), findsOneWidget);
    expect(find.textContaining('Maria · 23 December 2026'), findsOneWidget);
    expect(find.text('Show more'), findsNothing);
  });

  testWidgets('says so when there is nothing yet', (tester) async {
    _client.entries = [];
    await _pump(tester);
    await _open(tester);
    expect(find.text('No changes recorded yet.'), findsOneWidget);
  });

  testWidgets('can be tried again when it could not be loaded', (tester) async {
    _client.status = 500;
    await _pump(tester);
    await _open(tester);
    expect(find.text('Could not load the change history.'), findsOneWidget);

    _client.status = 200;
    await tester.tap(find.text('Retry'));
    await tester.pumpAndSettle();
    expect(find.textContaining('Roof'), findsOneWidget);
  });

  testWidgets('shows older changes under the newer ones', (tester) async {
    _client.next = 20;
    await _pump(tester);
    await _open(tester);
    await tester.tap(find.text('Show more'));
    await tester.pumpAndSettle();

    expect(_client.asked.last.queryParameters, {'offset': '20'});
    expect(find.textContaining('Roof'), findsOneWidget);
    expect(find.textContaining('Older'), findsOneWidget);
    expect(find.text('Show more'), findsNothing);
  });

  testWidgets('narrows to one field', (tester) async {
    await _pump(tester);
    await _open(tester);
    await tester.tap(find.text('All fields'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Status').last);
    await tester.pumpAndSettle();
    expect(_client.asked.last.queryParameters, {'field': 'status'});
  });

  testWidgets('asks again when the record is loaded again', (tester) async {
    await _pump(tester);
    await _open(tester);
    await _pump(tester);
    expect(_client.asked, hasLength(1));
    await _pump(tester, record: 'after an edit');
    expect(_client.asked, hasLength(2));
  });

  test('says who or what made a change', () {
    String by(String source, [String? actor = 'Maria']) => changedBy(
      api.HistoryEntry.fromJson({
        'actor': actor,
        'source': source,
        'source_name': 'Warm up',
      }),
    );
    expect(by('person'), 'Maria');
    expect(by('person', null), 'Someone who has left');
    expect(by('automation'), 'Automation: Warm up');
    expect(by('import'), 'Maria, by an import');
    expect(by('bulk'), 'Maria, in a bulk edit');
    expect(by('api'), 'Maria, through the API');
    expect(by('system', null), 'System');
  });

  test('reads each kind of value', () {
    expect(historyValue('text', null), 'empty');
    expect(historyValue('number', 0), '0');
    expect(historyValue('number', '1200.50'), '1200.50');
    expect(historyValue('boolean', false), 'No');
    expect(historyValue('date', '2027-01-31'), '31 January 2027');
    expect(historyValue('list', ['Ann', 'Bo']), 'Ann, Bo');
    expect(historyValue('list', null), 'empty');
  });
}
