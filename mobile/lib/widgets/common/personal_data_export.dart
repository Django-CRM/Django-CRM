import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';

import '../../config/api_config.dart';
import '../../core/theme/theme.dart';
import '../../data/api/schema.g.dart';
import '../../providers/auth_provider.dart';
import '../../providers/contacts_provider.dart';
import '../../providers/leads_provider.dart';
import '../../services/api_service.dart';
import '../../services/attachment_upload.dart';
import '../../services/personal_erasure.dart';

/// An admin's answers to a data request, as the web's `PersonalDataExport`:
/// download all that is held about this person, or erase it. Nothing for anyone
/// else, whom the API refuses.
class PersonalDataExport extends ConsumerStatefulWidget {
  const PersonalDataExport({
    super.key,
    required this.object,
    required this.recordId,
    this.download = downloadAttachment,
  });

  /// `contact` or `lead`.
  final String object;
  final String recordId;
  final Future<AttachmentDownloadResult> Function({
    required String url,
    required String fileName,
  })
  download;

  @override
  ConsumerState<PersonalDataExport> createState() => _PersonalDataExportState();
}

class _PersonalDataExportState extends ConsumerState<PersonalDataExport> {
  bool _busy = false;

  Future<void> _export() async {
    setState(() => _busy = true);
    final result = await widget.download(
      url: ApiConfig.personalData(widget.object, widget.recordId),
      fileName: 'personal-data.zip',
    );
    if (!mounted) return;
    setState(() => _busy = false);
    if (result.success) return;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(result.error ?? 'Could not download that file.'),
        behavior: SnackBarBehavior.floating,
      ),
    );
  }

  /// Nothing of the record is left to show, so this closes its screen.
  Future<void> _erase() async {
    final typed = await showDialog<String>(
      context: context,
      builder: (_) => const _EraseDialog(),
    );
    if (typed == null || !mounted) return;
    final contacts = ref.read(contactsProvider.notifier);
    final leads = ref.read(leadsProvider.notifier);
    setState(() => _busy = true);
    final response = await ApiService().post(
      ApiConfig.personalData(widget.object, widget.recordId),
      {'confirm': typed},
    );
    if (response.success) {
      // Either list can have lost a row, whichever screen this is.
      contacts.refresh();
      leads.refresh();
    }
    if (!mounted) return;
    setState(() => _busy = false);
    if (!response.success) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(response.message ?? 'Could not erase this person.'),
          behavior: SnackBarBehavior.floating,
        ),
      );
      return;
    }
    final kept = PersonErasureResponse.fromJson(response.data ?? {}).kept;
    await showDialog<void>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('This person was erased'),
        content: Text(keptText(kept)),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context),
            child: const Text('OK'),
          ),
        ],
      ),
    );
    if (mounted) await Navigator.of(context).maybePop();
  }

  @override
  Widget build(BuildContext context) {
    if (!ref.watch(isOrgAdminProvider)) return const SizedBox.shrink();
    return Padding(
      padding: const EdgeInsets.only(top: 12),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          OutlinedButton.icon(
            onPressed: _busy ? null : _export,
            icon: const Icon(LucideIcons.download, size: 18),
            label: Text(_busy ? 'Exporting…' : 'Export personal data'),
          ),
          const SizedBox(height: 4),
          Text(
            'A ZIP of everything held about this person. It can name other '
            'people, so check it before you send it.',
            style: AppTypography.caption,
          ),
          const SizedBox(height: 8),
          OutlinedButton(
            onPressed: _busy ? null : _erase,
            child: const Text('Erase personal data'),
          ),
        ],
      ),
    );
  }
}

class _EraseDialog extends StatefulWidget {
  const _EraseDialog();

  @override
  State<_EraseDialog> createState() => _EraseDialogState();
}

class _EraseDialogState extends State<_EraseDialog> {
  final _typed = TextEditingController();

  @override
  void dispose() {
    _typed.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
    title: const Text('Erase personal data?'),
    content: SingleChildScrollView(
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text(
            'This deletes every contact and lead with this email address, '
            'their messages, files, form submissions and history. Tickets '
            'stay without their text. Invoices, estimates and orders stay as '
            'they are. It cannot be undone.',
          ),
          const SizedBox(height: 12),
          TextField(
            controller: _typed,
            autocorrect: false,
            textCapitalization: TextCapitalization.characters,
            decoration: const InputDecoration(
              labelText: 'Type ERASE to confirm',
            ),
            onChanged: (_) => setState(() {}),
          ),
        ],
      ),
    ),
    actions: [
      TextButton(
        onPressed: () => Navigator.pop(context),
        child: const Text('Cancel'),
      ),
      TextButton(
        onPressed: _typed.text.trim() == 'ERASE'
            ? () => Navigator.pop(context, 'ERASE')
            : null,
        child: Text(
          'Erase for good',
          style: _typed.text.trim() == 'ERASE'
              ? TextStyle(color: AppColors.danger600)
              : null,
        ),
      ),
    ],
  );
}
