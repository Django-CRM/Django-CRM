import 'package:bottle_crm/core/theme/theme.dart';
import 'package:bottle_crm/data/models/interaction.dart';
import 'package:bottle_crm/services/after_tap.dart';
import 'package:bottle_crm/widgets/interactions/log_interaction_sheet.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  const lead = (home: InteractionHome.lead, id: 'l1');
  final now = DateTime(2026, 10, 24, 10, 30);
  late List<Map<String, dynamic>> saved;

  Future<void> pumpSheet(WidgetTester tester, {PendingTap? tap}) async {
    saved = [];
    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.light,
        home: Scaffold(
          body: LogInteractionSheet(
            target: lead,
            save: (draft) async {
              saved.add(draft.toJson());
              return 'Stay open';
            },
            clock: () => now,
            tap: tap,
          ),
        ),
      ),
    );
  }

  Future<void> submit(WidgetTester tester) async {
    await tester.ensureVisible(find.byType(FilledButton));
    await tester.tap(find.byType(FilledButton));
    await tester.pumpAndSettle();
  }

  /// Picks [day] of October 2026, then types the time.
  Future<void> pickWhen(
    WidgetTester tester, {
    required String day,
    required String hour,
    required String minute,
    required String period,
  }) async {
    final field = find.widgetWithText(InputDecorator, 'When');
    await tester.ensureVisible(field);
    await tester.tap(field);
    await tester.pumpAndSettle();
    await tester.tap(find.text(day));
    await tester.tap(find.text('OK'));
    await tester.pumpAndSettle();
    await tester.tap(find.byTooltip('Switch to text input mode'));
    await tester.pumpAndSettle();
    final fields = find.descendant(
      of: find.byType(TimePickerDialog),
      matching: find.byType(TextField),
    );
    await tester.enterText(fields.at(0), hour);
    await tester.enterText(fields.at(1), minute);
    await tester.tap(find.text(period));
    await tester.tap(find.text('OK'));
    await tester.pumpAndSettle();
  }

  testWidgets('left alone it logs an outgoing call, now', (tester) async {
    await pumpSheet(tester);
    expect(find.text('Now'), findsOneWidget);
    await submit(tester);
    expect(saved.single, {
      'kind': 'call',
      'direction': 'outbound',
      'occurred_at': now.toUtc().toIso8601String(),
      'origin': 'manual',
      'lead': 'l1',
    });
  });

  testWidgets('an incoming email from yesterday with a subject', (
    tester,
  ) async {
    await pumpSheet(tester);
    await tester.tap(find.text('Email'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Incoming'));
    await pickWhen(tester, day: '23', hour: '4', minute: '15', period: 'PM');
    expect(find.text('23 Oct 2026, 4:15 PM'), findsOneWidget);
    await tester.enterText(
      find.widgetWithText(TextField, 'Subject'),
      'Viewing on Friday',
    );
    await submit(tester);
    expect(saved.single, {
      'kind': 'email',
      'direction': 'inbound',
      'occurred_at': DateTime(2026, 10, 23, 16, 15).toUtc().toIso8601String(),
      'subject': 'Viewing on Friday',
      'origin': 'manual',
      'lead': 'l1',
    });
  });

  testWidgets('a later time today is refused and nothing changes', (
    tester,
  ) async {
    await pumpSheet(tester);
    await pickWhen(tester, day: '24', hour: '11', minute: '00', period: 'AM');
    expect(find.text('That time is in the future.'), findsOneWidget);
    expect(find.text('Now'), findsOneWidget);
    await submit(tester);
    expect(saved.single['occurred_at'], now.toUtc().toIso8601String());
  });

  testWidgets('a chosen time can go back to now', (tester) async {
    await pumpSheet(tester);
    await pickWhen(tester, day: '20', hour: '9', minute: '00', period: 'AM');
    await tester.tap(find.byTooltip('Use the current time'));
    await tester.pumpAndSettle();
    expect(find.text('Now'), findsOneWidget);
  });

  testWidgets('a meeting asks for no direction and sends none', (tester) async {
    await pumpSheet(tester);
    await tester.tap(find.text('Incoming'));
    await tester.tap(find.text('Meeting'));
    await tester.pumpAndSettle();
    expect(find.text('Incoming'), findsNothing);
    expect(find.text('Subject'), findsOneWidget);
    await submit(tester);
    expect(saved.single['direction'], 'outbound');
  });

  testWidgets('after a tap it asks for no direction and no time', (
    tester,
  ) async {
    final tappedAt = DateTime(2026, 10, 24, 10, 20);
    await pumpSheet(
      tester,
      tap: PendingTap(
        kind: InteractionKind.call,
        target: lead,
        personName: 'Maria',
        tappedAt: tappedAt,
      ),
    );
    expect(find.text('Incoming'), findsNothing);
    expect(find.text('When'), findsNothing);
    await submit(tester);
    expect(saved.single['direction'], 'outbound');
    expect(saved.single['occurred_at'], tappedAt.toUtc().toIso8601String());
  });
}
