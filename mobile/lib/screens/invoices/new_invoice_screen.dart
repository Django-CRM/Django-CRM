import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:intl/intl.dart';

import '../../core/theme/theme.dart';
import '../../data/models/deal.dart' show Currency;
import '../../data/models/custom_field_definition.dart';
import '../../data/models/lookup_models.dart';
import '../../data/models/payment_reminders.dart';
import '../../providers/auth_provider.dart';
import '../../providers/invoices_provider.dart';
import '../../providers/lookup_provider.dart';
import '../../routes/app_router.dart';
import '../../services/org_date.dart';
import '../../widgets/forms/custom_fields_section.dart';
import 'document_adjustments.dart';
import 'invoice_format.dart';
import 'line_item_sheet.dart';
import 'payment_reminders_section.dart';
import '../../widgets/forms/quick_add.dart';

/// Raise an invoice.
///
/// The densest form in the web app, rebuilt for a 390px column. The web puts
/// the builder and a live preview side by side; there is no room for two
/// columns here, so the running total sits in a bar pinned above the keyboard
/// and the line items are cards you tap to edit rather than a grid of inputs.
///
/// Only what `InvoiceCreateSerializer` accepts is sent. `status` is read-only
/// server-side (a new invoice is always Draft), and the number, public token,
/// org, creator and every total are the server's to derive, so none appear
/// here. The one field the API requires that is easy to miss is
/// `invoice_title`: `Invoice.invoice_title` is not blank, so the form blocks
/// submit until it has one.
class NewInvoiceScreen extends ConsumerStatefulWidget {
  const NewInvoiceScreen({super.key});

  @override
  ConsumerState<NewInvoiceScreen> createState() => _NewInvoiceScreenState();
}

class _NewInvoiceScreenState extends ConsumerState<NewInvoiceScreen> {
  final _title = TextEditingController();
  final _notes = TextEditingController();

  String? _accountId;
  String? _contactId;
  late String _currency;
  DateTime _issueDate = orgToday();
  String _paymentTerms = 'NET_30';
  DateTime? _customDueDate;

  final List<LineItemDraft> _items = [];
  DocumentAdjustments _adjustments = const DocumentAdjustments();
  Map<String, dynamic> _customFields = {};
  Map<String, String> _customFieldErrors = const {};
  PaymentReminders _reminders = const PaymentReminders();
  bool _saving = false;
  String? _error;

  /// `invoices.models.PAYMENT_TERMS`.
  static const _terms = {
    'DUE_ON_RECEIPT': 'Due on receipt',
    'NET_15': 'Net 15',
    'NET_30': 'Net 30',
    'NET_45': 'Net 45',
    'NET_60': 'Net 60',
    'CUSTOM': 'Pick a date',
  };

  @override
  void initState() {
    super.initState();
    _currency =
        ref.read(selectedOrgProvider)?.defaultCurrency ?? Currency.usd.value;
  }

  @override
  void dispose() {
    _title.dispose();
    _notes.dispose();
    super.dispose();
  }

  String get _symbol => Currency.fromString(_currency).symbol;

  /// Lines with nothing on them are dropped rather than rejected, so a half
  /// typed row does not block the save.
  List<LineItemDraft> get _usableItems =>
      _items.where((i) => i.name.trim().isNotEmpty && i.quantity > 0).toList();

  /// The sent lines' `netAmount` summed, matching `InvoiceLineItem`. Shown as
  /// a guide only: the server recomputes every total on save and its figure
  /// is the one that ends up on the invoice.
  double get _subtotal =>
      _usableItems.fold(0, (sum, item) => sum + item.netAmount);

  bool get _ready =>
      _accountId != null &&
      _contactId != null &&
      _title.text.trim().isNotEmpty &&
      _usableItems.isNotEmpty &&
      _adjustments.isValidFor(_subtotal) &&
      !_saving;

  @override
  Widget build(BuildContext context) {
    final accounts = ref.watch(accountsLookupProvider);
    final contacts = ref.watch(contactsLookupProvider);
    final fieldDefs =
        ref.watch(customFieldDefinitionsProvider('Invoice')).value ??
        const <CustomFieldDefinition>[];

    return Scaffold(
      backgroundColor: AppColors.surfaceDim,
      appBar: AppBar(
        title: const Text('New invoice'),
        backgroundColor: AppColors.surface,
        elevation: 0,
        scrolledUnderElevation: 1,
      ),
      body: Column(
        children: [
          Expanded(
            child: ListView(
              padding: const EdgeInsets.only(bottom: 24),
              children: [
                if (_error != null)
                  Container(
                    width: double.infinity,
                    color: AppColors.danger50,
                    padding: const EdgeInsets.all(12),
                    child: Text(
                      _error!,
                      style: AppTypography.caption.copyWith(
                        color: AppColors.danger700,
                      ),
                    ),
                  ),
                _whoAndWhen(accounts, contacts),
                _lineItems(),
                _card('Discount, tax and shipping', [
                  AdjustmentsSection(
                    value: _adjustments,
                    subtotal: _subtotal,
                    symbol: _symbol,
                    showShipping: true,
                    onChanged: (value) => setState(() => _adjustments = value),
                  ),
                ]),
                _card('Payment reminders', [
                  PaymentRemindersSection(
                    value: _reminders,
                    onChanged: (v) => setState(() => _reminders = v),
                  ),
                ]),
                _extras(),
                if (fieldDefs.isNotEmpty) _customFieldsCard(fieldDefs),
              ],
            ),
          ),
          _totalBar(),
        ],
      ),
    );
  }

  // -------------------------------------------------------------------------
  // Who and when
  // -------------------------------------------------------------------------

  Future<void> _addAccount() async {
    final account = await showNewAccountDialog(context);
    if (account == null || !mounted) return;
    setState(() {
      _accountId = account.id;
      _contactId = null;
    });
  }

  Future<void> _addContact() async {
    final account = (ref.read(accountsLookupProvider).value ?? const [])
        .where((a) => a.id == _accountId)
        .firstOrNull;
    if (account == null) return;
    final contact = await showNewContactDialog(context, account);
    if (contact == null || !mounted) return;
    setState(() => _contactId = contact.id);
  }

  Widget _whoAndWhen(
    AsyncValue<List<AccountLookup>> accounts,
    AsyncValue<List<ContactLookup>> contacts,
  ) {
    final options = _contactOptions(contacts.value ?? const []);

    return _card('Who and when', [
      DropdownButtonFormField<String>(
        initialValue: _accountId,
        isExpanded: true,
        decoration: const InputDecoration(
          labelText: 'Account',
          border: OutlineInputBorder(),
        ),
        items: [
          for (final a in accounts.value ?? const <AccountLookup>[])
            DropdownMenuItem(value: a.id, child: Text(a.name)),
        ],
        onChanged: (value) => setState(() {
          _accountId = value;
          // The chosen contact may not be billable for the new account, and
          // silently keeping it would submit a pairing the API refuses.
          if (_contactId != null) {
            final kept = (contacts.value ?? const <ContactLookup>[])
                .where((c) => c.id == _contactId)
                .firstOrNull;
            if (kept == null || !kept.billableFor(value)) _contactId = null;
          }
        }),
      ),
      QuickAddButton(label: 'New account', onPressed: _addAccount),
      const SizedBox(height: 4),
      DropdownButtonFormField<String>(
        initialValue: _contactId,
        isExpanded: true,
        decoration: InputDecoration(
          labelText: 'Bill to',
          border: const OutlineInputBorder(),
          helperText: _accountId == null ? 'Pick an account first' : null,
        ),
        items: [
          for (final c in options)
            DropdownMenuItem(
              value: c.id,
              child: Text(
                c.accountName == null
                    ? c.fullName
                    : '${c.fullName} · ${c.accountName}',
                overflow: TextOverflow.ellipsis,
              ),
            ),
        ],
        onChanged: _accountId == null
            ? null
            : (value) => setState(() => _contactId = value),
      ),
      if (_accountId != null)
        QuickAddButton(label: 'New contact', onPressed: _addContact),
      const SizedBox(height: 12),
      TextField(
        controller: _title,
        textCapitalization: TextCapitalization.sentences,
        onChanged: (_) => setState(() {}),
        decoration: const InputDecoration(
          labelText: 'What it is for',
          hintText: 'March retainer',
          border: OutlineInputBorder(),
        ),
      ),
      const SizedBox(height: 12),
      Row(
        children: [
          Expanded(
            child: _dateField(
              label: 'Issued',
              value: _issueDate,
              onPick: (d) => setState(() => _issueDate = d),
            ),
          ),
          const SizedBox(width: 8),
          Expanded(
            child: DropdownButtonFormField<String>(
              initialValue: _paymentTerms,
              isExpanded: true,
              decoration: const InputDecoration(
                labelText: 'Terms',
                border: OutlineInputBorder(),
              ),
              items: [
                for (final entry in _terms.entries)
                  DropdownMenuItem(value: entry.key, child: Text(entry.value)),
              ],
              onChanged: (value) =>
                  setState(() => _paymentTerms = value ?? _paymentTerms),
            ),
          ),
        ],
      ),
      // Only for CUSTOM. On every other term the server derives the due date
      // from the issue date, so asking for it would invite a contradiction.
      if (_paymentTerms == 'CUSTOM') ...[
        const SizedBox(height: 12),
        _dateField(
          label: 'Due',
          value: _customDueDate,
          onPick: (d) => setState(() => _customDueDate = d),
        ),
      ],
    ]);
  }

  /// Contacts offerable for the chosen account.
  ///
  /// Mirrors `InvoiceCreateSerializer.validate`, which refuses only a contact
  /// carrying a *different* account: an unbound one attaches to anyone. That
  /// matters more than it looks, because the `account` FK on Contact is
  /// usually empty (the populated link is the `Account.contacts` M2M, which
  /// this rule does not consult). Filtering on strict equality would leave the
  /// picker all but empty.
  List<ContactLookup> _contactOptions(List<ContactLookup> all) {
    if (_accountId == null) return const [];
    return all.where((c) => c.billableFor(_accountId)).toList();
  }

  Widget _dateField({
    required String label,
    required DateTime? value,
    required ValueChanged<DateTime> onPick,
  }) {
    return InkWell(
      onTap: () async {
        final picked = await showDatePicker(
          context: context,
          initialDate: value ?? orgToday(),
          firstDate: DateTime(2000),
          lastDate: DateTime(2100),
        );
        if (picked != null) onPick(picked);
      },
      child: InputDecorator(
        decoration: InputDecoration(
          labelText: label,
          border: const OutlineInputBorder(),
        ),
        child: Text(
          value == null
              ? 'Pick a date'
              : DateFormat('d MMM yyyy').format(value),
          style: AppTypography.body.copyWith(
            color: value == null
                ? AppColors.textSecondary
                : AppColors.textPrimary,
          ),
        ),
      ),
    );
  }

  // -------------------------------------------------------------------------
  // Line items
  // -------------------------------------------------------------------------

  Widget _lineItems() {
    return _card('What you are billing', [
      LineItemsSection(
        items: _items,
        symbol: _symbol,
        emptyHint: 'An invoice needs at least one line.',
        onChanged: (items) => setState(() {
          _items
            ..clear()
            ..addAll(items);
        }),
      ),
    ]);
  }

  // -------------------------------------------------------------------------
  // Extras
  // -------------------------------------------------------------------------

  Widget _extras() {
    return _card('Anything else', [
      DropdownButtonFormField<String>(
        initialValue: _currency,
        isExpanded: true,
        decoration: const InputDecoration(
          labelText: 'Currency',
          border: OutlineInputBorder(),
        ),
        items: [
          for (final c in Currency.values)
            DropdownMenuItem(value: c.value, child: Text(c.label)),
        ],
        onChanged: (value) => setState(() => _currency = value ?? _currency),
      ),
      const SizedBox(height: 12),
      TextField(
        controller: _notes,
        maxLines: 3,
        textCapitalization: TextCapitalization.sentences,
        decoration: const InputDecoration(
          labelText: 'Notes for the client (optional)',
          border: OutlineInputBorder(),
        ),
      ),
    ]);
  }

  /// Shown only when the org has invoice fields. The server enforces
  /// required ones too; checking here keeps a refusal off the whole form.
  Widget _customFieldsCard(List<CustomFieldDefinition> definitions) {
    return _card('Custom fields', [
      CustomFieldsSection(
        heading: false,
        definitions: definitions,
        values: _customFields,
        errors: _customFieldErrors,
        onChanged: (next, errors) => setState(() {
          _customFields = next;
          _customFieldErrors = errors;
        }),
      ),
    ]);
  }

  /// False, with the fields marked, when a required one is empty or a number
  /// is not one.
  bool _customFieldsReady(List<CustomFieldDefinition> definitions) {
    final missing = customFieldProblems(definitions, _customFields);
    if (missing.isEmpty) return true;
    setState(() {
      _customFieldErrors = missing;
      _error = 'Fill in the required custom fields.';
    });
    return false;
  }

  // -------------------------------------------------------------------------
  // The pinned total and submit
  // -------------------------------------------------------------------------

  Widget _totalBar() {
    return Container(
      decoration: BoxDecoration(
        color: AppColors.surface,
        border: Border(top: BorderSide(color: AppColors.gray200)),
      ),
      padding: EdgeInsets.only(
        left: 16,
        right: 16,
        top: 10,
        bottom: MediaQuery.of(context).viewInsets.bottom + 10,
      ),
      child: SafeArea(
        top: false,
        child: Row(
          children: [
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                mainAxisSize: MainAxisSize.min,
                children: [
                  Text(
                    money(_adjustments.total(_subtotal), _symbol),
                    style: AppTypography.h3.copyWith(
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                  Text(
                    // The server's ladder, previewed; its figure is the one
                    // that ends up on the invoice.
                    'with discount, tax and shipping',
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: AppTypography.caption.copyWith(
                      color: AppColors.textSecondary,
                    ),
                  ),
                ],
              ),
            ),
            const SizedBox(width: 12),
            Flexible(
              child: SizedBox(
                height: 46,
                child: FilledButton(
                  onPressed: _ready ? _submit : null,
                  child: _saving
                      ? const SizedBox(
                          width: 18,
                          height: 18,
                          child: CircularProgressIndicator(strokeWidth: 2),
                        )
                      : const FittedBox(
                          fit: BoxFit.scaleDown,
                          child: Text('Create draft'),
                        ),
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }

  Future<void> _submit() async {
    final fieldDefs =
        ref.read(customFieldDefinitionsProvider('Invoice')).value ??
        const <CustomFieldDefinition>[];
    if (!_customFieldsReady(fieldDefs)) return;
    setState(() {
      _saving = true;
      _error = null;
    });

    final payload = <String, dynamic>{
      'account_id': _accountId,
      'contact_id': _contactId,
      'invoice_title': _title.text.trim(),
      'currency': _currency,
      'issue_date': DateFormat('yyyy-MM-dd').format(_issueDate),
      'payment_terms': _paymentTerms,
      'line_items': [
        for (var i = 0; i < _usableItems.length; i++)
          _usableItems[i].toPayload(order: i),
      ],
      if (_paymentTerms == 'CUSTOM' && _customDueDate != null)
        'due_date': DateFormat('yyyy-MM-dd').format(_customDueDate!),
      if (_notes.text.trim().isNotEmpty) 'notes': _notes.text.trim(),
      ..._adjustments.toPayload(),
      ..._reminders.toPayload(),
      if (fieldDefs.isNotEmpty)
        'custom_fields': sendableCustomFields(fieldDefs, _customFields),
    };

    final result = await ref
        .read(invoicesProvider.notifier)
        .createInvoice(payload);
    if (!mounted) return;
    setState(() => _saving = false);

    if (result.error != null) {
      setState(() => _error = result.error);
      return;
    }
    ScaffoldMessenger.of(
      context,
    ).showSnackBar(const SnackBar(content: Text('Draft invoice created')));
    final id = result.invoiceId;
    if (id != null && id.isNotEmpty) {
      // Replace rather than push: going back to a form that has already been
      // submitted invites a second identical invoice.
      context.pushReplacement('${AppRoutes.invoices}/$id');
    } else {
      context.pop();
    }
  }

  Widget _card(String title, List<Widget> children) {
    return Container(
      margin: const EdgeInsets.only(top: 8),
      color: AppColors.surface,
      padding: const EdgeInsets.fromLTRB(16, 14, 16, 16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            title,
            style: AppTypography.caption.copyWith(
              color: AppColors.textSecondary,
              fontWeight: FontWeight.w600,
            ),
          ),
          const SizedBox(height: 12),
          ...children,
        ],
      ),
    );
  }
}
