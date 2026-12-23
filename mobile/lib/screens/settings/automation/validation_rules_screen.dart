import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';

import '../../../core/theme/theme.dart';
import '../../../data/models/validation_rule.dart';
import '../../../providers/auth_provider.dart';
import '../../../providers/automation_provider.dart';
import '../../../providers/validation_rules_provider.dart';
import '../../../routes/app_router.dart';
import '../../../services/automation_text.dart';

/// The validation rules list. Admin only: the API refuses a member, so the
/// screen says so without asking.
class ValidationRulesScreen extends ConsumerWidget {
  const ValidationRulesScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final isAdmin = ref.watch(isOrgAdminProvider);
    return Scaffold(
      backgroundColor: AppColors.surfaceDim,
      appBar: AppBar(
        title: const Text('Validation rules'),
        backgroundColor: AppColors.surface,
        elevation: 0,
        scrolledUnderElevation: 1,
        actions: [
          if (isAdmin)
            IconButton(
              tooltip: 'New rule',
              icon: const Icon(LucideIcons.plus),
              onPressed: () =>
                  context.push(AppRoutes.settingsValidationRuleNew),
            ),
        ],
      ),
      body: isAdmin
          ? const _Body()
          : const ValidationNotice(
              'Only an organization admin can see validation rules.',
            ),
    );
  }
}

class _Body extends ConsumerWidget {
  const _Body();

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final async = ref.watch(validationRulesProvider);
    if (async.isLoading) {
      return const Center(child: CircularProgressIndicator());
    }
    final rules = async.hasError ? null : async.value;
    if (rules == null) {
      return ValidationNotice(
        'Could not load validation rules',
        onRetry: () => ref.invalidate(validationRulesProvider),
      );
    }
    if (rules.isEmpty) {
      return const ValidationNotice(
        'No rules yet. A rule stops a record from being saved until it is '
        'right, such as a phone number or email on every lead.',
      );
    }
    final catalogue = ref.watch(automationCatalogueProvider).value;
    return RefreshIndicator(
      onRefresh: () => ref.refresh(validationRulesProvider.future),
      child: ListView(
        physics: const AlwaysScrollableScrollPhysics(),
        padding: const EdgeInsets.fromLTRB(16, 12, 16, 48),
        children: [
          for (final rule in rules)
            _RuleCard(
              rule: rule,
              object: catalogue == null
                  ? null
                  : objectOf(catalogue, rule.objectKey)?.label,
            ),
        ],
      ),
    );
  }
}

class _RuleCard extends StatelessWidget {
  const _RuleCard({required this.rule, required this.object});

  final ValidationRule rule;
  final String? object;

  @override
  Widget build(BuildContext context) {
    final skipped = rule.isActive && rule.problem != null;
    final secondary = AppTypography.caption.copyWith(
      color: AppColors.textSecondary,
    );
    return Padding(
      padding: const EdgeInsets.only(bottom: 10),
      child: Material(
        color: AppColors.surface,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(8),
          side: BorderSide(color: AppColors.border),
        ),
        clipBehavior: Clip.antiAlias,
        child: InkWell(
          onTap: () => context.push(AppRoutes.settingsValidationRule(rule.id)),
          child: Padding(
            padding: const EdgeInsets.all(14),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  rule.name,
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                  style: AppTypography.body.copyWith(
                    fontWeight: FontWeight.w600,
                  ),
                ),
                const SizedBox(height: 3),
                Text(
                  '${object ?? rule.objectKey}, ${rule.stateLabel}',
                  style: skipped
                      ? secondary.copyWith(color: AppColors.danger600)
                      : secondary,
                ),
                const SizedBox(height: 3),
                Text(rule.message, style: secondary),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

/// A centred sentence in place of the page: no access, nothing yet, or a
/// failed load with a way to try again.
class ValidationNotice extends StatelessWidget {
  const ValidationNotice(this.message, {super.key, this.onRetry});

  final String message;
  final VoidCallback? onRetry;

  @override
  Widget build(BuildContext context) => Center(
    child: SingleChildScrollView(
      padding: const EdgeInsets.all(32),
      child: Column(
        children: [
          Icon(
            LucideIcons.shieldCheck,
            size: 40,
            color: AppColors.textTertiary,
          ),
          const SizedBox(height: 16),
          Text(message, style: AppTypography.body, textAlign: TextAlign.center),
          if (onRetry != null) ...[
            const SizedBox(height: 16),
            OutlinedButton(onPressed: onRetry, child: const Text('Try again')),
          ],
        ],
      ),
    ),
  );
}
