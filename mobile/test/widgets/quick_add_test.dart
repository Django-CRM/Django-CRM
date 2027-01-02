import 'dart:convert';

import 'package:bottle_crm/core/theme/theme.dart';
import 'package:bottle_crm/data/models/auth_response.dart';
import 'package:bottle_crm/data/models/deal_pipeline.dart';
import 'package:bottle_crm/data/models/models.dart';
import 'package:bottle_crm/data/models/profile.dart';
import 'package:bottle_crm/providers/auth_provider.dart';
import 'package:bottle_crm/providers/deal_pipelines_provider.dart';
import 'package:bottle_crm/providers/profile_provider.dart';
import 'package:bottle_crm/screens/deals/deal_form_screen.dart';
import 'package:bottle_crm/screens/invoices/new_estimate_screen.dart';
import 'package:bottle_crm/screens/invoices/new_invoice_screen.dart';
import 'package:bottle_crm/screens/invoices/new_recurring_screen.dart';
import 'package:bottle_crm/services/api_service.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

/// A new customer has no account yet, and a deal, invoice, estimate or
/// repeating invoice cannot be saved without one. Each form makes it in place.
void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  late List<(String, Map<String, dynamic>)> sent;
  late http.Response Function(String path) answer;

  setUp(() {
    sent = [];
    answer = (path) => http.Response('{"error": false, "id": "new-1"}', 201);
    ApiService().setClientForTesting(
      MockClient((request) async {
        if (request.method != 'POST') return http.Response('{}', 200);
        sent.add((
          request.url.path,
          jsonDecode(request.body) as Map<String, dynamic>,
        ));
        return answer(request.url.path);
      }),
    );
  });
  tearDown(() => ApiService().setClientForTesting(http.Client()));

  Future<void> open(WidgetTester tester, Widget screen) async {
    tester.view.devicePixelRatio = 3.0;
    tester.view.physicalSize = const Size(390 * 3, 844 * 3);
    tester.platformDispatcher.textScaleFactorTestValue = 1.3;
    addTearDown(tester.view.reset);
    addTearDown(tester.platformDispatcher.clearAllTestValues);
    final router = GoRouter(
      initialLocation: '/',
      routes: [GoRoute(path: '/', builder: (_, _) => screen)],
    );
    addTearDown(router.dispose);
    await tester.pumpWidget(
      ProviderScope(
        retry: (_, _) => null,
        overrides: [
          authProvider.overrideWith(_Auth.new),
          profileProvider.overrideWith(_Profile.new),
          dealPipelinesProvider.overrideWith(_Pipelines.new),
        ],
        child: MaterialApp.router(theme: AppTheme.light, routerConfig: router),
      ),
    );
    await tester.pumpAndSettle();
  }

  Future<void> tap(WidgetTester tester, Finder target) async {
    await tester.ensureVisible(target);
    await tester.pumpAndSettle();
    await tester.tap(target);
    await tester.pumpAndSettle();
  }

  Finder field(String label) => find.widgetWithText(TextField, label);

  for (final (name, screen) in [
    ('invoice', const NewInvoiceScreen()),
    ('estimate', const NewEstimateScreen()),
    ('repeating invoice', const NewRecurringScreen()),
  ]) {
    testWidgets('a new $name makes its own account and contact', (
      tester,
    ) async {
      await open(tester, screen);
      expect(find.text('New contact'), findsNothing);

      await tap(tester, find.text('New account'));
      await tester.enterText(field('Account name'), ' Blue Cafe ');
      await tester.pumpAndSettle();
      await tap(tester, find.text('Add'));

      final (path, body) = sent.single;
      expect(path, endsWith('/accounts/'));
      expect(body, {
        'name': 'Blue Cafe',
        'assigned_to': ['me'],
      });
      expect(find.text('Blue Cafe'), findsOneWidget);

      await tap(tester, find.text('New contact'));
      await tester.enterText(field('First name'), 'Sana');
      await tester.pumpAndSettle();
      // The API asks for both names, so one alone cannot be sent.
      await tap(tester, find.text('Add'));
      expect(sent, hasLength(1));
      await tester.enterText(field('Last name'), 'Khan');
      await tester.pumpAndSettle();
      await tap(tester, find.text('Add'));

      expect(sent.last.$1, endsWith('/contacts/'));
      expect(sent.last.$2, {
        'first_name': 'Sana',
        'last_name': 'Khan',
        'account': 'new-1',
        'assigned_to': ['me'],
      });
      expect(find.text('Sana Khan · Blue Cafe'), findsOneWidget);
      expect(tester.takeException(), isNull);
    });
  }

  testWidgets('a new deal makes its own account', (tester) async {
    await open(tester, const DealFormScreen());
    await tap(tester, find.text('Select account'));
    await tap(tester, find.text('New account'));
    await tester.enterText(field('Account name'), 'Blue Cafe');
    await tester.pumpAndSettle();
    await tap(tester, find.text('Add'));

    expect(sent.single.$1, endsWith('/accounts/'));
    expect(find.text('Blue Cafe'), findsOneWidget);
    expect(find.text('Select account'), findsNothing);
    expect(tester.takeException(), isNull);
  });

  testWidgets('a refusal stays in the dialog, and cancel changes nothing', (
    tester,
  ) async {
    answer = (_) => http.Response(
      '{"error": true, "errors": {"name": ["Account already exists"]}}',
      400,
    );
    await open(tester, const NewInvoiceScreen());
    await tap(tester, find.text('New account'));
    await tester.enterText(field('Account name'), 'Blue Cafe');
    await tester.pumpAndSettle();
    await tap(tester, find.text('Add'));

    expect(find.textContaining('Account already exists'), findsOneWidget);
    await tap(tester, find.text('Cancel'));
    expect(find.text('Blue Cafe'), findsNothing);
    expect(find.text('New contact'), findsNothing);
  });
}

class _Auth extends AuthNotifier {
  @override
  AuthState build() {
    const org = Organization(
      id: 'org-1',
      name: 'Acme',
      role: 'ADMIN',
      isOrganizationAdmin: true,
      defaultCurrency: 'USD',
    );
    return const AuthState(
      user: AuthUser(id: 'user-1', email: 'user@example.com'),
      organizations: [org],
      selectedOrganization: org,
      isAuthenticated: true,
    );
  }
}

class _Profile extends ProfileNotifier {
  @override
  Future<Profile> build() async => Profile.fromJson(const {
    'id': 'me',
    'user': {'id': 'u-1', 'email': 'me@example.com'},
  });
}

class _Pipelines extends DealPipelinesNotifier {
  @override
  Future<List<DealPipeline>> build() async => const [];
}
