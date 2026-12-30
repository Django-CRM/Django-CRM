import 'dart:convert';

import 'package:bottle_crm/config/api_config.dart';
import 'package:bottle_crm/core/theme/theme.dart';
import 'package:bottle_crm/screens/leads/lead_detail_screen.dart';
import 'package:bottle_crm/services/api_service.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  final leadPath = Uri.parse('${ApiConfig.leads}l1/').path;
  final tagsPath = Uri.parse(ApiConfig.tags).path;
  const failure = 'Could not load the tags. Try again.';

  late http.Response tagsAnswer;
  late int asks;

  setUp(() {
    asks = 0;
    ApiService().setClientForTesting(
      MockClient((request) async {
        if (request.url.path == leadPath) {
          return http.Response(
            jsonEncode({
              'lead_obj': {
                'id': 'l1',
                'first_name': 'Maria',
                'last_name': 'Lopez',
                'status': 'assigned',
                'created_at': '2026-10-20T09:00:00Z',
              },
            }),
            200,
          );
        }
        if (request.url.path == tagsPath) {
          asks++;
          return tagsAnswer;
        }
        return http.Response('{}', 404);
      }),
    );
  });

  tearDown(() => ApiService().setClientForTesting(http.Client()));

  Future<void> open(WidgetTester tester) async {
    tester.view.devicePixelRatio = 1;
    tester.view.physicalSize = const Size(390, 844);
    addTearDown(tester.view.reset);
    await tester.pumpWidget(
      ProviderScope(
        child: MaterialApp(
          theme: AppTheme.light,
          home: const LeadDetailScreen(leadId: 'l1'),
        ),
      ),
    );
    await tester.pumpAndSettle();
  }

  Future<void> editTags(WidgetTester tester) async {
    await tester.tap(find.byIcon(LucideIcons.moreVertical));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Edit Tags'));
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 50));
  }

  testWidgets('tags that do not load offer "Try again", and the next tap asks '
      'again', (tester) async {
    tagsAnswer = http.Response('{}', 500);
    await open(tester);
    asks = 0;

    await editTags(tester);
    expect(find.text(failure), findsOneWidget);
    expect(asks, 1);

    tagsAnswer = http.Response(
      jsonEncode({
        'tags': [
          {'id': 't1', 'name': 'Hot', 'slug': 'hot', 'color': 'red'},
        ],
      }),
      200,
    );
    await tester.pumpAndSettle();
    await tester.pump(const Duration(seconds: 5));
    await tester.pumpAndSettle();
    expect(find.text(failure), findsNothing);
    await editTags(tester);
    await tester.pumpAndSettle();
    expect(asks, greaterThan(1));
    expect(find.text(failure), findsNothing);
    expect(find.text('Hot'), findsOneWidget);
  });

  testWidgets('an org with no tags is told so, not that they failed', (
    tester,
  ) async {
    tagsAnswer = http.Response('{"tags": []}', 200);
    await open(tester);

    await editTags(tester);

    expect(find.text('No tags defined for this org'), findsOneWidget);
    expect(find.text(failure), findsNothing);
  });
}
