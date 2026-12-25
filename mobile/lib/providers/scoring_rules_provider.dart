import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../config/api_config.dart';
import '../data/models/scoring_rule.dart';
import '../services/api_service.dart';
import '../services/automation_text.dart';
import 'auth_provider.dart';

final scoringRulesProvider = FutureProvider.autoDispose<ScoringRules>((
  ref,
) async {
  ref.watch(selectedOrgProvider.select((o) => o?.id));
  final response = await ApiService().get(ApiConfig.scoringRules);
  final data = response.data;
  if (!response.success || data == null) {
    throw Exception(response.message ?? 'Could not load the rules');
  }
  return ScoringRules.fromJson(data);
}, retry: (_, _) => null);

/// The writes. Null on success, else what to show beside each input.
class ScoringRulesApi {
  ScoringRulesApi([ApiService? api]) : _api = api ?? ApiService();

  final ApiService _api;

  /// Creates the rule, or changes the one with [id].
  Future<RuleErrors?> save(String? id, Map<String, dynamic> body) async {
    final r = id == null
        ? await _api.post(ApiConfig.scoringRules, body)
        : await _api.patch(ApiConfig.scoringRule(id), body);
    return r.success ? null : RuleErrors.fromResponse(r);
  }

  Future<String?> delete(String id) async {
    final r = await _api.delete(ApiConfig.scoringRule(id));
    return r.success ? null : (r.message ?? 'Could not delete the rule.');
  }
}

final scoringRulesApiProvider = Provider<ScoringRulesApi>(
  (ref) => ScoringRulesApi(),
);
