import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';

import '../../core/theme/theme.dart';
import '../../data/models/lookup_models.dart';
import '../../providers/accounts_provider.dart';
import '../../providers/contacts_provider.dart';
import '../../providers/lookup_provider.dart';
import '../../providers/profile_provider.dart';

/// Makes the account a form asks for, without leaving the form. Null when
/// dismissed. The new account joins the pickers, so the form can select it.
Future<AccountLookup?> showNewAccountDialog(BuildContext context) =>
    showDialog<AccountLookup>(
      context: context,
      builder: (_) => const _QuickAddDialog<AccountLookup>(
        title: 'New account',
        hint: 'The company or person you sell to.',
        fields: ['Account name'],
        save: _saveAccount,
      ),
    );

/// The same for a contact, who belongs to [account].
Future<ContactLookup?> showNewContactDialog(
  BuildContext context,
  AccountLookup account,
) => showDialog<ContactLookup>(
  context: context,
  builder: (_) => _QuickAddDialog<ContactLookup>(
    title: 'New contact',
    hint: 'The document is sent to this email. You can add it later.',
    fields: const ['First name', 'Last name', _email],
    save: (ref, values) => _saveContact(ref, values, account),
  ),
);

const _email = 'Email (optional)';

/// The theme's buttons fill a row of their own.
final _inRow = TextButton.styleFrom(minimumSize: AppLayout.buttonMinSizeInRow);

typedef _Saved<T> = ({T? row, String? error});

/// Theirs, so a member who is no admin still sees it in their own lists.
Future<List<String>> _owner(WidgetRef ref) async {
  try {
    final me = (await ref.read(profileProvider.future)).id;
    return [if (me.isNotEmpty) me];
  } catch (_) {
    return const [];
  }
}

Future<_Saved<AccountLookup>> _saveAccount(
  WidgetRef ref,
  List<String> values,
) async {
  final reply = await ref.read(accountsProvider.notifier).createAccount({
    'name': values[0],
    'assigned_to': await _owner(ref),
  });
  if (reply.id == null) return (row: null, error: reply.error);
  final row = AccountLookup(id: reply.id!, name: values[0]);
  ref.read(accountsLookupProvider.notifier).add(row);
  return (row: row, error: null);
}

Future<_Saved<ContactLookup>> _saveContact(
  WidgetRef ref,
  List<String> values,
  AccountLookup account,
) async {
  final reply = await ref.read(contactsProvider.notifier).createContact({
    'first_name': values[0],
    'last_name': values[1],
    if (values[2].isNotEmpty) 'email': values[2],
    'account': account.id,
    'assigned_to': await _owner(ref),
  });
  if (reply.id == null) return (row: null, error: reply.error);
  final row = ContactLookup(
    id: reply.id!,
    firstName: values[0],
    lastName: values[1],
    email: values[2],
    accountId: account.id,
    accountName: account.name,
  );
  ref.read(contactsLookupProvider.notifier).add(row);
  return (row: row, error: null);
}

/// Opens one of the dialogs above from under its picker.
class QuickAddButton extends StatelessWidget {
  const QuickAddButton({super.key, required this.label, this.onPressed});

  final String label;
  final VoidCallback? onPressed;

  @override
  Widget build(BuildContext context) => Align(
    alignment: Alignment.centerLeft,
    child: TextButton.icon(
      style: _inRow,
      onPressed: onPressed,
      icon: const Icon(LucideIcons.plus, size: 18),
      label: Text(label),
    ),
  );
}

class _QuickAddDialog<T> extends ConsumerStatefulWidget {
  const _QuickAddDialog({
    required this.title,
    required this.hint,
    required this.fields,
    required this.save,
  });

  final String title;
  final String hint;
  final List<String> fields;
  final Future<_Saved<T>> Function(WidgetRef ref, List<String> values) save;

  @override
  ConsumerState<_QuickAddDialog<T>> createState() => _QuickAddDialogState<T>();
}

class _QuickAddDialogState<T> extends ConsumerState<_QuickAddDialog<T>> {
  late final _texts = [for (final _ in widget.fields) TextEditingController()];
  bool _saving = false;
  String? _error;

  @override
  void dispose() {
    for (final text in _texts) {
      text.dispose();
    }
    super.dispose();
  }

  bool get _ready => [
    for (final (i, label) in widget.fields.indexed)
      label == _email || _texts[i].text.trim().isNotEmpty,
  ].every((filled) => filled);

  Future<void> _save() async {
    if (_saving || !_ready) return;
    setState(() {
      _saving = true;
      _error = null;
    });
    final saved = await widget.save(ref, [
      for (final text in _texts) text.text.trim(),
    ]);
    if (!mounted) return;
    if (saved.row != null) {
      Navigator.pop(context, saved.row);
      return;
    }
    setState(() {
      _saving = false;
      _error = saved.error ?? 'Could not save. Please try again.';
    });
  }

  @override
  Widget build(BuildContext context) => PopScope(
    canPop: !_saving,
    child: AlertDialog(
      title: Text(widget.title),
      scrollable: true,
      content: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          for (final (i, label) in widget.fields.indexed) ...[
            if (i > 0) const SizedBox(height: 12),
            TextField(
              controller: _texts[i],
              autofocus: i == 0,
              enabled: !_saving,
              maxLength: 255,
              keyboardType: label == _email
                  ? TextInputType.emailAddress
                  : TextInputType.name,
              textCapitalization: label == _email
                  ? TextCapitalization.none
                  : TextCapitalization.words,
              textInputAction: i == widget.fields.length - 1
                  ? TextInputAction.done
                  : TextInputAction.next,
              onChanged: (_) => setState(() {}),
              onSubmitted: i == widget.fields.length - 1
                  ? (_) => _save()
                  : null,
              decoration: InputDecoration(labelText: label, counterText: ''),
            ),
          ],
          const SizedBox(height: 8),
          Text(
            _error ?? widget.hint,
            style: AppTypography.caption.copyWith(
              color: _error == null
                  ? AppColors.textSecondary
                  : AppColors.danger700,
            ),
          ),
        ],
      ),
      actions: [
        TextButton(
          style: _inRow,
          onPressed: _saving ? null : () => Navigator.pop(context),
          child: const Text('Cancel'),
        ),
        TextButton(
          style: _inRow,
          onPressed: _saving || !_ready ? null : _save,
          child: Text(_saving ? 'Adding…' : 'Add'),
        ),
      ],
    ),
  );
}
