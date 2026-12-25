import 'dart:convert';

import 'package:bottle_crm/data/models/auth_response.dart';
import 'package:bottle_crm/providers/auth_provider.dart';
import 'package:bottle_crm/services/api_service.dart';
import 'package:bottle_crm/services/auth_service.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

import '../support/org_zone.dart';

/// Signing in with an emailed code on a phone that still remembers an org, as
/// it does once a session has expired: the org shown must be the one the new
/// session has, or none so that the picker opens.
void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  const acme = Organization(id: 'org-1', name: 'Acme');
  const two = [
    {'id': 'org-1', 'name': 'Acme'},
    {'id': 'org-2', 'name': 'Globex'},
  ];

  late FakeAuthApi api;
  late ProviderContainer container;
  Map<String, dynamic>? currentOrg;
  List<Map<String, String>> orgs = two;

  setUp(() async {
    orgs = two;
    api = FakeAuthApi()..install();
    ApiService().setClientForTesting(
      MockClient((request) async {
        if (request.url.path.endsWith('/verify-code/')) {
          return http.Response(
            jsonEncode({
              'access_token': 'new-access',
              'refresh_token': 'new-refresh',
              'user': {'id': 'user-1', 'email': 'sam@example.com'},
              'organizations': orgs,
              'current_org': ?currentOrg,
            }),
            200,
          );
        }
        final copy = http.Request(request.method, request.url)
          ..headers.addAll(request.headers)
          ..body = request.body;
        return http.Response.fromStream(await api.client.send(copy));
      }),
    );
    container = ProviderContainer();
    await AuthService().selectOrganization(acme);
    await container.read(authProvider.notifier).checkAuthStatus();
    expect(container.read(authProvider).selectedOrganization?.id, 'org-1');
  });

  tearDown(() async {
    container.dispose();
    await api.uninstall();
  });

  Future<AuthState> signIn() async {
    final ok = await container
        .read(authProvider.notifier)
        .signInWithMagicCode(email: 'sam@example.com', code: '424242');
    expect(ok, isTrue);
    return container.read(authProvider);
  }

  test('forgets the remembered org when the server names none', () async {
    currentOrg = null;
    final state = await signIn();
    expect(state.selectedOrganization, isNull);
    expect(state.needsOrgSelection, isTrue);
  });

  test('sends a new user with no org to the screen that creates one', () async {
    currentOrg = null;
    orgs = const [];
    final state = await signIn();
    expect(state.organizations, isEmpty);
    expect(state.needsOrgSelection, isTrue);
  });

  test('moves to the org the server names', () async {
    currentOrg = {'id': 'org-2', 'name': 'Globex'};
    final state = await signIn();
    expect(state.selectedOrganization?.id, 'org-2');
    expect(state.needsOrgSelection, isFalse);
  });
}
