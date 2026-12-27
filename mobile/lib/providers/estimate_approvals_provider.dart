import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../config/api_config.dart';
import '../data/api/schema.g.dart' as api;
import '../data/models/estimate_approval.dart';
import '../services/api_service.dart';
import 'invoice_extras_provider.dart';

/// The requests this person may see: theirs to decide first, then the rest
/// newest first. Deciding one changes where its estimate stands, so the
/// estimates list is read again too.
class EstimateApprovalsNotifier extends AsyncNotifier<List<EstimateApproval>> {
  final ApiService _api = ApiService();

  @override
  Future<List<EstimateApproval>> build() => _fetch();

  Future<void> refresh() async {
    state = await AsyncValue.guard(_fetch);
  }

  Future<List<EstimateApproval>> _fetch() async {
    final response = await _api.get('${ApiConfig.estimateApprovals}?state=all');
    if (!response.success || response.data == null) {
      throw Exception(response.message ?? 'Failed to load approvals');
    }
    final body = api.EstimateApprovalList.fromJson(response.data!);
    final rows = [
      for (final row in body.approvals ?? const <api.EstimateApproval>[])
        EstimateApproval.fromJson(row.json),
    ];
    return [...rows.where((r) => r.canAct), ...rows.where((r) => !r.canAct)];
  }

  Future<String?> approve(String id) => _decide(id, 'approve', const {});

  Future<String?> reject(String id, String reason) =>
      _decide(id, 'reject', {'reason': reason});

  Future<String?> withdraw(String id) => _decide(id, 'cancel', const {});

  Future<String?> _decide(
    String id,
    String verb,
    Map<String, dynamic> body,
  ) async {
    final response = await _api.post(
      ApiConfig.estimateApprovalAction(id, verb),
      body,
    );
    // Refused or not, the row may have moved under this person.
    await refresh();
    ref.invalidate(estimatesProvider);
    return response.success ? null : invoiceErrorMessage(response);
  }
}

final estimateApprovalsProvider =
    AsyncNotifierProvider<EstimateApprovalsNotifier, List<EstimateApproval>>(
      EstimateApprovalsNotifier.new,
    );

class EstimateApprovalRulesNotifier
    extends AsyncNotifier<List<EstimateApprovalRule>> {
  final ApiService _api = ApiService();

  @override
  Future<List<EstimateApprovalRule>> build() => _fetch();

  Future<void> refresh() async {
    state = await AsyncValue.guard(_fetch);
  }

  Future<List<EstimateApprovalRule>> _fetch() async {
    final response = await _api.get(ApiConfig.estimateApprovalRules);
    if (!response.success || response.data == null) {
      throw Exception(response.message ?? 'Failed to load approval rules');
    }
    final body = api.EstimateApprovalRuleList.fromJson(response.data!);
    return [
      for (final row in body.rules ?? const <api.EstimateApprovalRule>[])
        EstimateApprovalRule.fromJson(row.json),
    ];
  }

  /// Creates a rule, or changes the one at [id].
  Future<String?> save(String? id, Map<String, dynamic> payload) async {
    final response = id == null
        ? await _api.post(ApiConfig.estimateApprovalRules, payload)
        : await _api.put(ApiConfig.estimateApprovalRule(id), payload);
    if (!response.success) return invoiceErrorMessage(response);
    await refresh();
    return null;
  }

  Future<String?> setActive(String id, bool active) =>
      save(id, {'is_active': active});

  /// A rule that has been used is turned off instead; the answer says which.
  Future<({String? error, bool turnedOff})> delete(String id) async {
    final response = await _api.delete(ApiConfig.estimateApprovalRule(id));
    if (!response.success) {
      return (error: invoiceErrorMessage(response), turnedOff: false);
    }
    await refresh();
    final body = response.data;
    return (
      error: null,
      turnedOff:
          body != null &&
          api.EstimateApprovalRuleTurnedOff.fromJson(body).isActive == false,
    );
  }
}

final estimateApprovalRulesProvider =
    AsyncNotifierProvider<
      EstimateApprovalRulesNotifier,
      List<EstimateApprovalRule>
    >(EstimateApprovalRulesNotifier.new);
