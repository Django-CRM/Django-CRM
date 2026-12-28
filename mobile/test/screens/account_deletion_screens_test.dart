import 'package:bottle_crm/core/theme/theme.dart';
import 'package:bottle_crm/data/api/schema.g.dart' as api;
import 'package:bottle_crm/providers/auth_provider.dart';
import 'package:bottle_crm/screens/auth/account_deactivated_screen.dart';
import 'package:bottle_crm/screens/auth/delete_account_screen.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';

class _FakeAuth extends AuthNotifier {
  _FakeAuth({this.account, this.failure});

  final api.DeletionPending? account;
  final String? failure;
  List<String>? deleted;

  @override
  api.DeletionPending? get deactivated => account;

  @override
  Future<String?> restoreAccount() async => failure;

  @override
  Future<String?> deleteAccount(List<String> orgIds) async {
    deleted = orgIds;
    return failure;
  }
}

api.AccountDeletionOrg _org(String id, String outcome, int others) =>
    api.AccountDeletionOrg.fromJson({
      'id': id,
      'name': 'A company with a long name number $id',
      'other_members': others,
      'outcome': outcome,
    });

void main() {
  Future<void> pump(
    WidgetTester tester,
    Widget screen,
    _FakeAuth auth, {
    List<api.AccountDeletionOrg> orgs = const [],
    double textScale = 1,
  }) async {
    tester.view.devicePixelRatio = 3;
    tester.view.physicalSize = const Size(390 * 3, 844 * 3);
    tester.platformDispatcher.textScaleFactorTestValue = textScale;
    addTearDown(tester.view.reset);
    addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          authProvider.overrideWith(() => auth),
          accountDeletionPlanProvider.overrideWith(
            (ref) async => api.AccountDeletionPlan(
              const {},
              graceDays: 30,
              organizations: orgs,
            ),
          ),
        ],
        child: MaterialApp.router(
          theme: AppTheme.light,
          routerConfig: GoRouter(
            initialLocation: '/here',
            routes: [
              GoRoute(path: '/here', builder: (_, _) => screen),
              for (final path in ['/account-deactivated', '/dashboard'])
                GoRoute(path: path, builder: (_, _) => Text('at $path')),
            ],
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(tester.takeException(), isNull);
  }

  final everyOutcome = [
    _org('1', 'leave', 3),
    _org('2', 'delete', 0),
    _org('3', 'choose', 1),
  ];
  final button = find.widgetWithText(FilledButton, 'Delete my account');

  // The text field holds a Scrollable of its own, so name the page's.
  Future<void> scrollTo(WidgetTester tester, Finder target) async {
    await tester.scrollUntilVisible(
      target,
      200,
      scrollable: find.byType(Scrollable).first,
    );
    await tester.ensureVisible(target);
    await tester.pumpAndSettle();
  }

  Future<void> confirm(WidgetTester tester) async {
    await scrollTo(tester, find.byType(TextField));
    await tester.enterText(find.byType(TextField), 'DELETE');
    await tester.pumpAndSettle();
    await tester.ensureVisible(button);
    await tester.tap(button);
    await tester.pumpAndSettle();
  }

  for (final scale in [1.0, 1.5]) {
    testWidgets('every outcome fits at 390px, text x$scale', (tester) async {
      await pump(
        tester,
        const DeleteAccountScreen(),
        _FakeAuth(),
        orgs: everyOutcome,
        textScale: scale,
      );
      await scrollTo(tester, button);
      expect(tester.takeException(), isNull);
      expect(tester.getSize(button).height, greaterThanOrEqualTo(44));
    });
  }

  testWidgets('nothing is deleted until DELETE is typed', (tester) async {
    await pump(tester, const DeleteAccountScreen(), _FakeAuth());
    expect(tester.widget<FilledButton>(button).onPressed, isNull);
    await tester.enterText(find.byType(TextField), 'delet');
    await tester.pump();
    expect(tester.widget<FilledButton>(button).onPressed, isNull);
  });

  testWidgets('an unticked choice is not sent', (tester) async {
    final auth = _FakeAuth(failure: 'You are the only admin.');
    await pump(tester, const DeleteAccountScreen(), auth, orgs: everyOutcome);
    await confirm(tester);
    expect(auth.deleted, ['2']);
    expect(find.text('You are the only admin.'), findsOneWidget);
  });

  testWidgets('a ticked one is, and the date is shown next', (tester) async {
    final auth = _FakeAuth();
    await pump(tester, const DeleteAccountScreen(), auth, orgs: everyOutcome);
    await scrollTo(tester, find.byType(CheckboxListTile));
    await tester.tap(find.byType(CheckboxListTile));
    await tester.pump();
    await confirm(tester);
    expect(auth.deleted, ['2', '3']);
    expect(find.text('at /account-deactivated'), findsOneWidget);
  });

  const date = '2027-01-23T10:00:00+00:00';

  testWidgets('restoring opens the app', (tester) async {
    await pump(
      tester,
      const AccountDeactivatedScreen(),
      _FakeAuth(
        account: api.DeletionPending.fromJson(const {
          'delete_at': date,
          'restore_token': 'r',
        }),
      ),
      textScale: 1.5,
    );
    expect(find.textContaining('January 2027'), findsOneWidget);
    await tester.tap(find.text('Restore my account'));
    await tester.pumpAndSettle();
    expect(find.text('at /dashboard'), findsOneWidget);
  });

  testWidgets('a refused restore says why', (tester) async {
    await pump(
      tester,
      const AccountDeactivatedScreen(),
      _FakeAuth(
        failure: 'This took too long.',
        account: api.DeletionPending.fromJson(const {
          'delete_at': date,
          'restore_token': 'r',
        }),
      ),
    );
    await tester.tap(find.text('Restore my account'));
    await tester.pumpAndSettle();
    expect(find.text('This took too long.'), findsOneWidget);
  });

  testWidgets('no token offers no restore', (tester) async {
    await pump(
      tester,
      const AccountDeactivatedScreen(),
      _FakeAuth(
        account: api.DeletionPending.fromJson(const {'delete_at': date}),
      ),
    );
    expect(find.text('Restore my account'), findsNothing);
    expect(find.text('Back to sign in'), findsOneWidget);
  });
}
