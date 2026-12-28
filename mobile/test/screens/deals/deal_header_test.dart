import 'dart:convert';

import 'package:bottle_crm/config/api_config.dart';
import 'package:bottle_crm/core/theme/theme.dart';
import 'package:bottle_crm/screens/deals/deal_detail_screen.dart';
import 'package:bottle_crm/services/api_service.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

/// The deal page names the exact amount, and its tab bar covers none of the
/// header above it.
void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  Future<void> open(
    WidgetTester tester, {
    double scale = 1,
    List<String> tags = const [],
  }) async {
    tester.view.physicalSize = const Size(390, 844);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    ApiService().setClientForTesting(
      MockClient((request) async {
        final deal = Uri.parse('${ApiConfig.opportunities}d1/').path;
        if (request.url.path != deal) return http.Response('{}', 404);
        return http.Response(
          jsonEncode({
            'opportunity_obj': {
              'id': 'd1',
              'name': 'Blue Paper renewal',
              'stage': 'PROPOSAL',
              'amount': '1234.50',
              'currency': 'USD',
              'closed_on': '2020-01-01',
              'created_at': '2026-10-01T09:00:00Z',
              'tags': [
                for (final t in tags) {'id': t, 'name': t, 'color': 'blue'},
              ],
            },
          }),
          200,
        );
      }),
    );
    addTearDown(() => ApiService().setClientForTesting(http.Client()));
    await tester.pumpWidget(
      ProviderScope(
        child: MaterialApp(
          theme: AppTheme.light,
          builder: (context, child) => MediaQuery(
            data: MediaQuery.of(
              context,
            ).copyWith(textScaler: TextScaler.linear(scale)),
            child: child!,
          ),
          home: const DealDetailScreen(dealId: 'd1'),
        ),
      ),
    );
    await tester.pumpAndSettle();
  }

  testWidgets('the amount is exact, in the header and when closing', (
    tester,
  ) async {
    await open(tester);
    expect(find.text(r'$1,234.50'), findsNWidgets(2));

    await tester.tap(find.text('Closed Won'));
    await tester.pumpAndSettle();
    expect(find.textContaining(r'lock in $1,234.50'), findsOneWidget);
  });

  for (final scale in [1.0, 1.3, 1.6, 2.0]) {
    for (final tags in [
      <String>[],
      ['A long tag name', 'Another long tag', 'Third'],
    ]) {
      testWidgets('tabs cover nothing at text x$scale, ${tags.length} tags', (
        tester,
      ) async {
        await open(tester, scale: scale, tags: tags);
        final tabs = tester.getTopLeft(find.byType(TabBar)).dy;
        final stage = find.descendant(
          of: find.byType(FlexibleSpaceBar),
          matching: find.text('Proposal'),
        );
        expect(tester.getBottomLeft(stage).dy, lessThanOrEqualTo(tabs));
        expect(tester.takeException(), isNull);
      });
    }
  }
}
