import 'package:bottle_crm/core/theme/theme.dart';
import 'package:bottle_crm/data/models/models.dart';
import 'package:bottle_crm/data/models/payment_reminders.dart';
import 'package:bottle_crm/providers/invoices_provider.dart';
import 'package:bottle_crm/screens/invoices/invoice_detail_screen.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import '../../support/modules_fixtures.dart';

/// The payment reminder settings: what they say, what they send, and changing
/// them on an invoice that is already out.
void main() {
  test('the sentence matches what the daily job sends', () {
    const base = PaymentReminders();
    String says(PaymentReminders r) => r.summary;
    expect(
      says(base),
      'The customer is emailed once, 3 days before the due date, and once, '
      '7 days after it.',
    );
    expect(
      says(base.copyWith(daysBefore: 0, daysAfter: 1)),
      'The customer is emailed once, 1 day after the due date.',
    );
    expect(
      says(base.copyWith(weekly: true, daysBefore: 14)),
      'The customer is emailed every week from 14 days before the due date, '
      'and every week from 7 days after it until it is paid.',
    );
    for (final off in [
      base.copyWith(enabled: false),
      base.copyWith(daysBefore: 0, daysAfter: 0),
    ]) {
      expect(says(off), 'No reminders are sent.');
    }
  });

  test('switched off, the days are left as they were', () {
    expect(const PaymentReminders(enabled: false).toPayload(), {
      'reminder_enabled': false,
    });
    expect(const PaymentReminders(weekly: true).toPayload(), {
      'reminder_enabled': true,
      'reminder_days_before': 3,
      'reminder_days_after': 7,
      'reminder_frequency': 'WEEKLY',
    });
  });

  Future<_FakeInvoices> pump(WidgetTester tester, String status) async {
    tester.view.physicalSize = const Size(390, 844);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    final invoices = _FakeInvoices(status);
    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          ...modulesOverrides(FakeOrgModules(() async => modulesAnswer())),
          invoicesProvider.overrideWith(() => invoices),
        ],
        child: MaterialApp(
          theme: AppTheme.light,
          builder: (context, child) => MediaQuery(
            data: MediaQuery.of(
              context,
            ).copyWith(textScaler: const TextScaler.linear(1.3)),
            child: child!,
          ),
          home: const InvoiceDetailScreen(invoiceId: 'inv-1'),
        ),
      ),
    );
    await tester.pumpAndSettle();
    return invoices;
  }

  testWidgets('a sent invoice shows them and can change them', (tester) async {
    final invoices = await pump(tester, 'Sent');
    final change = find.text('Change reminders');
    await tester.scrollUntilVisible(change, 150);
    await tester.pumpAndSettle();
    expect(find.textContaining('once, 5 days before'), findsOneWidget);
    expect(find.textContaining('2 sent so far.'), findsOneWidget);

    await tester.tap(change);
    await tester.pumpAndSettle();
    final before = find.widgetWithText(TextFormField, 'Days before due');
    await tester.enterText(before, '400');
    await tester.enterText(before, '10');
    await tester.enterText(
      find.widgetWithText(TextFormField, 'Days after due'),
      '',
    );
    await tester.pumpAndSettle();
    expect(tester.takeException(), isNull);
    final save = find.text('Save');
    await tester.ensureVisible(save);
    await tester.tap(save);
    await tester.pumpAndSettle();

    expect(invoices.saved.single.toPayload(), {
      'reminder_enabled': true,
      'reminder_days_before': 10,
      'reminder_days_after': 0,
      'reminder_frequency': 'ONCE',
    });
    expect(find.text('Reminders saved'), findsOneWidget);
  });

  testWidgets('a paid invoice offers none', (tester) async {
    await pump(tester, 'Paid');
    await tester.drag(find.byType(ListView), const Offset(0, -2000));
    await tester.pumpAndSettle();
    expect(find.text('Change reminders'), findsNothing);
  });
}

class _FakeInvoices extends InvoicesNotifier {
  _FakeInvoices(this.status);

  final String status;
  final List<PaymentReminders> saved = [];

  @override
  Future<InvoicesListData> build() async => const InvoicesListData();

  @override
  Future<Invoice?> getInvoice(String id) async => Invoice.fromJson({
    'id': id,
    'invoice_number': 'INV-1',
    'status': status,
    'currency': 'USD',
    'reminder_enabled': true,
    'reminder_days_before': 5,
    'reminder_days_after': 7,
    'reminder_frequency': 'ONCE',
    'reminder_count': 2,
  });

  @override
  Future<String?> updateReminders(String id, PaymentReminders reminders) async {
    saved.add(reminders);
    return null;
  }
}
