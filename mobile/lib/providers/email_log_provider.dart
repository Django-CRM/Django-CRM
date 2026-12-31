import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../config/api_config.dart';
import '../data/api/schema.g.dart' as api;
import '../services/api_service.dart';
import 'email_templates_provider.dart';

/// Your own email log address. `/api/profile/email-log/` is self-scoped and
/// refuses every API token, so this only manages the signed-in member's.
class EmailLogNotifier extends AsyncNotifier<api.EmailLogAddressResponse> {
  final ApiService _api = ApiService();

  @override
  Future<api.EmailLogAddressResponse> build() async {
    final response = await _api.get(ApiConfig.emailLog);
    final data = response.data;
    if (!response.success || data == null) {
      throw Exception(response.message ?? 'Could not load your email log.');
    }
    return api.EmailLogAddressResponse.fromJson(data);
  }

  /// Make the address, or replace it. Each write returns null on success,
  /// else the sentence to show.
  Future<String?> issue() => _write(
    _api.post(ApiConfig.emailLog, const {}),
    'Could not make the address.',
  );

  Future<String?> turnOff() => _write(
    _api.delete(ApiConfig.emailLog),
    'Could not turn the address off.',
  );

  Future<String?> _write(
    Future<ApiResponse<Map<String, dynamic>>> request,
    String failed,
  ) async {
    final response = await request;
    final data = response.data;
    if (!response.success || data == null) return response.message ?? failed;
    state = AsyncValue.data(api.EmailLogAddressResponse.fromJson(data));
    // An open lead or contact would keep copying the old address.
    ref.invalidate(filledTemplatesProvider);
    return null;
  }
}

final emailLogProvider =
    AsyncNotifierProvider<EmailLogNotifier, api.EmailLogAddressResponse>(
      EmailLogNotifier.new,
      retry: (_, _) => null,
    );
