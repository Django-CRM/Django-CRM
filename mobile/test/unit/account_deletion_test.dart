import 'dart:convert';

import 'package:bottle_crm/providers/auth_provider.dart';
import 'package:bottle_crm/services/api_service.dart';
import 'package:bottle_crm/services/auth_service.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

import '../support/org_zone.dart';

/// Giving the account up, and signing in to one that was given up.
void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  const deleteAt = '2027-01-23T10:00:00+00:00';
  const session = {
    'access_token': 'new-access',
    'refresh_token': 'new-refresh',
    'user': {'id': 'user-1', 'email': 'sam@example.com'},
    'organizations': [
      {'id': 'org-1', 'name': 'Acme'},
    ],
  };

  late FakeAuthApi api;
  late ProviderContainer container;
  late Map<String, (int, Map<String, dynamic>)> answers;
  late Map<String, Object?> sent;

  AuthNotifier auth() => container.read(authProvider.notifier);

  setUp(() {
    api = FakeAuthApi()..install();
    answers = {};
    sent = {};
    ApiService().setClientForTesting(
      MockClient((request) async {
        for (final MapEntry(:key, :value) in answers.entries) {
          if (!request.url.path.endsWith(key)) continue;
          if (request.body.isNotEmpty) sent[key] = jsonDecode(request.body);
          return http.Response(jsonEncode(value.$2), value.$1);
        }
        final copy = http.Request(request.method, request.url)
          ..headers.addAll(request.headers)
          ..body = request.body;
        return http.Response.fromStream(await api.client.send(copy));
      }),
    );
    container = ProviderContainer();
  });

  tearDown(() async {
    container.dispose();
    await api.uninstall();
  });

  Future<bool> signIn() =>
      auth().signInWithMagicCode(email: 'sam@example.com', code: '424242');

  test(
    'a deactivated account is offered back, and restoring signs in',
    () async {
      answers['/verify-code/'] = (
        403,
        {
          'error': 'Your account will be deleted on 23 January 2027.',
          'code': 'account_deletion_pending',
          'delete_at': deleteAt,
          'restore_token': 'r',
        },
      );
      answers['/account-restore/'] = (200, session);

      expect(await signIn(), isFalse);
      expect(auth().deactivated?.deleteAt, deleteAt);

      expect(await auth().restoreAccount(), isNull);
      expect(sent['/account-restore/'], {'restore_token': 'r'});
      expect(container.read(authProvider).isAuthenticated, isTrue);
      expect(container.read(authProvider).needsOrgSelection, isTrue);
      expect(auth().deactivated, isNull);
    },
  );

  test('a disabled account and a wrong code are not', () async {
    answers['/verify-code/'] = (403, {'error': 'This account is disabled.'});
    expect(await signIn(), isFalse);
    expect(auth().deactivated, isNull);

    answers['/verify-code/'] = (400, {'error': 'Invalid code'});
    expect(await signIn(), isFalse);
    expect(auth().deactivated, isNull);
  });

  test('a refused restore says why and stays signed out', () async {
    answers['/verify-code/'] = (
      403,
      {'code': 'account_deletion_pending', 'restore_token': 'r'},
    );
    answers['/account-restore/'] = (400, {'error': 'This took too long.'});
    await signIn();
    expect(await auth().restoreAccount(), 'This took too long.');
    expect(container.read(authProvider).isAuthenticated, isFalse);
  });

  test(
    'deleting names the organizations, signs out and keeps the date',
    () async {
      answers['/verify-code/'] = (200, session);
      answers['/account-deletion/'] = (200, {'delete_at': deleteAt});
      expect(await signIn(), isTrue);

      expect(await auth().deleteAccount(['org-1']), isNull);
      expect(sent['/account-deletion/'], {
        'confirm': 'DELETE',
        'delete_org_ids': ['org-1'],
      });
      expect(container.read(authProvider).isAuthenticated, isFalse);
      expect(AuthService().accessToken, isNull);
      expect(auth().deactivated?.deleteAt, deleteAt);
      expect(auth().deactivated?.restoreToken, isNull);
    },
  );

  test('a refused deletion says why and stays signed in', () async {
    answers['/verify-code/'] = (200, session);
    answers['/account-deletion/'] = (
      409,
      {'error': 'You are the only admin of Acme.'},
    );
    await signIn();
    expect(await auth().deleteAccount([]), 'You are the only admin of Acme.');
    expect(container.read(authProvider).isAuthenticated, isTrue);
    expect(auth().deactivated, isNull);
  });
}
