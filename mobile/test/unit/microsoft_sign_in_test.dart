import 'package:bottle_crm/services/auth_service.dart';
import 'package:flutter/services.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

/// MSAL's single-account mode stores the account on the device and
/// refuses `acquireToken` while one is still stored
/// (`CURRENT_ACCOUNT_MISMATCH`), so the stored account has to be
/// cleared before each Microsoft sign-in and when the user signs out.
/// These tests pin that order at the platform-channel boundary, which
/// is where MSAL actually lives. MSAL is stubbed to hand back no ID
/// token, so sign-in stops before the backend call: the session
/// outcome is not what is under test.
void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  const channel = MethodChannel('msal_auth');
  final calls = <String>[];

  setUp(() {
    calls.clear();
    FlutterSecureStorage.setMockInitialValues({});
    SharedPreferences.setMockInitialValues({});
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(channel, (call) async {
          calls.add(call.method);
          return switch (call.method) {
            'signOut' => true,
            'acquireToken' => {
              'accessToken': 'access',
              'authenticationScheme': 'Bearer',
              'expiresOn': 4000000000000,
              'idToken': '',
              'authority': 'https://login.microsoftonline.com/common',
              'tenantId': 'tenant',
              'scopes': ['https://graph.microsoft.com/User.Read'],
              'correlationId': null,
              'account': {'id': 'oid', 'username': 'a@x.co', 'name': 'A'},
            },
            _ => null,
          };
        });
  });

  tearDown(() {
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(channel, null);
  });

  test('the stored MSAL account is cleared before acquiring a token', () async {
    final signedIn = await AuthService().signInWithMicrosoft();

    expect(signedIn, isFalse, reason: 'MSAL handed back no ID token');
    expect(calls, ['createSingleAccountPca', 'signOut', 'acquireToken']);
  });

  test('signing out clears the stored MSAL account too', () async {
    await AuthService().signInWithMicrosoft();
    calls.clear();

    await AuthService().signOut();

    expect(calls, ['createSingleAccountPca', 'signOut']);
  });
}
