import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';

import '../../core/theme/theme.dart';
import '../../data/api/schema.g.dart' as api;
import '../../providers/email_templates_provider.dart';
import '../../widgets/common/badge.dart';
import '../../widgets/common/button_wrap.dart';

/// Emails people send often, filled in for a lead or a contact when Email is
/// pressed on their page. Anyone keeps their own; an admin shares one.
class EmailTemplatesScreen extends ConsumerWidget {
  const EmailTemplatesScreen({super.key});

  Future<void> _edit(
    BuildContext context,
    WidgetRef ref, [
    api.EmailTemplate? existing,
  ]) async {
    final saved = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      useSafeArea: true,
      builder: (context) => _TemplateSheet(existing: existing),
    );
    if (saved == true && context.mounted) _snack(context, 'Template saved');
  }

  Future<void> _delete(
    BuildContext context,
    WidgetRef ref,
    api.EmailTemplate template,
  ) async {
    final sure = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text('Delete ${template.name}?'),
        content: Text(
          template.shared == true
              ? 'It goes for everyone, and cannot be brought back.'
              : 'It cannot be brought back.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(false),
            child: const Text('Cancel'),
          ),
          TextButton(
            onPressed: () => Navigator.of(context).pop(true),
            style: TextButton.styleFrom(foregroundColor: AppColors.danger600),
            child: const Text('Delete'),
          ),
        ],
      ),
    );
    if (sure != true || !context.mounted) return;
    final error = await ref
        .read(emailTemplatesProvider.notifier)
        .remove(template.id ?? '');
    if (context.mounted) _snack(context, error ?? 'Template deleted');
  }

  void _snack(BuildContext context, String message) => ScaffoldMessenger.of(
    context,
  ).showSnackBar(SnackBar(content: Text(message)));

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final async = ref.watch(emailTemplatesProvider);
    final templates = async.value?.results ?? const <api.EmailTemplate>[];
    return Scaffold(
      backgroundColor: AppColors.surfaceDim,
      appBar: AppBar(
        title: const Text('Email templates'),
        backgroundColor: AppColors.surface,
        elevation: 0,
        scrolledUnderElevation: 1,
        actions: [
          if (async.hasValue)
            IconButton(
              icon: const Icon(LucideIcons.plus),
              tooltip: 'New template',
              onPressed: () => _edit(context, ref),
            ),
        ],
      ),
      body: async.isLoading
          ? const Center(child: CircularProgressIndicator())
          : async.hasError
          ? _Message(
              text: 'Could not load the templates.',
              action: 'Try again',
              onPressed: () =>
                  ref.read(emailTemplatesProvider.notifier).refresh(),
            )
          : templates.isEmpty
          ? _Message(
              text:
                  'Write an email once, then open it from any lead or contact '
                  'with their name filled in.',
              action: 'Write a template',
              onPressed: () => _edit(context, ref),
            )
          : RefreshIndicator(
              onRefresh: () =>
                  ref.read(emailTemplatesProvider.notifier).refresh(),
              child: ListView(
                padding: const EdgeInsets.only(bottom: 96),
                children: [
                  for (final t in templates)
                    _TemplateRow(
                      template: t,
                      onEdit: () => _edit(context, ref, t),
                      onDelete: () => _delete(context, ref, t),
                    ),
                ],
              ),
            ),
    );
  }
}

class _TemplateRow extends StatelessWidget {
  const _TemplateRow({
    required this.template,
    required this.onEdit,
    required this.onDelete,
  });

  final api.EmailTemplate template;
  final VoidCallback onEdit;
  final VoidCallback onDelete;

  @override
  Widget build(BuildContext context) {
    final subject = template.subject ?? '';
    return Container(
      color: AppColors.surface,
      margin: const EdgeInsets.only(bottom: 1),
      padding: const EdgeInsets.fromLTRB(16, 12, 16, 12),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Wrap(
            spacing: 8,
            runSpacing: 6,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              Text(
                template.name ?? '',
                style: AppTypography.body.copyWith(fontWeight: FontWeight.w600),
              ),
              StatusBadge(
                label: template.shared == true ? 'Everyone' : 'Just you',
                color: template.shared == true
                    ? AppColors.primary600
                    : AppColors.gray500,
              ),
            ],
          ),
          if (subject.isNotEmpty) ...[
            const SizedBox(height: 4),
            Text(subject, style: AppTypography.caption),
          ],
          const SizedBox(height: 4),
          Text(
            template.body ?? '',
            maxLines: 3,
            overflow: TextOverflow.ellipsis,
            style: AppTypography.caption.copyWith(
              color: AppColors.textSecondary,
            ),
          ),
          if (template.canEdit == true)
            ButtonWrap(
              children: [
                TextButton(onPressed: onEdit, child: const Text('Edit')),
                TextButton(
                  onPressed: onDelete,
                  style: TextButton.styleFrom(
                    foregroundColor: AppColors.danger600,
                  ),
                  child: const Text('Delete'),
                ),
              ],
            ),
        ],
      ),
    );
  }
}

class _Message extends StatelessWidget {
  const _Message({
    required this.text,
    required this.action,
    required this.onPressed,
  });

  final String text;
  final String action;
  final VoidCallback onPressed;

  @override
  Widget build(BuildContext context) {
    return Center(
      child: SingleChildScrollView(
        padding: const EdgeInsets.all(32),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(LucideIcons.mail, size: 40, color: AppColors.textTertiary),
            const SizedBox(height: 16),
            Text(text, style: AppTypography.body, textAlign: TextAlign.center),
            const SizedBox(height: 16),
            OutlinedButton(onPressed: onPressed, child: Text(action)),
          ],
        ),
      ),
    );
  }
}

/// Saves from inside the sheet, so a refusal leaves what was typed on screen.
class _TemplateSheet extends ConsumerStatefulWidget {
  const _TemplateSheet({this.existing});

  final api.EmailTemplate? existing;

  @override
  ConsumerState<_TemplateSheet> createState() => _TemplateSheetState();
}

class _TemplateSheetState extends ConsumerState<_TemplateSheet> {
  late final _name = TextEditingController(text: widget.existing?.name);
  late final _subject = TextEditingController(text: widget.existing?.subject);
  late final _body = TextEditingController(text: widget.existing?.body);
  late final bool _canShare;
  late final List<api.EmailTemplateField> _fields;
  late bool _shared;
  bool _saving = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    final answer = ref.read(emailTemplatesProvider).value;
    _canShare = answer?.canShare ?? false;
    _fields = answer?.fields ?? const [];
    _shared = widget.existing?.shared ?? _canShare;
  }

  @override
  void dispose() {
    _name.dispose();
    _subject.dispose();
    _body.dispose();
    super.dispose();
  }

  /// Puts a field where the cursor is in the message.
  void _insert(String token) {
    final selection = _body.selection;
    final length = _body.text.length;
    final from = selection.isValid ? selection.start : length;
    final to = selection.isValid ? selection.end : length;
    _body.value = TextEditingValue(
      text: _body.text.replaceRange(from, to, token),
      selection: TextSelection.collapsed(offset: from + token.length),
    );
  }

  Future<void> _save() async {
    if (_name.text.trim().isEmpty || _body.text.trim().isEmpty) {
      setState(() => _error = 'A template needs a name and a message.');
      return;
    }
    setState(() {
      _saving = true;
      _error = null;
    });
    final error = await ref
        .read(emailTemplatesProvider.notifier)
        .save(widget.existing?.id, {
          'name': _name.text.trim(),
          'subject': _subject.text.trim(),
          'body': _body.text,
          'shared': _shared,
        });
    if (!mounted) return;
    if (error == null) {
      Navigator.of(context).pop(true);
      return;
    }
    setState(() {
      _saving = false;
      _error = error;
    });
  }

  @override
  Widget build(BuildContext context) {
    return SingleChildScrollView(
      padding: EdgeInsets.fromLTRB(
        16,
        16,
        16,
        MediaQuery.viewInsetsOf(context).bottom + 16,
      ),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            widget.existing == null ? 'New template' : 'Edit template',
            style: AppTypography.h3.copyWith(fontWeight: FontWeight.w600),
          ),
          const SizedBox(height: 16),
          TextField(
            controller: _name,
            textCapitalization: TextCapitalization.sentences,
            maxLength: 100,
            decoration: const InputDecoration(
              labelText: 'Name',
              border: OutlineInputBorder(),
              counterText: '',
            ),
          ),
          const SizedBox(height: 12),
          TextField(
            controller: _subject,
            textCapitalization: TextCapitalization.sentences,
            maxLength: 200,
            decoration: const InputDecoration(
              labelText: 'Subject',
              border: OutlineInputBorder(),
              counterText: '',
            ),
          ),
          const SizedBox(height: 12),
          TextField(
            controller: _body,
            textCapitalization: TextCapitalization.sentences,
            minLines: 5,
            maxLines: 12,
            maxLength: 2000,
            decoration: const InputDecoration(
              labelText: 'Message',
              alignLabelWithHint: true,
              border: OutlineInputBorder(),
            ),
          ),
          const SizedBox(height: 8),
          Text(
            'Tap to add to the message',
            style: AppTypography.caption.copyWith(
              color: AppColors.textSecondary,
            ),
          ),
          const SizedBox(height: 6),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              for (final field in _fields)
                ActionChip(
                  label: Text(field.resolves ?? ''),
                  onPressed: () => _insert(field.token ?? ''),
                ),
            ],
          ),
          const SizedBox(height: 8),
          if (_canShare)
            SwitchListTile(
              contentPadding: EdgeInsets.zero,
              value: _shared,
              onChanged: (v) => setState(() => _shared = v),
              title: const Text('Share with everyone'),
            )
          else
            Text(
              'Saved for you alone. An admin can share one with everyone.',
              style: AppTypography.caption.copyWith(
                color: AppColors.textSecondary,
              ),
            ),
          if (_error != null) ...[
            const SizedBox(height: 8),
            Text(
              _error!,
              style: AppTypography.caption.copyWith(color: AppColors.danger600),
            ),
          ],
          const SizedBox(height: 16),
          SizedBox(
            width: double.infinity,
            height: 48,
            child: FilledButton(
              onPressed: _saving ? null : _save,
              child: Text(_saving ? 'Saving' : 'Save template'),
            ),
          ),
        ],
      ),
    );
  }
}
