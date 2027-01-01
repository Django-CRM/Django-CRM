import 'dart:convert';

import 'package:bottle_crm/providers/auth_provider.dart';
import 'package:bottle_crm/providers/leads_provider.dart';
import 'package:bottle_crm/services/api_service.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:shared_preferences/shared_preferences.dart';

/// Somebody signs in with an emailed code on a phone whose last user never
/// signed out. They must not be shown that user's rows.
String _magicReply(String orgId) => jsonEncode({
  'access_token': 'a.$orgId.t',
  'refresh_token': 'r.$orgId.t',
  'user': {'id': 'u-$orgId', 'email': '$orgId@example.com'},
  'organizations': [
    {'id': orgId, 'name': 'Org $orgId'},
  ],
  // Present => the app skips the org picker (single-org returning user).
  'current_org': {'id': orgId, 'name': 'Org $orgId'},
});

const _leads =
    '{"open_leads":{"open_leads":[{"id":"L1","title":"x"}],'
    '"leads_count":1},"close_leads":{"close_leads":[],"leads_count":0}}';

class _FakeClient extends http.BaseClient {
  final List<String> paths = [];

  int leadReads() => paths.where((p) => p == '/api/leads/').length;

  @override
  Future<http.StreamedResponse> send(http.BaseRequest request) async {
    paths.add(request.url.path);
    final payload = request.url.path.contains('verify-code')
        ? _magicReply('aaaaaaaa')
        : _leads;
    return http.StreamedResponse(
      Stream.value(utf8.encode(payload)),
      200,
      request: request,
    );
  }
}

Future<void> _settle() async {
  for (var i = 0; i < 30; i++) {
    await Future<void>.delayed(Duration.zero);
  }
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  late _FakeClient client;
  late ProviderContainer container;

  setUp(() {
    FlutterSecureStorage.setMockInitialValues({});
    SharedPreferences.setMockInitialValues({});
    client = _FakeClient();
    ApiService().setClientForTesting(client);
    container = ProviderContainer();
  });
  tearDown(() => container.dispose());

  test('a code sign-in drops what the last user had loaded', () async {
    final auth = container.read(authProvider.notifier);
    await auth.signInWithMagicCode(email: 'a@example.com', code: '000000');
    container.listen(leadsProvider, (_, _) {});
    await _settle();
    expect(client.leadReads(), 1);

    client.paths.clear();
    await auth.signInWithMagicCode(email: 'b@example.com', code: '111111');
    await _settle();
    expect(client.leadReads(), 1, reason: 'B is looking at the rows A loaded');
  });
}
