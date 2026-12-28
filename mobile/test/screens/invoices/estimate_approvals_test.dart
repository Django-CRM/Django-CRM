import 'dart:convert';

import 'package:bottle_crm/core/theme/theme.dart';
import 'package:bottle_crm/data/models/lookup_models.dart';
import 'package:bottle_crm/providers/auth_provider.dart';
import 'package:bottle_crm/providers/lookup_provider.dart';
import 'package:bottle_crm/screens/invoices/estimate_approvals_screen.dart';
import 'package:bottle_crm/screens/invoices/estimates_list_screen.dart';
import 'package:bottle_crm/screens/settings/estimate_approval_rules_screen.dart';
import 'package:bottle_crm/services/api_service.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;

/// Answers GETs by path and records writes with their bodies.
class _Server extends http.BaseClient {
  _Server(this.gets);

  final Map<String, Object> gets;
  final List<(String, String, Object?)> writes = [];
  int writeStatus = 200;
  Object writeBody = const <String, dynamic>{};

  @override
  Future<http.StreamedResponse> send(http.BaseRequest request) async {
    final bytes = await request.finalize().toBytes();
    final p = request.url.path;
    var status = 200;
    Object body = const <String, dynamic>{};
    if (request.method == 'GET') {
      for (final e in gets.entries) {
        if (p.endsWith(e.key)) body = e.value;
      }
    } else {
      writes.add((
        request.method,
        p,
        bytes.isEmpty ? null : jsonDecode(utf8.decode(bytes)),
      ));
      status = writeStatus;
      body = writeBody;
    }
    return http.StreamedResponse(
      Stream.value(utf8.encode(jsonEncode(body))),
      status,
      request: request,
      headers: {'content-type': 'application/json'},
    );
  }
}

Map<String, dynamic> _approval(
  String id, {
  String state = 'pending',
  bool canAct = false,
  bool canCancel = false,
  bool isCurrent = true,
  String title = 'Website rebuild for the regional offices and the shop',
}) => {
  'id': id,
  'state': state,
  'rule': {'id': 'r1', 'name': 'Big discounts'},
  'estimate': {
    'id': 'e-$id',
    'title': title,
    'estimate_number': 'EST-$id',
    'account_name': 'Northwind Trading International',
    'total_amount': '12800.00',
    'currency': 'EUR',
    'discount_percent': '20.00',
  },
  'requested_by': {'id': 'p1', 'email': 'seller@example.com'},
  'approver': null,
  'note': 'They sign this week at this price',
  'decision_note': '',
  'is_current': isCurrent,
  'can_act': canAct,
  'can_cancel': canCancel,
};

Map<String, dynamic> _rule({bool active = true, List<Object>? approvers}) => {
  'id': 'r1',
  'name': 'Big discounts',
  'min_discount_percent': '15.00',
  'min_total': null,
  'currency': '',
  'approver_role': 'ADMIN',
  'approvers': approvers ?? [],
  'is_active': active,
  'pending_count': 2,
};

void main() {
  late _Server server;

  Future<void> pump(
    WidgetTester tester,
    Widget screen,
    Map<String, Object> gets, {
    double textScale = 1,
    bool admin = true,
  }) async {
    tester.view.devicePixelRatio = 3;
    tester.view.physicalSize = const Size(390 * 3, 844 * 3);
    tester.platformDispatcher.textScaleFactorTestValue = textScale;
    addTearDown(tester.view.reset);
    addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
    server = _Server(gets);
    ApiService().setClientForTesting(server);
    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          isOrgAdminProvider.overrideWithValue(admin),
          usersProvider.overrideWithValue(const [
            UserLookup(
              id: 'p2',
              email: 'sam@example.com',
              role: 'USER',
              isActive: true,
            ),
          ]),
        ],
        child: MaterialApp(theme: AppTheme.light, home: screen),
      ),
    );
    await tester.pumpAndSettle();
  }

  group('the approvals queue', () {
    Map<String, Object> queue(List<Object> rows) => {
      '/invoices/approvals/': {'approvals': rows},
    };

    for (final scale in [1.0, 1.6]) {
      testWidgets('fits 390px at text x$scale', (tester) async {
        await pump(
          tester,
          const EstimateApprovalsScreen(),
          queue([_approval('1', canAct: true, canCancel: true)]),
          textScale: scale,
        );
        expect(find.textContaining('20% off list price'), findsOneWidget);
        expect(tester.takeException(), isNull);
        expect(
          tester.getSize(find.widgetWithText(FilledButton, 'Approve')).height,
          greaterThanOrEqualTo(44),
        );
      });
    }

    testWidgets('puts the ones to decide first and offers what the server '
        'allows', (tester) async {
      await pump(
        tester,
        const EstimateApprovalsScreen(),
        queue([
          _approval('1', title: 'Theirs', canCancel: true),
          _approval('2', title: 'Mine', canAct: true),
          _approval('3', title: 'Done', state: 'approved'),
        ]),
      );
      expect(
        tester.getTopLeft(find.text('Mine')).dy,
        lessThan(tester.getTopLeft(find.text('Theirs')).dy),
      );
      expect(find.text('Approve'), findsOneWidget);
      expect(find.text('Withdraw'), findsOneWidget);
      expect(find.text('Done'), findsNothing);

      await tester.tap(find.text('Decided'));
      await tester.pumpAndSettle();
      expect(find.text('Done'), findsOneWidget);
      expect(find.text('Mine'), findsNothing);
      expect(find.text('Approve'), findsNothing);
    });

    testWidgets('approves, and shows a refusal in the server\'s words', (
      tester,
    ) async {
      await pump(
        tester,
        const EstimateApprovalsScreen(),
        queue([_approval('1', canAct: true)]),
      );
      server
        ..writeStatus = 409
        ..writeBody = {'error': true, 'message': 'The estimate changed'};
      await tester.tap(find.text('Approve'));
      await tester.pumpAndSettle();
      expect(
        server.writes.single.$2,
        endsWith('/invoices/approvals/1/approve/'),
      );
      expect(find.text('The estimate changed'), findsOneWidget);
    });

    testWidgets('a rejection needs a reason and sends it', (tester) async {
      await pump(
        tester,
        const EstimateApprovalsScreen(),
        queue([_approval('1', canAct: true)]),
      );
      await tester.tap(find.text('Reject'));
      await tester.pumpAndSettle();
      final confirm = find.descendant(
        of: find.byType(AlertDialog),
        matching: find.text('Reject'),
      );
      await tester.tap(confirm);
      await tester.pumpAndSettle();
      expect(server.writes, isEmpty);

      await tester.enterText(find.byType(TextField), 'Too low');
      await tester.pump();
      await tester.tap(confirm);
      await tester.pumpAndSettle();
      expect(
        server.writes.single.$2,
        endsWith('/invoices/approvals/1/reject/'),
      );
      expect(server.writes.single.$3, {'reason': 'Too low'});
    });
  });

  group('the estimates list', () {
    Map<String, Object> estimates(String state) => {
      '/invoices/estimates/': {
        'count': 1,
        'results': [
          {
            'id': 'e1',
            'estimate_number': 'EST-1',
            'title': 'Website',
            'status': 'Draft',
            'total_amount': '100.00',
            'currency': 'EUR',
            'approval': {
              'state': state,
              'rules': [
                {
                  'id': 'r1',
                  'name': 'Big discounts',
                  'state': state,
                  'reason': state == 'rejected' ? 'Too low' : '',
                },
              ],
            },
          },
        ],
      },
    };

    testWidgets('asks with the note, in place of Send', (tester) async {
      await pump(tester, const EstimatesListScreen(), estimates('needed'));
      expect(find.textContaining('Send'), findsNothing);
      expect(find.text('Raise an invoice'), findsNothing);

      await tester.tap(find.text('Ask for approval'));
      await tester.pumpAndSettle();
      expect(find.text('Covered by: Big discounts'), findsOneWidget);
      await tester.enterText(
        find.descendant(
          of: find.byType(AlertDialog),
          matching: find.byType(TextField),
        ),
        'Please',
      );
      await tester.tap(find.text('Ask'));
      await tester.pumpAndSettle();
      expect(
        server.writes.single.$2,
        endsWith('/invoices/estimates/e1/request-approval/'),
      );
      expect(server.writes.single.$3, {'note': 'Please'});
    });

    testWidgets('while waiting there is nothing to press', (tester) async {
      await pump(tester, const EstimatesListScreen(), estimates('pending'));
      expect(find.text('Waiting for approval'), findsOneWidget);
      expect(find.text('Ask for approval'), findsNothing);
      expect(find.text('Raise an invoice'), findsNothing);
    });

    testWidgets('a rejection shows why and can be asked again', (tester) async {
      await pump(tester, const EstimatesListScreen(), estimates('rejected'));
      expect(find.text('Not approved: “Too low”'), findsOneWidget);
      expect(find.text('Ask for approval'), findsOneWidget);
    });
  });

  group('the rules', () {
    Map<String, Object> rules([Map<String, dynamic>? rule]) => {
      '/invoices/approval-rules/': {
        'rules': [rule ?? _rule()],
      },
    };

    testWidgets('a member reads them and gets no controls', (tester) async {
      await pump(
        tester,
        const EstimateApprovalRulesScreen(),
        rules(),
        admin: false,
      );
      expect(find.text('Big discounts'), findsOneWidget);
      expect(find.text('Edit'), findsNothing);
      expect(find.byTooltip('New rule'), findsNothing);
    });

    for (final scale in [1.0, 1.6]) {
      testWidgets('the list and the form fit 390px at text x$scale', (
        tester,
      ) async {
        await pump(
          tester,
          const EstimateApprovalRulesScreen(),
          rules(),
          textScale: scale,
        );
        await tester.tap(find.text('Edit'));
        await tester.pumpAndSettle();
        expect(find.text('Edit Big discounts'), findsOneWidget);
        expect(tester.takeException(), isNull);
      });
    }

    testWidgets('saving keeps an approver the picker does not offer', (
      tester,
    ) async {
      await pump(
        tester,
        const EstimateApprovalRulesScreen(),
        rules(
          _rule(
            approvers: [
              {'id': 'gone', 'email': 'left@example.com'},
            ],
          ),
        ),
      );
      await tester.tap(find.text('Edit'));
      await tester.pumpAndSettle();
      await tester.ensureVisible(find.text('Save rule'));
      expect(find.text('left@example.com'), findsOneWidget);
      await tester.tap(find.text('Save rule'));
      await tester.pumpAndSettle();
      final (method, url, body) = server.writes.single;
      expect(method, 'PUT');
      expect(url, endsWith('/invoices/approval-rules/r1/'));
      expect((body! as Map)['approver_ids'], ['gone']);
      expect((body as Map)['min_discount_percent'], '15');
    });

    testWidgets('a refused save stays open with the reason', (tester) async {
      await pump(tester, const EstimateApprovalRulesScreen(), rules());
      server
        ..writeStatus = 400
        ..writeBody = {
          'error': true,
          'errors': {
            'name': ['Another rule has this name'],
          },
        };
      await tester.tap(find.text('Edit'));
      await tester.pumpAndSettle();
      await tester.ensureVisible(find.text('Save rule'));
      await tester.tap(find.text('Save rule'));
      await tester.pumpAndSettle();
      expect(find.text('Another rule has this name'), findsOneWidget);
      expect(find.text('Save rule'), findsOneWidget);
    });

    testWidgets('deleting a used rule says it was turned off', (tester) async {
      await pump(tester, const EstimateApprovalRulesScreen(), rules());
      server.writeBody = {'id': 'r1', 'is_active': false};
      await tester.tap(find.text('Delete'));
      await tester.pumpAndSettle();
      await tester.tap(
        find.descendant(
          of: find.byType(AlertDialog),
          matching: find.text('Delete'),
        ),
      );
      await tester.pumpAndSettle();
      expect(server.writes.single.$1, 'DELETE');
      expect(find.textContaining('turned off instead'), findsWidgets);
    });

    testWidgets('turning one off sends only that', (tester) async {
      await pump(tester, const EstimateApprovalRulesScreen(), rules());
      await tester.tap(find.text('Turn off'));
      await tester.pumpAndSettle();
      expect(server.writes.single.$3, {'is_active': false});
    });
  });
}
