import 'package:bottle_crm/core/theme/theme.dart';
import 'package:bottle_crm/data/api/schema.g.dart' as api;
import 'package:bottle_crm/providers/auth_provider.dart';
import 'package:bottle_crm/providers/recycle_bin_provider.dart';
import 'package:bottle_crm/screens/settings/recycle_bin_screen.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';

const _id = '11111111-1111-4111-8111-111111111111';
const _record = '22222222-2222-4222-8222-222222222222';

final _row = {
  'id': _id,
  'object_key': 'account',
  'label': 'Account',
  'record_id': _record,
  'name': 'Acme',
  'deleted_at': '2026-12-01T10:00:00Z',
  'expires_at': '2026-12-31T10:00:00Z',
  'deleted_by': 'Asha',
  'also': [
    {'label': 'deals', 'count': 2},
    {'label': 'ticket', 'count': 1},
  ],
};

class _FakeApi extends RecycleBinApi {
  _FakeApi(this.refusal);

  final String? refusal;
  final List<String> calls = [];

  @override
  Future<BinRestore> restore(String id) async {
    calls.add('restore $id');
    return (
      restored: refusal != null
          ? null
          : api.RecycleBinRestoreResponse.fromJson(const {
              'object_key': 'account',
              'record_id': _record,
              'links_lost': true,
            }),
      error: refusal,
    );
  }

  @override
  Future<String?> delete(String id) async {
    calls.add('delete $id');
    return refusal;
  }
}

Future<_FakeApi> _pump(
  WidgetTester tester, {
  bool admin = true,
  List<Map<String, dynamic>>? rows,
  int count = 1,
  String? refusal,
  double scale = 1,
}) async {
  final fake = _FakeApi(refusal);
  tester.view.devicePixelRatio = 1;
  tester.view.physicalSize = const Size(390, 844);
  addTearDown(tester.view.reset);
  final router = GoRouter(
    routes: [
      GoRoute(path: '/', builder: (_, _) => const RecycleBinScreen()),
      GoRoute(
        path: '/accounts/:id',
        builder: (_, s) => Text('Account ${s.pathParameters['id']}'),
      ),
    ],
  );
  addTearDown(router.dispose);
  await tester.pumpWidget(
    ProviderScope(
      overrides: [
        isOrgAdminProvider.overrideWithValue(admin),
        recycleBinApiProvider.overrideWithValue(fake),
        recycleBinProvider.overrideWith(
          (ref, offset) async => api.RecycleBinListResponse.fromJson({
            'count': count,
            'days': 30,
            'results': rows ?? [_row],
          }),
        ),
      ],
      child: MaterialApp.router(
        theme: AppTheme.light,
        routerConfig: router,
        builder: (context, child) => MediaQuery(
          data: MediaQuery.of(
            context,
          ).copyWith(textScaler: TextScaler.linear(scale)),
          child: child!,
        ),
      ),
    ),
  );
  await tester.pumpAndSettle();
  return fake;
}

void main() {
  testWidgets('a row says what it was and what went with it', (tester) async {
    await _pump(tester);
    expect(find.text('Acme'), findsOneWidget);
    expect(find.text('Account, with 2 deals and 1 ticket'), findsOneWidget);
    expect(find.textContaining('by Asha'), findsOneWidget);
    expect(find.textContaining('Kept until Dec 31, 2026'), findsOneWidget);
    expect(find.text('Older'), findsNothing);
  });

  testWidgets('restoring says so and opens the record', (tester) async {
    final fake = await _pump(tester);
    await tester.tap(find.text('Restore'));
    await tester.pumpAndSettle();
    expect(fake.calls, ['restore $_id']);
    expect(find.textContaining('no longer exists'), findsOneWidget);
    await tester.tap(find.text('Open'));
    await tester.pumpAndSettle();
    expect(find.text('Account $_record'), findsOneWidget);
  });

  testWidgets('a refused restore says why', (tester) async {
    await _pump(tester, refusal: 'Another account now uses the same name.');
    await tester.tap(find.text('Restore'));
    await tester.pumpAndSettle();
    expect(find.textContaining('uses the same name'), findsOneWidget);
    expect(find.text('Open'), findsNothing);
  });

  testWidgets('deleting for good asks first', (tester) async {
    final fake = await _pump(tester);
    await tester.tap(find.text('Delete now'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Keep it'));
    await tester.pumpAndSettle();
    expect(fake.calls, isEmpty);
    await tester.tap(find.text('Delete now'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Delete for good'));
    await tester.pumpAndSettle();
    expect(fake.calls, ['delete $_id']);
  });

  testWidgets('a member may restore but not delete for good', (tester) async {
    await _pump(tester, admin: false);
    expect(find.text('Restore'), findsOneWidget);
    expect(find.text('Delete now'), findsNothing);
    expect(find.textContaining('Records you deleted'), findsOneWidget);
  });

  testWidgets('an empty bin explains itself', (tester) async {
    await _pump(tester, rows: const [], count: 0);
    expect(find.textContaining('Nothing here'), findsOneWidget);
  });

  testWidgets('more than a page can be paged, at a large font', (tester) async {
    await _pump(tester, count: 30, scale: 1.5);
    expect(tester.takeException(), isNull);
    await tester.tap(find.text('Older'));
    await tester.pumpAndSettle();
    expect(find.text('Newer'), findsOneWidget);
    expect(find.text('Older'), findsNothing);
  });
}
