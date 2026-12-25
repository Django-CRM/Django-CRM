import 'package:bottle_crm/core/theme/theme.dart';
import 'package:bottle_crm/data/models/dashboard_data.dart';
import 'package:bottle_crm/providers/dashboard_provider.dart';
import 'package:bottle_crm/screens/dashboard/dashboard_screen.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';

/// With nothing left to do, Home offers the next follow-up.
void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  testWidgets('an empty task list leads to a new task', (tester) async {
    tester.view.devicePixelRatio = 1.0;
    tester.view.physicalSize = const Size(400, 1600);
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    await tester.pumpWidget(
      ProviderScope(
        overrides: [dashboardProvider.overrideWith(() => _NoTasks())],
        child: MaterialApp.router(
          theme: AppTheme.light,
          routerConfig: GoRouter(
            routes: [
              GoRoute(path: '/', builder: (_, _) => const DashboardScreen()),
              GoRoute(
                path: '/tasks/create',
                builder: (_, _) => const Scaffold(body: Text('new task')),
              ),
            ],
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();
    await tester.tap(find.text('Plan a follow-up'));
    await tester.pumpAndSettle();
    expect(find.text('new task'), findsOneWidget);
  });
}

class _NoTasks extends DashboardNotifier {
  @override
  Future<DashboardData> build() async => const DashboardData();
}
