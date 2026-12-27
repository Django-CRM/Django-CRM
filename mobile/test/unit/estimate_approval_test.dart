import 'package:bottle_crm/data/models/app_notification.dart';
import 'package:bottle_crm/data/models/estimate.dart';
import 'package:bottle_crm/data/models/estimate_approval.dart';
import 'package:bottle_crm/routes/app_routes.dart';
import 'package:flutter_test/flutter_test.dart';

Estimate _estimate(Map<String, dynamic>? approval, {String status = 'Draft'}) =>
    Estimate.fromJson({
      'id': 'e1',
      'estimate_number': 'EST-1',
      'title': 'Website',
      'status': status,
      'approval': approval,
    });

Map<String, dynamic> _standing(String state, [String reason = '']) => {
  'state': state,
  'rules': [
    {'id': 'r1', 'name': 'Big discounts', 'state': state, 'reason': reason},
  ],
};

void main() {
  group('an estimate and its approvals', () {
    test('no rule covers it: it sends and converts as before', () {
      final e = _estimate(null);
      expect(e.missingApproval, isNull);
      expect((e.canSend, e.canConvert), (true, true));
    });

    test('approved: it sends and converts', () {
      final e = _estimate(_standing('approved'));
      expect(e.missingApproval, isNull);
      expect((e.canSend, e.canConvert), (true, true));
    });

    for (final state in ['needed', 'pending', 'rejected']) {
      test('$state: neither is offered, since the server refuses both', () {
        final e = _estimate(_standing(state));
        expect((e.canSend, e.canConvert), (false, false));
        expect(e.missingApproval!.canAsk, state != 'pending');
      });
    }

    test('only the rules not approved yet are named, with the reason', () {
      final standing = _estimate({
        'state': 'rejected',
        'rules': [
          {'id': 'a', 'name': 'Large', 'state': 'approved', 'reason': ''},
          {'id': 'b', 'name': 'Discount', 'state': 'rejected', 'reason': 'No'},
        ],
      }).missingApproval!;
      expect(standing.openRules, ['Discount']);
      expect(standing.reason, 'No');
    });
  });

  group('the rule form', () {
    Map<String, dynamic> body({String discount = '', String total = ''}) =>
        estimateRulePayload(
          name: ' Big ',
          minDiscountPercent: discount,
          minTotal: total,
          currency: 'EUR',
          approverRole: 'ADMIN',
          approverIds: ['p1'],
        );

    test(
      'a blank condition is sent as null, and no currency without a total',
      () {
        expect(body(), {
          'name': 'Big',
          'min_discount_percent': null,
          'min_total': null,
          'currency': '',
          'approver_role': 'ADMIN',
          'approver_ids': ['p1'],
        });
        expect(body(total: '500')['currency'], 'EUR');
      },
    );

    String? problem(String name, String discount, String total) =>
        estimateRuleProblem(
          name: name,
          minDiscountPercent: discount,
          minTotal: total,
        );

    test('refuses what the server would', () {
      expect(problem(' ', '', ''), isNotNull);
      expect(problem('A', '0', ''), isNotNull);
      expect(problem('A', '101', ''), isNotNull);
      expect(problem('A', '1.2.3', ''), isNotNull);
      expect(problem('A', '', '0'), isNotNull);
      expect(problem('A', '100', '0.01'), isNull);
      expect(problem('A', '', ''), isNull);
    });
  });

  test('a rule reads as a sentence', () {
    EstimateApprovalRule rule(String? discount, String? total) =>
        EstimateApprovalRule.fromJson({
          'id': 'r',
          'name': 'R',
          'min_discount_percent': discount,
          'min_total': total,
          'currency': 'EUR',
          'approver_role': 'MANAGER',
          'approvers': [
            {'id': 'p', 'email': 'sam@example.com'},
          ],
        });
    expect(rule(null, null).covers, 'Every estimate');
    expect(
      rule('12.50', '500.00').covers,
      'Estimates with a discount of 12.5% or more and a total of EUR 500.00 '
      'or more',
    );
    expect(
      rule(null, null).approvedBy,
      'a manager of their team or sam@example.com',
    );
    expect(percentLabel(100), '100%');
    expect(percentLabel(20), '20%');
  });

  test('a request with no can_act or is_current offers nothing', () {
    final a = EstimateApproval.fromJson({'id': 'a', 'state': 'pending'});
    expect((a.canAct, a.canCancel, a.isCurrent), (false, false, false));
  });

  group('notifications', () {
    AppNotification note(String verb) => AppNotification.fromJson({
      'id': 'n',
      'verb': verb,
      'link': '/invoices/approvals',
      'data': {'estimate_number': 'EST-1'},
      'created_at': '2026-12-27T10:00:00Z',
    });

    test('each verb has its sentence and opens the approvals', () {
      final asked = note('estimate.approval_requested');
      expect(asked.isKnownVerb, isTrue);
      expect(
        asked.approvalText,
        endsWith('asked you to approve estimate EST-1'),
      );
      expect(
        note('estimate.approval_approved').approvalText,
        endsWith('approved estimate EST-1'),
      );
      expect(
        note('estimate.approval_rejected').approvalText,
        endsWith('did not approve estimate EST-1'),
      );
      expect(asked.destinationPath, AppRoutes.estimateApprovals);
      expect(note('estimate.accepted').approvalText, isNull);
    });
  });
}
