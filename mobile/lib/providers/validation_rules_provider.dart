import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../config/api_config.dart';
import '../data/models/validation_rule.dart';
import '../services/api_service.dart';
import '../services/automation_text.dart';
import 'auth_provider.dart';

final validationRulesProvider =
    FutureProvider.autoDispose<List<ValidationRule>>((ref) async {
      ref.watch(selectedOrgProvider.select((o) => o?.id));
      final response = await ApiService().get(ApiConfig.validationRules);
      final rows = response.data?['results'];
      if (!response.success || rows is! List) {
        throw Exception(response.message ?? 'Could not load the rules');
      }
      return [
        for (final row in rows)
          if (row is Map)
            ValidationRule.fromJson(Map<String, dynamic>.from(row)),
      ];
    }, retry: (_, _) => null);

/// The writes. Null on success, else what to show beside each input.
class ValidationRulesApi {
  ValidationRulesApi([ApiService? api]) : _api = api ?? ApiService();

  final ApiService _api;

  /// Creates the rule, or changes the one with [id].
  Future<RuleErrors?> save(String? id, Map<String, dynamic> body) async {
    final r = id == null
        ? await _api.post(ApiConfig.validationRules, body)
        : await _api.patch(ApiConfig.validationRule(id), body);
    return r.success ? null : RuleErrors.fromResponse(r);
  }

  Future<String?> delete(String id) async {
    final r = await _api.delete(ApiConfig.validationRule(id));
    return r.success ? null : (r.message ?? 'Could not delete the rule.');
  }
}

final validationRulesApiProvider = Provider<ValidationRulesApi>(
  (ref) => ValidationRulesApi(),
);
