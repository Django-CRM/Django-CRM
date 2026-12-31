import 'package:bottle_crm/core/theme/theme.dart';
import 'package:bottle_crm/data/models/auth_response.dart';
import 'package:bottle_crm/providers/auth_provider.dart';
import 'package:bottle_crm/routes/app_router.dart';
import 'package:bottle_crm/widgets/common/confirm_sign_out.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  testWidgets('Cancel signs nobody out', (tester) async {
    final auth = _FakeAuth();
    await tester.pumpWidget(_host(auth));
    await tester.pumpAndSettle();

    await tester.tap(find.text('Open'));
    await tester.pumpAndSettle();

    expect(find.text('Are you sure you want to sign out?'), findsOneWidget);
    expect(find.text('Sign out'), findsNWidgets(2));

    await tester.tap(find.text('Cancel'));
    await tester.pumpAndSettle();

    expect(auth.signOutCalls, 0);
    expect(find.text('Are you sure you want to sign out?'), findsNothing);
    expect(find.text('the login screen'), findsNothing);
  });

  testWidgets('Sign out signs out and says so', (tester) async {
    final auth = _FakeAuth();
    await tester.pumpWidget(_host(auth));
    await tester.pumpAndSettle();

    await tester.tap(find.text('Open'));
    await tester.pumpAndSettle();

    await tester.tap(find.widgetWithText(TextButton, 'Sign out'));
    await tester.pumpAndSettle();

    expect(auth.signOutCalls, 1);
    expect(find.text('the login screen'), findsOneWidget);
    expect(find.text('Signed out successfully'), findsOneWidget);
  });
}

Widget _host(_FakeAuth auth) {
  final router = GoRouter(
    initialLocation: '/',
    routes: [
      GoRoute(
        path: '/',
        builder: (_, _) => Scaffold(
          body: Consumer(
            builder: (context, ref, _) => ElevatedButton(
              onPressed: () => confirmSignOut(context, ref),
              child: const Text('Open'),
            ),
          ),
        ),
      ),
      GoRoute(
        path: AppRoutes.login,
        builder: (_, _) => const Scaffold(body: Text('the login screen')),
      ),
    ],
  );
  return ProviderScope(
    overrides: [authProvider.overrideWith(() => auth)],
    child: MaterialApp.router(theme: AppTheme.light, routerConfig: router),
  );
}

class _FakeAuth extends AuthNotifier {
  int signOutCalls = 0;

  @override
  AuthState build() => const AuthState(
    user: AuthUser(id: 'user-1', email: 'user@example.com'),
    organizations: [],
    isAuthenticated: true,
  );

  @override
  Future<void> signOut() async {
    signOutCalls += 1;
  }
}
