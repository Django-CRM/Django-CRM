/// Estimate approvals: where an unsent estimate stands, the requests in the
/// queue, and the rules that ask for them (`backend/invoices/approvals.py`).
///
/// Who may decide or withdraw a request is the server's answer on each row
/// and is never worked out here.
library;

import '../api/schema.g.dart' as api;
import 'approval.dart' show ApprovalState;
import 'deal.dart' show Currency;
import 'lookup_models.dart';

/// What an estimate still needs before it can be sent. The row carries null
/// when no rule covers it or the client already has it.
class EstimateStanding {
  const EstimateStanding({
    required this.state,
    this.openRules = const [],
    this.reason = '',
  });

  /// `needed`, `pending`, `rejected` or `approved`.
  final String state;

  /// The rules not approved yet, by name.
  final List<String> openRules;

  /// Why it was rejected.
  final String reason;

  bool get isApproved => state == 'approved';
  bool get canAsk => state == 'needed' || state == 'rejected';

  String get label => switch (state) {
    'pending' => 'Waiting for approval',
    'rejected' => 'Not approved',
    'approved' => 'Approved',
    _ => 'Needs approval',
  };

  /// Reads an `EstimateStanding`.
  static EstimateStanding? fromApi(api.EstimateStanding? w) {
    if (w == null) return null;
    final rules = w.rules ?? const <api.EstimateStandingRule>[];
    return EstimateStanding(
      state: w.state ?? 'needed',
      openRules: [
        for (final r in rules)
          if (r.state != 'approved') r.name ?? '',
      ],
      reason:
          [
            for (final r in rules)
              if (r.state == 'rejected') r.reason ?? '',
          ].firstOrNull ??
          '',
    );
  }
}

/// One request, with the figures to decide on: an approver need not be able
/// to open the estimate.
class EstimateApproval {
  const EstimateApproval({
    required this.id,
    required this.state,
    this.title = '',
    this.estimateNumber = '',
    this.accountName,
    this.total = 0,
    this.currency,
    this.discountPercent = 0,
    this.ruleName = '',
    this.requestedBy,
    this.approver,
    this.note = '',
    this.decisionNote = '',
    this.isCurrent = true,
    this.canAct = false,
    this.canCancel = false,
  });

  final String id;
  final ApprovalState state;
  final String title;
  final String estimateNumber;
  final String? accountName;
  final double total;
  final String? currency;
  final double discountPercent;
  final String ruleName;
  final String? requestedBy;
  final String? approver;
  final String note;
  final String decisionNote;

  /// False once the prices changed after the request; it cannot be approved.
  final bool isCurrent;
  final bool canAct;
  final bool canCancel;

  Currency get currencyInfo => Currency.fromString(currency);

  String get discountText => discountPercent > 0
      ? '${percentLabel(discountPercent)} off list price'
      : 'No discount';

  /// Reads an `EstimateApproval`.
  factory EstimateApproval.fromJson(Map<String, dynamic> json) {
    final w = api.EstimateApproval.fromJson(json);
    final e = w.estimate;
    return EstimateApproval(
      id: w.id ?? '',
      state: ApprovalState.fromString(w.state),
      title: e?.title ?? '',
      estimateNumber: e?.estimateNumber ?? '',
      accountName: e?.accountName,
      total: double.tryParse(e?.totalAmount ?? '') ?? 0,
      currency: e?.currency,
      discountPercent: double.tryParse(e?.discountPercent ?? '') ?? 0,
      ruleName: w.rule?.name ?? '',
      requestedBy: w.requestedBy?.email,
      approver: w.approver?.email,
      note: w.note ?? '',
      decisionNote: w.decisionNote ?? '',
      isCurrent: w.isCurrent ?? false,
      canAct: w.canAct ?? false,
      canCancel: w.canCancel ?? false,
    );
  }
}

/// `20.00` as `20%`, `12.50` as `12.5%`.
String percentLabel(double value) {
  final text = value.toStringAsFixed(2).replaceFirst(RegExp(r'\.?0+$'), '');
  return '$text%';
}

class EstimateApprovalRule {
  const EstimateApprovalRule({
    required this.id,
    this.name = '',
    this.minDiscountPercent,
    this.minTotal,
    this.currency = '',
    this.approverRole = 'ADMIN',
    this.approvers = const [],
    this.isActive = true,
    this.pendingCount = 0,
  });

  final String id;
  final String name;
  final double? minDiscountPercent;
  final double? minTotal;
  final String currency;
  final String approverRole;
  final List<UserLookup> approvers;
  final bool isActive;
  final int pendingCount;

  /// What it covers, as the web's `ruleText` writes it.
  String get covers {
    final when = [
      if (minDiscountPercent != null)
        'a discount of ${percentLabel(minDiscountPercent!)} or more',
      if (minTotal != null)
        'a total of $currency ${minTotal!.toStringAsFixed(2)} or more',
    ];
    return when.isEmpty
        ? 'Every estimate'
        : 'Estimates with ${when.join(' and ')}';
  }

  String get approvedBy => [
    approverRole == 'MANAGER' ? 'a manager of their team' : 'any admin',
    for (final person in approvers) person.email,
  ].join(' or ');

  /// Reads an `EstimateApprovalRule`.
  factory EstimateApprovalRule.fromJson(Map<String, dynamic> json) {
    final w = api.EstimateApprovalRule.fromJson(json);
    return EstimateApprovalRule(
      id: w.id ?? '',
      name: w.name ?? '',
      minDiscountPercent: double.tryParse(w.minDiscountPercent ?? ''),
      minTotal: double.tryParse(w.minTotal ?? ''),
      currency: w.currency ?? '',
      approverRole: w.approverRole ?? 'ADMIN',
      approvers: [
        for (final p in w.approvers ?? const <api.ApproverLabel>[])
          if (p.id != null) UserLookup.fromJson(p.json),
      ],
      isActive: w.isActive ?? true,
      pendingCount: w.pendingCount ?? 0,
    );
  }
}

/// The body of a rule as its form stands. A blank condition is null, which
/// clears it, and a currency goes only with a total.
Map<String, dynamic> estimateRulePayload({
  required String name,
  required String minDiscountPercent,
  required String minTotal,
  required String currency,
  required String approverRole,
  required List<String> approverIds,
}) {
  String? orNull(String text) => text.trim().isEmpty ? null : text.trim();
  return {
    'name': name.trim(),
    'min_discount_percent': orNull(minDiscountPercent),
    'min_total': orNull(minTotal),
    'currency': orNull(minTotal) == null ? '' : currency,
    'approver_role': approverRole,
    'approver_ids': approverIds,
  };
}

/// What a rule's form has to fix before it is worth sending, or null.
String? estimateRuleProblem({
  required String name,
  required String minDiscountPercent,
  required String minTotal,
}) {
  if (name.trim().isEmpty) return 'Give the rule a name.';
  if (minDiscountPercent.trim().isNotEmpty) {
    final percent = double.tryParse(minDiscountPercent.trim());
    if (percent == null || percent <= 0 || percent > 100) {
      return 'The discount must be more than 0 and at most 100.';
    }
  }
  if (minTotal.trim().isNotEmpty) {
    final total = double.tryParse(minTotal.trim());
    if (total == null || total <= 0) return 'The total must be more than 0.';
  }
  return null;
}
