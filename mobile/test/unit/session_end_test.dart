import 'dart:async';
import 'dart:convert';

import 'package:bottle_crm/data/models/auth_response.dart';
import 'package:bottle_crm/providers/auth_provider.dart';
import 'package:bottle_crm/providers/contacts_provider.dart';
import 'package:bottle_crm/providers/leads_provider.dart';
import 'package:bottle_crm/providers/tickets_provider.dart';
import 'package:bottle_crm/services/api_service.dart';
import 'package:bottle_crm/services/auth_service.dart';
import 'package:bottle_crm/services/device_registration.dart';
import 'package:bottle_crm/services/push_messaging.dart';
import 'package:bottle_crm/utils/web_uri.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../support/org_zone.dart';

class _Push extends NoPushMessaging {
  @override
  bool get supported => true;

  @override
  Future<PushPermission> permission() async => PushPermission.granted;

  @override
  Future<String?> token() async => 'phone-token';
}

String _token(int exp) {
  String seg(Map<String, dynamic> m) =>
      base64Url.encode(utf8.encode(jsonEncode(m))).replaceAll('=', '');
  return '${seg({'alg': 'HS256'})}.${seg({'exp': exp, 'org_id': 'org-1'})}.sig';
}

http.Response _json(Object body, [int status = 200]) =>
    http.Response(jsonEncode(body), status);

/// What is left of a session when it ends, or is replaced, in the ways that
/// are not a plain sign-out.
void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  const store = FlutterSecureStorage();
  final expired = _token(1000);
  final live = _token(4000000000);

  late DeviceRegistration savedDevices;
  late PushMessaging savedPush;

  setUp(() {
    FlutterSecureStorage.setMockInitialValues({});
    SharedPreferences.setMockInitialValues({});
    savedDevices = DeviceRegistration.instance;
    savedPush = PushMessaging.instance;
    DeviceRegistration.instance = DeviceRegistration(
      ApiService(),
      deleteTimeout: const Duration(milliseconds: 50),
    );
  });

  tearDown(() async {
    ApiService().setClientForTesting(MockClient((_) async => _json({})));
    await AuthService().signOut();
    ApiService().setRefreshCallback(null);
    ApiService().setClientForTesting(http.Client());
    DeviceRegistration.instance = savedDevices;
    PushMessaging.instance = savedPush;
  });

  void storeSession({required String refresh}) {
    FlutterSecureStorage.setMockInitialValues({
      'jwt_token': expired,
      'refresh_token': refresh,
    });
    SharedPreferences.setMockInitialValues({
      'user_data': jsonEncode({'id': 'a', 'email': 'a@x.co'}),
      'organizations': jsonEncode([
        {'id': 'org-1', 'name': 'Acme'},
      ]),
      'selected_organization': jsonEncode({'id': 'org-1', 'name': 'Acme'}),
      AuthService.ticketFiltersKey: '{"search":"Dana"}',
    });
  }

  for (final (what, refresh, answer, signedIn) in [
    ('no network', live, null, true),
    ('a server that is down', live, 503, true),
    ('a refused session', live, 401, false),
    ('no network, two weeks on', expired, null, false),
  ]) {
    test('opening the app with $what: signed in is $signedIn', () async {
      storeSession(refresh: refresh);
      ApiService().setClientForTesting(
        MockClient((_) async {
          if (answer == null) throw http.ClientException('offline');
          return _json({}, answer);
        }),
      );
      await AuthService().initialize();
      expect(AuthService().isLoggedIn, signedIn);
    });
  }

  test('a sign-in over a held session ends that one first', () async {
    PushMessaging.instance = _Push();
    storeSession(refresh: live);
    var online = false;
    final sent = <String>[];
    ApiService().setClientForTesting(
      MockClient((r) async {
        if (!online) throw http.ClientException('offline');
        final path = r.url.path;
        sent.add('${r.method} $path ${r.body}');
        if (path.endsWith('/refresh-token/')) return _json({}, 503);
        if (path.endsWith('/verify-code/')) {
          return _json({
            'access_token': orgToken('UTC', orgId: 'org-2'),
            'refresh_token': 'b-refresh',
            'user': {'id': 'b', 'email': 'b@y.co'},
            'organizations': [
              {'id': 'org-2', 'name': 'Globex'},
            ],
            'current_org': {'id': 'org-2', 'name': 'Globex'},
          });
        }
        return _json({});
      }),
    );
    await AuthService().initialize();
    online = true;

    expect(
      await AuthService().signInWithMagicCode(email: 'b@y.co', code: '123456'),
      isTrue,
    );

    expect(
      sent.where((s) => s.contains('/auth/logout/') && s.contains(live)),
      hasLength(1),
    );
    expect(sent.where((s) => s.startsWith('DELETE')), hasLength(1));
    expect(AuthService().currentUser?.email, 'b@y.co');
    expect(await store.read(key: 'refresh_token'), 'b-refresh');
    final prefs = await SharedPreferences.getInstance();
    expect(prefs.getString(AuthService.ticketFiltersKey), isNull);
  });

  test('a refresh that lands after a sign-out is given back', () async {
    final late = Completer<http.Response>();
    final ended = <String>[];
    ApiService().setClientForTesting(
      MockClient((r) async {
        final path = r.url.path;
        if (path.endsWith('/switch-org/')) {
          return _json({
            'access_token': expired,
            'refresh_token': 'first',
            'profile': {'role': 'USER', 'is_organization_admin': false},
          });
        }
        if (path.endsWith('/refresh-token/')) return late.future;
        if (path.endsWith('/auth/logout/')) {
          ended.add((jsonDecode(r.body) as Map)['refresh'] as String);
        }
        return _json({});
      }),
    );
    ApiService().setRefreshCallback(AuthService().refreshAccessToken);
    await AuthService().selectOrganization(
      const Organization(id: 'org-1', name: 'Acme'),
    );
    final screen = ApiService().get('http://localhost:8000/api/leads/');
    await Future<void>.delayed(const Duration(milliseconds: 20));
    await AuthService().signOut();
    late.complete(_json({'access': orgToken('UTC'), 'refresh': 'second'}));
    await screen;

    expect(AuthService().isLoggedIn, isFalse);
    expect(await store.read(key: 'refresh_token'), isNull);
    expect(ended, ['first', 'second']);
  });

  test('rows of the last organization never land in the next one', () async {
    final held = <Completer<void>>[];
    var hold = false;
    ApiService().setClientForTesting(
      MockClient((r) async {
        if (r.url.path.endsWith('/switch-org/')) {
          final id = (jsonDecode(r.body) as Map)['org_id'] as String;
          return _json({
            'access_token': orgToken('UTC', orgId: id),
            'refresh_token': 'r-$id',
            'profile': {'role': 'USER', 'is_organization_admin': false},
          });
        }
        final org = r.headers['X-Organization-ID'];
        if (hold && org == 'org-a' && r.method == 'GET') {
          held.add(Completer<void>());
          await held.last.future;
        }
        final row = {
          'id': 'x-$org',
          'first_name': 'Row',
          'last_name': '$org',
          'name': 'Row $org',
          'email': 'e@e.co',
          'status': 'New',
          'priority': 'Low',
          'created_at': '2026-10-20T09:00:00Z',
        };
        return _json({
          'open_leads': {
            'open_leads': [row],
            'leads_count': 1,
          },
          'close_leads': {'close_leads': <Object>[], 'leads_count': 0},
          'cases': [row],
          'cases_count': 1,
          'contact_obj_list': [row],
          'contacts_count': 1,
        });
      }),
    );
    final container = ProviderContainer();
    addTearDown(container.dispose);
    final auth = container.read(authProvider.notifier);
    await auth.switchOrganization(const Organization(id: 'org-a', name: 'A'));
    container
      ..listen(leadsProvider, (_, _) {})
      ..listen(ticketsProvider, (_, _) {})
      ..listen(contactsProvider, (_, _) {});
    Future<void> settle() =>
        Future<void>.delayed(const Duration(milliseconds: 50));
    List<String?> ids() => [
      container.read(leadsProvider).value?.leads.single.id,
      container.read(ticketsProvider).value?.tickets.single.id,
      container.read(contactsProvider).value?.contacts.single.id,
    ];
    await settle();
    expect(ids(), everyElement('x-org-a'));

    hold = true;
    unawaited(container.read(leadsProvider.notifier).refresh());
    unawaited(container.read(ticketsProvider.notifier).refresh());
    unawaited(container.read(contactsProvider.notifier).refresh());
    await settle();
    await auth.switchOrganization(const Organization(id: 'org-b', name: 'B'));
    await settle();
    expect(ids(), everyElement('x-org-b'));

    expect(held, isNotEmpty);
    for (final reply in held) {
      reply.complete();
    }
    await settle();
    expect(ids(), everyElement('x-org-b'));
  });

  test('a typed website opens only as a web address', () {
    expect(webUri(' harbour.example ').toString(), 'https://harbour.example');
    expect(webUri('HTTPS://a.example/x').toString(), 'https://a.example/x');
    for (final other in [
      'upi://pay?pa=x@bank&am=5000',
      'tel:+19005550100',
      'market://details?id=x',
      'javascript:alert(1)',
      'intent://x#Intent;end',
    ]) {
      expect(webUri(other), isNull, reason: other);
    }
  });
}
