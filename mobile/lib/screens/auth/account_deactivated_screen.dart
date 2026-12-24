import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:intl/intl.dart';

import '../../core/theme/theme.dart';
import '../../providers/auth_provider.dart';
import '../../routes/app_router.dart';
import '../../widgets/common/common.dart';

/// A deactivated account: when it will be deleted, and the way back.
///
/// Reached from a sign-in the server refused because the person is deleting
/// their account, and from the deletion itself, which leaves no restore token.
class AccountDeactivatedScreen extends ConsumerStatefulWidget {
  const AccountDeactivatedScreen({super.key});

  @override
  ConsumerState<AccountDeactivatedScreen> createState() =>
      _AccountDeactivatedScreenState();
}

class _AccountDeactivatedScreenState
    extends ConsumerState<AccountDeactivatedScreen> {
  // Read once: restoring clears it while this screen is still up.
  late final _account = ref.read(authProvider.notifier).deactivated;
  bool _restoring = false;
  String? _error;

  Future<void> _restore() async {
    setState(() {
      _restoring = true;
      _error = null;
    });
    final failure = await ref.read(authProvider.notifier).restoreAccount();
    if (!mounted) return;
    if (failure != null) {
      setState(() {
        _restoring = false;
        _error = failure;
      });
      return;
    }
    context.go(
      ref.read(authProvider).needsOrgSelection
          ? AppRoutes.orgSelection
          : AppRoutes.dashboard,
    );
  }

  @override
  Widget build(BuildContext context) {
    final date = DateTime.tryParse(_account?.deleteAt ?? '')?.toLocal();
    final canRestore = _account?.restoreToken != null;
    final body = AppTypography.body.copyWith(color: AppColors.textSecondary);

    return Scaffold(
      backgroundColor: AppColors.surface,
      body: SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.fromLTRB(24, 64, 24, 24),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                date == null
                    ? 'Your account is being deleted'
                    : 'Your account is deactivated',
                style: AppTypography.h1,
              ),
              const SizedBox(height: 12),
              Text(
                date == null
                    ? 'The 30 days are over, so it can no longer be restored. '
                          'You can sign up again shortly.'
                    : 'It will be deleted for good on '
                          '${DateFormat('d MMMM yyyy').format(date)}. '
                          '${canRestore ? 'Restore it to carry on where you left off.' : 'Changed your mind? Sign in before then and you can restore it.'}',
                style: body,
              ),
              if (_error != null) ...[
                const SizedBox(height: 16),
                Text(
                  _error!,
                  style: AppTypography.body.copyWith(
                    color: AppColors.danger600,
                  ),
                ),
              ],
              const SizedBox(height: 32),
              if (canRestore) ...[
                PrimaryButton(
                  label: 'Restore my account',
                  isLoading: _restoring,
                  onPressed: _restoring ? null : _restore,
                ),
                const SizedBox(height: 12),
              ],
              SizedBox(
                width: double.infinity,
                height: 48,
                child: TextButton(
                  onPressed: _restoring
                      ? null
                      : () => context.go(AppRoutes.login),
                  child: Text(
                    canRestore ? 'Leave it deactivated' : 'Back to sign in',
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
