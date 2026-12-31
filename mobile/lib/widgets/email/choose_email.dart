import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/theme/theme.dart';
import '../../data/api/schema.g.dart' as api;
import '../../providers/email_templates_provider.dart';

/// The `mailto:` link for [email], with a filled-in template's subject and
/// text when there is one. Line breaks have to be CRLF. [bcc] is the reader's
/// email log address, when they have one.
Uri emailUri(String email, {api.FilledEmail? filled, String? bcc}) {
  final subject = filled?.subject ?? '';
  final body = (filled?.body ?? '').replaceAll(RegExp(r'\r?\n'), '\r\n');
  final query = [
    if (bcc != null) 'bcc=${Uri.encodeComponent(bcc)}',
    if (subject.isNotEmpty) 'subject=${Uri.encodeComponent(subject)}',
    if (body.isNotEmpty) 'body=${Uri.encodeComponent(body)}',
  ].join('&');
  return Uri(
    scheme: 'mailto',
    path: email,
    query: query.isEmpty ? null : query,
  );
}

/// What the Email button opens: the blank email when the org has no
/// templates, else whichever one is picked, or null when none is.
Future<Uri?> chooseEmail(
  BuildContext context,
  WidgetRef ref, {
  required EmailPerson person,
  required String email,
}) async {
  final choices = await ref
      .read(filledTemplatesProvider(person).future)
      .timeout(const Duration(seconds: 3), onTimeout: () => noEmailChoices);
  final (:templates, :logAddress) = choices;
  if (templates.isEmpty) return emailUri(email, bcc: logAddress);
  if (!context.mounted) return null;
  return showModalBottomSheet<Uri>(
    context: context,
    isScrollControlled: true,
    useSafeArea: true,
    builder: (context) => _ChooseEmailSheet(
      email: email,
      templates: templates,
      logAddress: logAddress,
    ),
  );
}

class _ChooseEmailSheet extends StatelessWidget {
  const _ChooseEmailSheet({
    required this.email,
    required this.templates,
    this.logAddress,
  });

  final String email;
  final List<api.EmailTemplate> templates;
  final String? logAddress;

  @override
  Widget build(BuildContext context) {
    return ListView(
      shrinkWrap: true,
      padding: const EdgeInsets.only(top: 16, bottom: 16),
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 0, 16, 8),
          child: Text(
            'Write an email',
            style: AppTypography.h3.copyWith(fontWeight: FontWeight.w600),
          ),
        ),
        ListTile(
          title: const Text('Blank email'),
          onTap: () =>
              Navigator.of(context).pop(emailUri(email, bcc: logAddress)),
        ),
        for (final t in templates)
          ListTile(
            title: Text(t.name ?? ''),
            subtitle: Text(
              _about(t.filled!),
              maxLines: 2,
              overflow: TextOverflow.ellipsis,
            ),
            onTap: () => Navigator.of(
              context,
            ).pop(emailUri(email, filled: t.filled, bcc: logAddress)),
          ),
      ],
    );
  }

  /// What is missing comes first: the reader has to fix it before sending.
  String _about(api.FilledEmail filled) {
    final missing = filled.missing ?? const [];
    if (missing.isNotEmpty) {
      return 'Nothing to fill in for ${missing.join(', ')}';
    }
    final subject = filled.subject ?? '';
    return subject.isNotEmpty ? subject : (filled.body ?? '');
  }
}
