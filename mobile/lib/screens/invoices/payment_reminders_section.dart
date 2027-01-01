import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../../core/theme/theme.dart';
import '../../data/models/payment_reminders.dart';

/// The payment reminder settings of one invoice, on the new invoice form and
/// in the sheet the invoice page opens.
class PaymentRemindersSection extends StatelessWidget {
  const PaymentRemindersSection({
    super.key,
    required this.value,
    required this.onChanged,
  });

  final PaymentReminders value;
  final ValueChanged<PaymentReminders> onChanged;

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Material(
          type: MaterialType.transparency,
          child: SwitchListTile(
            contentPadding: EdgeInsets.zero,
            value: value.enabled,
            onChanged: (v) => onChanged(value.copyWith(enabled: v)),
            title: const Text('Email payment reminders'),
          ),
        ),
        if (value.enabled) ...[
          const SizedBox(height: 8),
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Expanded(
                child: _days(
                  'Days before due',
                  value.daysBefore,
                  (n) => onChanged(value.copyWith(daysBefore: n)),
                ),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: _days(
                  'Days after due',
                  value.daysAfter,
                  (n) => onChanged(value.copyWith(daysAfter: n)),
                ),
              ),
            ],
          ),
          const SizedBox(height: 12),
          DropdownButtonFormField<bool>(
            initialValue: value.weekly,
            isExpanded: true,
            decoration: const InputDecoration(
              labelText: 'How often',
              border: OutlineInputBorder(),
            ),
            items: const [
              DropdownMenuItem(value: false, child: Text('Once')),
              DropdownMenuItem(
                value: true,
                child: Text('Every week until paid'),
              ),
            ],
            onChanged: (v) => onChanged(value.copyWith(weekly: v)),
          ),
        ],
        const SizedBox(height: 8),
        Text(
          value.enabled
              ? '${value.summary} Use 0 for no reminder on that side.'
              : value.summary,
          style: AppTypography.caption.copyWith(color: AppColors.textSecondary),
        ),
      ],
    );
  }

  Widget _days(String label, int days, ValueChanged<int> onDays) {
    return TextFormField(
      initialValue: '$days',
      keyboardType: TextInputType.number,
      inputFormatters: [
        FilteringTextInputFormatter.digitsOnly,
        // The server takes at most 365.
        TextInputFormatter.withFunction(
          (old, next) => (int.tryParse(next.text) ?? 0) > 365 ? old : next,
        ),
      ],
      onChanged: (text) => onDays(int.tryParse(text) ?? 0),
      decoration: InputDecoration(
        labelText: label,
        border: const OutlineInputBorder(),
      ),
    );
  }
}

/// Edits them on a saved invoice. Resolves to the settings to save, or null
/// when the sheet is dismissed.
Future<PaymentReminders?> showPaymentRemindersSheet(
  BuildContext context,
  PaymentReminders value,
) {
  var edited = value;
  return showModalBottomSheet<PaymentReminders>(
    context: context,
    isScrollControlled: true,
    useSafeArea: true,
    backgroundColor: AppColors.surface,
    shape: const RoundedRectangleBorder(
      borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
    ),
    builder: (context) => StatefulBuilder(
      builder: (context, setState) => SingleChildScrollView(
        padding: EdgeInsets.fromLTRB(
          16,
          16,
          16,
          16 + MediaQuery.viewInsetsOf(context).bottom,
        ),
        child: SafeArea(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text('Payment reminders', style: AppTypography.h3),
              const SizedBox(height: 8),
              PaymentRemindersSection(
                value: edited,
                onChanged: (v) => setState(() => edited = v),
              ),
              const SizedBox(height: 16),
              SizedBox(
                height: 46,
                child: FilledButton(
                  onPressed: () => Navigator.of(context).pop(edited),
                  child: const Text('Save'),
                ),
              ),
            ],
          ),
        ),
      ),
    ),
  );
}
