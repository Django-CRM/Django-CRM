import 'package:bottle_crm/core/theme/theme.dart';
import 'package:bottle_crm/data/models/auth_response.dart';
import 'package:bottle_crm/data/models/dashboard_data.dart';
import 'package:bottle_crm/providers/auth_provider.dart';
import 'package:bottle_crm/providers/dashboard_provider.dart';
import 'package:bottle_crm/routes/app_router.dart';
import 'package:bottle_crm/screens/dashboard/dashboard_screen.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';

import '../../support/modules_fixtures.dart';

/// "See All" beside Hot Leads and Upcoming Tasks on Home: a real button with
/// a tap area at least 44 high, named for what it opens.
const _data = DashboardData(
  hotLeads: [HotLead(id: 'l1', firstName: 'Hot', lastName: 'Harriet')],
  tasks: [DashboardTask(id: 't1', title: 'Call Harriet')],
);

Future<void> _pump(WidgetTester tester) async {
  tester.view.devicePixelRatio = 3.0;
  tester.view.physicalSize = const Size(390 * 3, 844 * 3);
  addTearDown(tester.view.resetPhysicalSize);
  addTearDown(tester.view.resetDevicePixelRatio);
  final router = GoRouter(
    initialLocation: AppRoutes.dashboard,
    routes: [
      GoRoute(
        path: AppRoutes.dashboard,
        builder: (_, _) => const DashboardScreen(),
      ),
      GoRoute(
        path: AppRoutes.leads,
        builder: (_, _) => const Text('the leads list'),
      ),
      GoRoute(
        path: AppRoutes.tasks,
        builder: (_, _) => const Text('the task list'),
      ),
    ],
  );
  await tester.pumpWidget(
    ProviderScope(
      overrides: [
        ...modulesOverrides(FakeOrgModules(() async => modulesAnswer())),
        authProvider.overrideWith(_FakeAuth.new),
        dashboardProvider.overrideWith(() => _FakeDashboard()),
      ],
      child: MaterialApp.router(theme: AppTheme.light, routerConfig: router),
    ),
  );
  await tester.pumpAndSettle();
}

void main() {
  for (final (label, heading, page) in [
    ('See all leads', 'Hot Leads', 'the leads list'),
    ('See all tasks', 'Upcoming Tasks', 'the task list'),
  ]) {
    testWidgets('"$label" is a button at least 44 high that opens it', (
      tester,
    ) async {
      final semantics = tester.ensureSemantics();
      await _pump(tester);

      final link = find.bySemanticsLabel(label);
      await tester.ensureVisible(link);
      await tester.pumpAndSettle();
      expect(link, findsOneWidget);
      expect(tester.getSize(link).height, greaterThanOrEqualTo(44));

      // The heading stays at the top of its row and the words stay level with
      // it: the extra height reaches down, not up.
      final headingTop = tester.getRect(find.text(heading).last).top;
      expect(tester.getRect(link).top, headingTop);
      final words = find.descendant(of: link, matching: find.text('See All'));
      expect(tester.getRect(words).top, closeTo(headingTop, 1.5));
      expect(
        tester.getSemantics(link),
        isSemantics(label: label, isButton: true, hasTapAction: true),
      );

      await tester.tap(link);
      await tester.pumpAndSettle();
      expect(find.text(page), findsOneWidget);
      semantics.dispose();
    });
  }
}

class _FakeDashboard extends DashboardNotifier {
  @override
  Future<DashboardData> build() async => _data;

  @override
  Future<void> refresh() async {}
}

class _FakeAuth extends AuthNotifier {
  @override
  AuthState build() {
    const org = Organization(id: 'org-1', name: 'Test Org');
    return AuthState(
      user: const AuthUser(id: 'user-1', email: 'user@example.com'),
      organizations: [org],
      selectedOrganization: org,
      isAuthenticated: true,
    );
  }
}
