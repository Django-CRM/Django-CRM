import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:intl/intl.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';

import '../../core/theme/theme.dart';
import '../../data/api/schema.g.dart' as api;
import '../../providers/auth_provider.dart';
import '../../providers/email_log_provider.dart';

/// Your email log address, mirroring `/profile/email-log` on the web: copied
/// (Bcc) on an email to a customer, it logs the email on that lead or contact.
class EmailLogScreen extends ConsumerStatefulWidget {
  const EmailLogScreen({super.key});

  @override
  ConsumerState<EmailLogScreen> createState() => _EmailLogScreenState();
}

class _EmailLogScreenState extends ConsumerState<EmailLogScreen> {
  bool _busy = false;

  void _say(String text) {
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(text)));
  }

  Future<bool> _confirm(String title, String action) async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(title),
        content: const Text(
          'This address stops working at once. What it has logged stays.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx, false),
            child: const Text('Cancel'),
          ),
          TextButton(
            onPressed: () => Navigator.pop(ctx, true),
            child: Text(action),
          ),
        ],
      ),
    );
    return ok == true;
  }

  Future<void> _run(Future<String?> Function() write, String done) async {
    setState(() => _busy = true);
    final error = await write();
    if (!mounted) return;
    setState(() => _busy = false);
    _say(error ?? done);
  }

  Future<void> _issue({required bool replacing}) async {
    if (replacing && !await _confirm('Replace the address?', 'Replace')) return;
    await _run(
      ref.read(emailLogProvider.notifier).issue,
      'Your address is ready',
    );
  }

  Future<void> _turnOff() async {
    if (!await _confirm('Turn the email log off?', 'Turn off')) return;
    await _run(ref.read(emailLogProvider.notifier).turnOff, 'Email log is off');
  }

  Future<void> _copy(String address) async {
    await Clipboard.setData(ClipboardData(text: address));
    if (mounted) _say('Address copied');
  }

  @override
  Widget build(BuildContext context) {
    final async = ref.watch(emailLogProvider);
    return Scaffold(
      backgroundColor: AppColors.surfaceDim,
      appBar: AppBar(
        title: const Text('Email log'),
        backgroundColor: AppColors.surface,
        elevation: 0,
        scrolledUnderElevation: 1,
      ),
      body: async.when(
        skipLoadingOnRefresh: false,
        loading: () => const Center(child: CircularProgressIndicator()),
        error: (_, _) => Center(
          child: Padding(
            padding: const EdgeInsets.all(32),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Text(
                  'Could not load your email log',
                  style: AppTypography.body,
                  textAlign: TextAlign.center,
                ),
                const SizedBox(height: 16),
                OutlinedButton(
                  onPressed: () => ref.invalidate(emailLogProvider),
                  child: const Text('Try again'),
                ),
              ],
            ),
          ),
        ),
        data: (log) => RefreshIndicator(
          onRefresh: () => ref.refresh(emailLogProvider.future),
          child: ListView(
            padding: const EdgeInsets.only(bottom: 96),
            children: [
              ..._state(log),
              Padding(
                padding: const EdgeInsets.fromLTRB(16, 22, 16, 8),
                child: Text(
                  'HOW TO USE IT',
                  style: AppTypography.overline.copyWith(
                    color: AppColors.textSecondary,
                    letterSpacing: 1.2,
                  ),
                ),
              ),
              const _Row(
                label: 'From BottleCRM',
                detail:
                    'Press Email on a lead or contact. The address is already '
                    'filled in as Bcc.',
              ),
              _Row(
                label: 'From your own mail',
                detail:
                    'Put the address in Bcc, so the customer does not see it. '
                    'Send from ${_signInEmail()}: mail from any other address '
                    'is ignored.',
              ),
              const _Row(
                label: 'An email you received',
                detail:
                    'Forward it to the address, and it is logged as an email '
                    'from that customer.',
              ),
              const _Row(
                label: 'Who sees them',
                detail:
                    'Everyone who can open that lead or contact. You can '
                    'delete one from the page it is on.',
              ),
            ],
          ),
        ),
      ),
    );
  }

  String _signInEmail() {
    final email = ref.watch(currentUserProvider)?.email ?? '';
    return email.isEmpty ? 'the address you sign in with' : email;
  }

  List<Widget> _state(api.EmailLogAddressResponse log) {
    final address = log.address;
    if (address == null) {
      return [
        const _Row(
          label: 'Off',
          detail:
              'Copy a private address on an email to a lead or contact, and '
              'it is logged for them.',
        ),
        if (log.available == true)
          _Actions([
            FilledButton(
              style: FilledButton.styleFrom(minimumSize: const Size(0, 48)),
              onPressed: _busy ? null : () => _issue(replacing: false),
              child: const Text('Get my address'),
            ),
          ])
        else
          const _Row(
            label: 'Not available here',
            detail:
                'This server is not set up to receive email. Whoever runs it '
                'can turn that on.',
          ),
      ];
    }
    return [
      _Row(
        label: 'Your address',
        detail: 'Yours alone. Emails you copy to it are logged.',
        child: SelectableText(
          address,
          style: AppTypography.body.copyWith(fontFamily: 'monospace'),
        ),
      ),
      _Row(label: 'Last email', detail: _last(log)),
      _Actions([
        FilledButton.icon(
          style: FilledButton.styleFrom(minimumSize: const Size(0, 48)),
          onPressed: () => _copy(address),
          icon: const Icon(LucideIcons.copy, size: 16),
          label: const Text('Copy'),
        ),
        OutlinedButton.icon(
          style: OutlinedButton.styleFrom(minimumSize: const Size(0, 48)),
          onPressed: _busy ? null : () => _issue(replacing: true),
          icon: const Icon(LucideIcons.refreshCw, size: 16),
          label: const Text('Replace'),
        ),
        OutlinedButton.icon(
          style: OutlinedButton.styleFrom(minimumSize: const Size(0, 48)),
          onPressed: _busy ? null : _turnOff,
          icon: const Icon(LucideIcons.power, size: 16),
          label: const Text('Turn off'),
        ),
      ]),
    ];
  }

  String _last(api.EmailLogAddressResponse log) {
    final at = DateTime.tryParse(log.lastReceivedAt ?? '')?.toLocal();
    if (at == null) return 'Nothing has arrived yet.';
    final why = switch (log.lastProblem) {
      null => 'It was logged.',
      'not_owner' =>
        'It was not logged: it was not sent from the address you sign in with.',
      'no_match' =>
        'It was not logged: nobody it was sent to is a lead or contact you '
            'can open.',
      _ => 'It was not logged: it was an automatic reply, or looked like spam.',
    };
    return 'Arrived ${DateFormat.yMMMd().add_jm().format(at)}. $why';
  }
}

class _Actions extends StatelessWidget {
  const _Actions(this.children);

  final List<Widget> children;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: double.infinity,
      color: AppColors.surface,
      padding: const EdgeInsets.fromLTRB(16, 10, 16, 12),
      child: Wrap(spacing: 10, runSpacing: 10, children: children),
    );
  }
}

class _Row extends StatelessWidget {
  const _Row({required this.label, required this.detail, this.child});

  final String label;
  final String detail;
  final Widget? child;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: double.infinity,
      color: AppColors.surface,
      margin: const EdgeInsets.only(bottom: 1),
      padding: const EdgeInsets.fromLTRB(16, 12, 16, 12),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            label,
            style: AppTypography.body.copyWith(fontWeight: FontWeight.w500),
          ),
          const SizedBox(height: 3),
          Text(
            detail,
            style: AppTypography.caption.copyWith(
              color: AppColors.textSecondary,
            ),
          ),
          if (child != null) ...[const SizedBox(height: 8), child!],
        ],
      ),
    );
  }
}
