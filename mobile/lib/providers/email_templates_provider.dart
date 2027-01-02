import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../config/api_config.dart';
import '../data/api/schema.g.dart' as api;
import '../services/api_service.dart';
import 'session_load.dart';

/// A lead or a contact, as the templates are filled in for them.
typedef EmailPerson = ({String kind, String id});

/// The emails people send often: the shared ones and the caller's own.
class EmailTemplatesNotifier
    extends AsyncNotifier<api.EmailTemplateListResponse> {
  final ApiService _api = ApiService();

  @override
  Future<api.EmailTemplateListResponse> build() => _fetch(_api);

  Future<void> refresh() async {
    state = const AsyncValue.loading();
    await loadState(() => _fetch(_api));
  }

  /// Each write returns null on success, else the sentence to show.
  Future<String?> save(String? id, Map<String, dynamic> body) => _write(
    id == null
        ? _api.post(ApiConfig.emailTemplates, body)
        : _api.patch(ApiConfig.emailTemplate(id), body),
    'Could not save the template.',
  );

  Future<String?> remove(String id) => _write(
    _api.delete(ApiConfig.emailTemplate(id)),
    'Could not delete the template.',
  );

  Future<String?> _write(
    Future<ApiResponse<Map<String, dynamic>>> request,
    String failed,
  ) async {
    final response = await request;
    if (!response.success) return response.message ?? failed;
    ref.invalidate(filledTemplatesProvider);
    await refresh();
    return null;
  }
}

Future<api.EmailTemplateListResponse> _fetch(
  ApiService service, [
  EmailPerson? person,
]) async {
  final url = person == null
      ? ApiConfig.emailTemplates
      : '${ApiConfig.emailTemplates}?${person.kind}=${person.id}';
  final response = await service.get(url);
  final data = response.data;
  if (!response.success || data == null) {
    throw Exception(response.message ?? 'Could not load the templates.');
  }
  return api.EmailTemplateListResponse.fromJson(data);
}

final emailTemplatesProvider =
    AsyncNotifierProvider<
      EmailTemplatesNotifier,
      api.EmailTemplateListResponse
    >(EmailTemplatesNotifier.new, retry: (_, _) => null);

/// Every template filled in for one person, and the reader's email log
/// address, when they have one. Neither when they cannot be read, an older
/// server included: Email then opens a blank one, as it always did.
typedef EmailChoices = ({
  List<api.EmailTemplate> templates,
  String? logAddress,
});

const EmailChoices noEmailChoices = (templates: [], logAddress: null);

final filledTemplatesProvider = FutureProvider.autoDispose
    .family<EmailChoices, EmailPerson>((ref, person) async {
      try {
        final answer = await _fetch(ApiService(), person);
        return (
          templates: [
            for (final t in answer.results ?? const <api.EmailTemplate>[])
              if (t.filled != null) t,
          ],
          logAddress: answer.logAddress,
        );
      } catch (_) {
        return noEmailChoices;
      }
    }, retry: (_, _) => null);
