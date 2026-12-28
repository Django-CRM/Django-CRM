import 'dart:convert';

import 'package:bottle_crm/core/theme/theme.dart';
import 'package:bottle_crm/config/api_config.dart';
import 'package:bottle_crm/providers/interactions_provider.dart';
import 'package:bottle_crm/screens/leads/lead_detail_screen.dart';
import 'package:bottle_crm/services/api_service.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

const _baseLead = {
  'id': 'l1',
  'first_name': 'Maria',
  'last_name': 'Lopez',
  'email': 'maria@example.com',
  'company_name': 'Harbour Homes',
  'status': 'assigned',
  'created_at': '2026-10-20T09:00:00Z',
};

/// Shows how long a lead has waited or how fast it was answered inside the
/// Dates card on the mobile lead detail screen (#1049).
void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  final leadPath = Uri.parse('${ApiConfig.leads}l1/').path;
  final interactionsPath = Uri.parse(ApiConfig.interactions).path;
  final now = DateTime.utc(2026, 10, 24, 10, 0);

  late Map<String, dynamic> leadPayload;

  setUp(() {
    leadPayload = Map<String, dynamic>.from(_baseLead);
    ApiService().setClientForTesting(
      MockClient((request) async {
        if (request.method == 'GET' && request.url.path == leadPath) {
          return http.Response(jsonEncode({'lead_obj': leadPayload}), 200);
        }
        if (request.method == 'GET' && request.url.path == interactionsPath) {
          return http.Response(
            jsonEncode({'interactions': [], 'count': 0}),
            200,
          );
        }
        return http.Response('{}', 404);
      }),
    );
  });

  tearDown(() => ApiService().setClientForTesting(http.Client()));

  Future<void> open(WidgetTester tester) async {
    await tester.pumpWidget(
      ProviderScope(
        overrides: [clockProvider.overrideWithValue(() => now)],
        child: MaterialApp(
          theme: AppTheme.light,
          home: LeadDetailScreen(leadId: 'l1'),
        ),
      ),
    );
    await tester.pumpAndSettle();
  }

  testWidgets('waiting lead shows WAITING duration and no FIRST REPLY', (
    tester,
  ) async {
    final waitingSince = now.subtract(const Duration(hours: 26, minutes: 40));
    leadPayload = {
      ..._baseLead,
      'is_unanswered': true,
      'waiting_since': waitingSince.toIso8601String(),
    };

    await open(tester);

    expect(find.text('Dates'), findsOneWidget);
    expect(find.text('WAITING'), findsOneWidget);
    expect(find.text('1 d 2 h'), findsOneWidget);
    expect(find.text('FIRST REPLY'), findsNothing);
  });

  testWidgets('answered lead shows FIRST REPLY with responder and no WAITING', (
    tester,
  ) async {
    leadPayload = {
      ..._baseLead,
      'first_response_at': '2026-10-20T09:14:00Z',
      'first_response_by_details': {'id': 'p1', 'name': 'Alexandra Lopez'},
    };

    await open(tester);

    expect(find.text('Dates'), findsOneWidget);
    expect(find.text('FIRST REPLY'), findsOneWidget);
    expect(find.text('14 min by Alexandra Lopez'), findsOneWidget);
    expect(find.text('WAITING'), findsNothing);
  });

  testWidgets('lead with neither shows Dates card without WAITING or FIRST '
      'REPLY', (tester) async {
    leadPayload = {..._baseLead, 'last_contacted': '2026-10-21T12:00:00Z'};

    await open(tester);

    expect(find.text('Dates'), findsOneWidget);
    expect(find.text('LAST CONTACT'), findsOneWidget);
    expect(find.text('WAITING'), findsNothing);
    expect(find.text('FIRST REPLY'), findsNothing);
  });
}
