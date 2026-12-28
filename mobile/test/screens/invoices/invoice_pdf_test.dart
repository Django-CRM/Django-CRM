import 'dart:async';

import 'package:bottle_crm/core/theme/theme.dart';
import 'package:bottle_crm/data/models/models.dart';
import 'package:bottle_crm/providers/invoices_provider.dart';
import 'package:bottle_crm/screens/invoices/invoice_detail_screen.dart';
import 'package:bottle_crm/services/attachment_upload.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import '../../support/modules_fixtures.dart';

/// Download PDF on an invoice (#1013, PARITY B10): the button saves what
/// `GET /api/invoices/<id>/pdf/` returns, is off while it is fetched, and a
/// refusal shows the server's message.
void main() {
  late List<({String url, String fileName})> asked;

  Future<void> pump(
    WidgetTester tester,
    Future<AttachmentDownloadResult> Function() answer,
  ) async {
    asked = [];
    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          ...modulesOverrides(FakeOrgModules(() async => modulesAnswer())),
          invoicesProvider.overrideWith(_FakeInvoices.new),
        ],
        child: MaterialApp(
          theme: AppTheme.light,
          home: InvoiceDetailScreen(
            invoiceId: 'inv-1',
            download: ({required url, required fileName}) {
              asked.add((url: url, fileName: fileName));
              return answer();
            },
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();
  }

  IconButton button(WidgetTester tester) => tester.widget<IconButton>(
    find.ancestor(
      of: find.byTooltip('Download PDF'),
      matching: find.byType(IconButton),
    ),
  );

  testWidgets('saves the invoice PDF and is off while it is fetched', (
    tester,
  ) async {
    final reply = Completer<AttachmentDownloadResult>();
    await pump(tester, () => reply.future);

    expect(find.byTooltip('Download PDF'), findsOneWidget);
    expect(button(tester).onPressed, isNotNull);

    await tester.tap(find.byTooltip('Download PDF'));
    await tester.pump();
    expect(asked.single.url, endsWith('/invoices/inv-1/pdf/'));
    expect(asked.single.fileName, 'Invoice_INV-1.pdf');
    expect(button(tester).onPressed, isNull);

    reply.complete(const AttachmentDownloadResult(success: true));
    await tester.pumpAndSettle();
    expect(button(tester).onPressed, isNotNull);
    expect(find.byType(SnackBar), findsNothing);
  });

  testWidgets('a failed download shows the server message', (tester) async {
    await pump(
      tester,
      () async => const AttachmentDownloadResult(
        success: false,
        error: 'PDF generation unavailable',
      ),
    );

    await tester.tap(find.byTooltip('Download PDF'));
    await tester.pumpAndSettle();
    expect(find.text('PDF generation unavailable'), findsOneWidget);
    // The button is back, so it can be tried again.
    expect(button(tester).onPressed, isNotNull);
  });
}

class _FakeInvoices extends InvoicesNotifier {
  @override
  Future<InvoicesListData> build() async => const InvoicesListData();

  @override
  Future<Invoice?> getInvoice(String id) async => Invoice.fromJson({
    'id': id,
    'invoice_number': 'INV-1',
    'invoice_title': 'Retainer',
    'status': 'Sent',
    'currency': 'USD',
    'subtotal': '200.00',
    'discount_amount': '0.00',
    'tax_amount': '0.00',
    'shipping_amount': '0.00',
    'total_amount': '200.00',
    'amount_paid': '0.00',
    'amount_due': '200.00',
    'line_items': [],
    'payments': [],
  });
}
