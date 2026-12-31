import 'package:bottle_crm/core/theme/theme.dart';
import 'package:bottle_crm/data/api/schema.g.dart' as api;
import 'package:bottle_crm/providers/auth_provider.dart';
import 'package:bottle_crm/providers/email_log_provider.dart';
import 'package:bottle_crm/screens/settings/email_log_screen.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

/// Your email log address, at 390px and at 1.3x text.
void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  const address = 'a-long-organization-name-indeed-k3x9q2m4p7wa@in.example.com';
  const on = api.EmailLogAddressResponse({}, available: true, address: address);
  const off = api.EmailLogAddressResponse({}, available: true);

  Future<_FakeLog> pump(
    WidgetTester tester,
    api.EmailLogAddressResponse state, {
    double textScale = 1.0,
  }) async {
    tester.view.devicePixelRatio = 3.0;
    tester.view.physicalSize = const Size(390 * 3, 844 * 3);
    tester.platformDispatcher.textScaleFactorTestValue = textScale;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
    final fake = _FakeLog(state);
    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          emailLogProvider.overrideWith(() => fake),
          currentUserProvider.overrideWithValue(null),
        ],
        child: MaterialApp(theme: AppTheme.light, home: const EmailLogScreen()),
      ),
    );
    await tester.pumpAndSettle();
    return fake;
  }

  for (final scale in [1.0, 1.3]) {
    testWidgets('on fits a phone at ${scale}x text', (tester) async {
      await pump(tester, on, textScale: scale);
      expect(tester.takeException(), isNull);
      expect(find.text(address), findsOneWidget);
      expect(find.text('Nothing has arrived yet.'), findsOneWidget);
    });
  }

  testWidgets('getting an address asks nothing first', (tester) async {
    final fake = await pump(tester, off);
    await tester.tap(find.text('Get my address'));
    await tester.pumpAndSettle();
    expect(fake.issued, 1);
  });

  testWidgets('replacing asks first', (tester) async {
    final fake = await pump(tester, on);
    await tester.tap(find.text('Replace'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Cancel'));
    await tester.pumpAndSettle();
    expect(fake.issued, 0);
    await tester.tap(find.text('Replace'));
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(TextButton, 'Replace'));
    await tester.pumpAndSettle();
    expect(fake.issued, 1);
  });

  testWidgets('it says why the last email was not logged', (tester) async {
    await pump(
      tester,
      const api.EmailLogAddressResponse(
        {},
        available: true,
        address: address,
        lastReceivedAt: '2026-12-31T08:00:00Z',
        lastProblem: 'not_owner',
      ),
    );
    expect(
      find.textContaining('not sent from the address you sign in with'),
      findsOneWidget,
    );
  });

  testWidgets('a server that cannot receive email offers nothing', (
    tester,
  ) async {
    await pump(tester, const api.EmailLogAddressResponse({}, available: false));
    expect(find.text('Get my address'), findsNothing);
    expect(find.text('Not available here'), findsOneWidget);
  });
}

class _FakeLog extends EmailLogNotifier {
  _FakeLog(this._state);

  final api.EmailLogAddressResponse _state;
  int issued = 0;

  @override
  Future<api.EmailLogAddressResponse> build() async => _state;

  @override
  Future<String?> issue() async {
    issued++;
    return null;
  }
}
