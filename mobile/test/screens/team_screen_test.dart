import 'dart:async';

import 'package:bottle_crm/core/theme/theme.dart';
import 'package:bottle_crm/data/models/profile.dart';
import 'package:bottle_crm/data/models/team_member.dart';
import 'package:bottle_crm/providers/profile_provider.dart';
import 'package:bottle_crm/providers/team_provider.dart';
import 'package:bottle_crm/screens/settings/team_screen.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

TeamMember _person(String name, {String role = 'USER', bool active = true}) =>
    TeamMember(
      id: 'p-$name',
      userId: 'u-$name',
      name: name,
      email: '$name@example.com',
      role: role,
      isActive: active,
    );

class _FakeTeam extends TeamNotifier {
  final saved = <(String?, String, Set<String>)>[];
  final roles = <(String, String)>[];

  @override
  Future<TeamListData> build() async => TeamListData(
    active: [
      _person('Ada', role: 'ADMIN'),
      _person('Mia'),
      _person('Sam'),
    ],
    inactive: [_person('Gone', active: false), _person('Old', active: false)],
    teams: const [
      OrgTeam(id: 't1', name: 'North', memberIds: {'p-Sam', 'p-Gone'}),
    ],
  );

  @override
  Future<ApiResponse<Map<String, dynamic>>> saveTeam({
    String? id,
    required String name,
    required Set<String> memberIds,
  }) async {
    saved.add((id, name, memberIds));
    return ApiResponse(success: true, data: const {}, statusCode: 200);
  }

  @override
  Future<ApiResponse<Map<String, dynamic>>> setRole({
    required String userId,
    required String role,
  }) async {
    roles.add((userId, role));
    return ApiResponse(success: true, data: const {}, statusCode: 200);
  }
}

class _NoProfile extends ProfileNotifier {
  @override
  Future<Profile> build() => Completer<Profile>().future;
}

void main() {
  late _FakeTeam team;

  Future<void> open(WidgetTester tester) async {
    tester.view.physicalSize = const Size(390, 844);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    team = _FakeTeam();
    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          teamProvider.overrideWith(() => team),
          profileProvider.overrideWith(_NoProfile.new),
        ],
        child: MaterialApp(theme: AppTheme.light, home: TeamScreen()),
      ),
    );
    await tester.pumpAndSettle();
  }

  testWidgets('a member can be made a manager', (tester) async {
    await open(tester);
    await tester.tap(find.byTooltip('More for Mia'));
    await tester.pumpAndSettle();
    expect(find.text('Make a member'), findsNothing);
    await tester.tap(find.text('Make a manager'));
    await tester.pumpAndSettle();
    expect(team.roles, [('u-Mia', 'MANAGER')]);
    expect(find.text('Mia is now a manager.'), findsOneWidget);
  });

  testWidgets('editing a team keeps a deactivated member in it', (
    tester,
  ) async {
    await open(tester);
    await tester.scrollUntilVisible(find.text('North'), 200);
    await tester.tap(find.text('North'));
    await tester.pumpAndSettle();
    final sheet = find.byType(BottomSheet);
    Finder tile(String name) => find.descendant(
      of: sheet,
      matching: find.widgetWithText(CheckboxListTile, name),
    );
    expect(tile('Gone'), findsOneWidget);
    expect(tile('Old'), findsNothing);
    await tester.tap(tile('Mia'));
    await tester.tap(tile('Sam'));
    await tester.pump();
    await tester.tap(find.text('Save team'));
    await tester.pumpAndSettle();
    expect(team.saved.single.$1, 't1');
    expect(team.saved.single.$3, {'p-Mia', 'p-Gone'});
    expect(tester.takeException(), isNull);
  });

  testWidgets('a new team needs a name', (tester) async {
    await open(tester);
    await tester.scrollUntilVisible(find.text('New team'), 200);
    await tester.tap(find.text('New team'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Save team'));
    await tester.pumpAndSettle();
    expect(find.text('Give the team a name.'), findsOneWidget);
    await tester.enterText(find.byType(TextField), 'South');
    await tester.tap(find.text('Save team'));
    await tester.pumpAndSettle();
    final (id, name, members) = team.saved.single;
    expect((id, name), (null, 'South'));
    expect(members, isEmpty);
  });
}
