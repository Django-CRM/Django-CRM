import 'package:bottle_crm/core/theme/theme.dart';
import 'package:bottle_crm/data/models/deal.dart';
import 'package:bottle_crm/data/models/deal_board.dart';
import 'package:bottle_crm/providers/lookup_provider.dart';
import 'package:bottle_crm/widgets/cards/deal_card.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

/// A board card says how far the deal is through the steps of its stage, as
/// words ("1 of 3 steps"), and says nothing when the stage asks for none.
void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  final deal = Deal.fromJson({
    'id': 'd1',
    'name': 'Multi-site renewal for the regional hospital group, phase two',
    'stage': 'DEMO_BOOKED',
    'stage_label': 'Demo booked',
    'stage_kind': 'open',
    'amount': '125000',
    'aging_status': 'green',
    'account': {'id': 'a1', 'name': 'Northern Regional Hospitals Trust'},
  });

  Future<void> pump(WidgetTester tester, double textScale) async {
    tester.view.devicePixelRatio = 3.0;
    tester.view.physicalSize = const Size(390 * 3, 844 * 3);
    tester.platformDispatcher.textScaleFactorTestValue = textScale;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
    await tester.pumpWidget(
      ProviderScope(
        overrides: [usersProvider.overrideWithValue(const [])],
        child: MaterialApp(
          theme: AppTheme.light,
          home: Scaffold(
            body: ListView(
              padding: const EdgeInsets.all(16),
              children: [
                DealCard(
                  deal: deal,
                  steps: const DealCardSteps(done: 1, total: 3),
                ),
                DealCard(deal: deal),
              ],
            ),
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();
  }

  for (final scale in [1.0, 1.3]) {
    testWidgets('shows the steps only where there are some, at $scale', (
      tester,
    ) async {
      await pump(tester, scale);

      expect(tester.takeException(), isNull);
      expect(find.byType(DealStepsLeft), findsOneWidget);
      expect(find.text('1 of 3 steps'), findsOneWidget);
    });
  }

  testWidgets('a screen reader reads the steps as words', (tester) async {
    final semantics = tester.ensureSemantics();
    await pump(tester, 1.0);

    // The card merges its text into one label, so the steps are part of it.
    expect(find.bySemanticsLabel(RegExp('1 of 3 steps')), findsOneWidget);
    semantics.dispose();
  });
}
