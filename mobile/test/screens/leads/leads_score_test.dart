import 'dart:convert';

import 'package:bottle_crm/core/theme/theme.dart';
import 'package:bottle_crm/config/api_config.dart';
import 'package:bottle_crm/screens/leads/leads_list_screen.dart';
import 'package:bottle_crm/services/api_service.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

/// The Best score order on the leads list, offered only while a scoring rule
/// counts.
void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  final leadsPath = Uri.parse(ApiConfig.leads).path;
  late List<Map<String, String>> asked;

  Future<void> open(WidgetTester tester, {required bool scoring}) async {
    asked = [];
    ApiService().setClientForTesting(
      MockClient((request) async {
        if (request.url.path != leadsPath) return http.Response('{}', 404);
        asked.add(request.url.queryParameters);
        return http.Response(
          jsonEncode({
            'open_leads': {
              'open_leads': [
                {
                  'id': 'l1',
                  'first_name': 'Maria',
                  'last_name': 'Lopez',
                  'status': 'assigned',
                  'created_at': '2026-10-01T09:00:00Z',
                  'score': scoring ? 35 : null,
                },
              ],
              'leads_count': 1,
            },
            'close_leads': {'close_leads': [], 'leads_count': 0},
            'scoring': scoring,
          }),
          200,
        );
      }),
    );
    addTearDown(() => ApiService().setClientForTesting(http.Client()));
    await tester.pumpWidget(
      ProviderScope(
        child: MaterialApp(theme: AppTheme.light, home: LeadsListScreen()),
      ),
    );
    await tester.pumpAndSettle();
  }

  testWidgets('the chip asks for the best first, and again to stop', (
    tester,
  ) async {
    await open(tester, scoring: true);
    expect(find.text('Score 35'), findsOneWidget);
    expect(asked.last.containsKey('sort'), isFalse);
    await tester.tap(find.text('Best score'));
    await tester.pumpAndSettle();
    expect(asked.last['sort'], 'score');
    await tester.tap(find.text('Best score'));
    await tester.pumpAndSettle();
    expect(asked.last.containsKey('sort'), isFalse);
  });

  testWidgets('without scoring there is no chip and no score', (tester) async {
    await open(tester, scoring: false);
    expect(find.text('Maria Lopez'), findsOneWidget);
    expect(find.text('Best score'), findsNothing);
    expect(find.textContaining('Score'), findsNothing);
  });
}
