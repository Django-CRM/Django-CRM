import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../core/theme/theme.dart';
import '../../data/api/schema.g.dart' as api;
import '../../providers/auth_provider.dart';
import '../../routes/app_router.dart';

/// Delete your own account: what happens to each organization, then a typed
/// confirmation. The server decides each outcome and checks it again.
class DeleteAccountScreen extends ConsumerStatefulWidget {
  const DeleteAccountScreen({super.key});

  @override
  ConsumerState<DeleteAccountScreen> createState() =>
      _DeleteAccountScreenState();
}

class _DeleteAccountScreenState extends ConsumerState<DeleteAccountScreen> {
  final _confirm = TextEditingController();
  final _chosen = <String>{};
  bool _deleting = false;
  String? _error;

  @override
  void dispose() {
    _confirm.dispose();
    super.dispose();
  }

  Future<void> _delete(List<api.AccountDeletionOrg> orgs) async {
    FocusScope.of(context).unfocus();
    setState(() {
      _deleting = true;
      _error = null;
    });
    final failure = await ref.read(authProvider.notifier).deleteAccount([
      for (final org in orgs)
        if (org.outcome == 'delete' || _chosen.contains(org.id)) org.id!,
    ]);
    if (!mounted) return;
    if (failure == null) {
      context.go(AppRoutes.accountDeactivated);
      return;
    }
    // The refusal may be about a list that has changed since.
    ref.invalidate(accountDeletionPlanProvider);
    setState(() {
      _deleting = false;
      _error = failure;
    });
  }

  @override
  Widget build(BuildContext context) {
    final plan = ref.watch(accountDeletionPlanProvider);
    return PopScope(
      canPop: !_deleting,
      child: Scaffold(
        backgroundColor: AppColors.surfaceDim,
        appBar: AppBar(
          title: const Text('Delete account'),
          backgroundColor: AppColors.surface,
          elevation: 0,
          scrolledUnderElevation: 1,
        ),
        body: plan.when(
          skipLoadingOnRefresh: true,
          loading: () => const Center(child: CircularProgressIndicator()),
          error: (error, _) => Center(
            child: Padding(
              padding: const EdgeInsets.all(24),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Text(
                    '$error',
                    textAlign: TextAlign.center,
                    style: AppTypography.body,
                  ),
                  const SizedBox(height: 12),
                  TextButton(
                    onPressed: () =>
                        ref.invalidate(accountDeletionPlanProvider),
                    child: const Text('Retry'),
                  ),
                ],
              ),
            ),
          ),
          data: _body,
        ),
      ),
    );
  }

  Widget _body(api.AccountDeletionPlan plan) {
    final orgs = plan.organizations ?? const [];
    final muted = AppTypography.body.copyWith(color: AppColors.textSecondary);
    return ListView(
      padding: const EdgeInsets.fromLTRB(16, 20, 16, 32),
      children: [
        Text(
          'Your account is deactivated now and deleted for good after '
          '${plan.graceDays ?? 30} days. Sign in before then to restore it.',
          style: AppTypography.body,
        ),
        if (orgs.isNotEmpty) ...[
          const SizedBox(height: 20),
          Text('Your organizations', style: AppTypography.label),
          const SizedBox(height: 8),
          for (final org in orgs) _orgCard(org),
        ],
        const SizedBox(height: 12),
        Text(
          'Your name, email, phone and photo are removed. In organizations '
          'that stay, your past work is kept under the name “Deleted user”.',
          style: muted,
        ),
        const SizedBox(height: 20),
        TextField(
          controller: _confirm,
          enabled: !_deleting,
          autocorrect: false,
          textCapitalization: TextCapitalization.characters,
          decoration: const InputDecoration(
            labelText: 'Type DELETE to confirm',
            border: OutlineInputBorder(),
          ),
          onChanged: (_) => setState(() {}),
        ),
        if (_error != null) ...[
          const SizedBox(height: 12),
          Text(
            _error!,
            style: AppTypography.body.copyWith(color: AppColors.danger600),
          ),
        ],
        const SizedBox(height: 20),
        FilledButton(
          onPressed: _deleting || _confirm.text.trim() != 'DELETE'
              ? null
              : () => _delete(orgs),
          style: FilledButton.styleFrom(
            backgroundColor: AppColors.danger600,
            minimumSize: const Size.fromHeight(48),
          ),
          child: Text(_deleting ? 'Deleting…' : 'Delete my account'),
        ),
        const SizedBox(height: 8),
        TextButton(
          onPressed: _deleting ? null : () => context.pop(),
          style: TextButton.styleFrom(minimumSize: const Size.fromHeight(48)),
          child: const Text('Keep my account'),
        ),
      ],
    );
  }

  Widget _orgCard(api.AccountDeletionOrg org) {
    final count = org.otherMembers ?? 0;
    final others = count == 1 ? '1 other member' : '$count other members';
    final muted = AppTypography.body.copyWith(color: AppColors.textSecondary);
    return Card(
      elevation: 0,
      color: AppColors.surface,
      margin: const EdgeInsets.only(bottom: 8),
      shape: RoundedRectangleBorder(
        borderRadius: AppLayout.borderRadiusMd,
        side: const BorderSide(color: AppColors.border),
      ),
      clipBehavior: Clip.antiAlias,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 12, 16, 12),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(org.name ?? '', style: AppTypography.label),
                const SizedBox(height: 4),
                Text(switch (org.outcome) {
                  'delete' =>
                    'Deleted with your account, with all its records and '
                        'files, because nobody else is in it. Any paid plan '
                        'stops.',
                  'choose' =>
                    'You are its only admin, and it has $others. Make someone '
                        'else an admin first, under More, Team, or delete it '
                        'for everybody.',
                  _ => 'You leave. Nothing changes for everybody else in it.',
                }, style: muted),
              ],
            ),
          ),
          if (org.outcome == 'choose')
            CheckboxListTile(
              value: _chosen.contains(org.id),
              onChanged: _deleting
                  ? null
                  : (on) => setState(
                      () => on == true
                          ? _chosen.add(org.id!)
                          : _chosen.remove(org.id),
                    ),
              controlAffinity: ListTileControlAffinity.leading,
              title: Text(
                'Delete ${org.name} and everything in it',
                style: AppTypography.body,
              ),
              subtitle: const Text(
                'Its members get an email and can use it until then. Any paid '
                'plan stops.',
              ),
            ),
        ],
      ),
    );
  }
}
