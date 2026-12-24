import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';

import '../../../core/theme/theme.dart';
import '../../../data/models/scoring_rule.dart';
import '../../../providers/auth_provider.dart';
import '../../../providers/scoring_rules_provider.dart';
import '../../../routes/app_router.dart';
import 'validation_rules_screen.dart' show ValidationNotice;

/// The lead scoring rules. Admin only: the API refuses a member, so the
/// screen says so without asking.
class ScoringRulesScreen extends ConsumerWidget {
  const ScoringRulesScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final isAdmin = ref.watch(isOrgAdminProvider);
    return Scaffold(
      backgroundColor: AppColors.surfaceDim,
      appBar: AppBar(
        title: const Text('Lead scoring'),
        backgroundColor: AppColors.surface,
        elevation: 0,
        scrolledUnderElevation: 1,
        actions: [
          if (isAdmin)
            IconButton(
              tooltip: 'New rule',
              icon: const Icon(LucideIcons.plus),
              onPressed: () => context.push(AppRoutes.settingsScoringRuleNew),
            ),
        ],
      ),
      body: isAdmin
          ? const _Body()
          : const ValidationNotice(
              'Only an organization admin can see lead scoring.',
            ),
    );
  }
}

class _Body extends ConsumerWidget {
  const _Body();

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final async = ref.watch(scoringRulesProvider);
    if (async.isLoading) {
      return const Center(child: CircularProgressIndicator());
    }
    final rules = async.hasError ? null : async.value?.rules;
    if (rules == null) {
      return ValidationNotice(
        'Could not load lead scoring',
        onRetry: () => ref.invalidate(scoringRulesProvider),
      );
    }
    if (rules.isEmpty) {
      return const ValidationNotice(
        'No rules yet. A rule gives points to every lead it fits, such as 20 '
        'for a referral. The points add up to the score you can sort leads by.',
      );
    }
    return RefreshIndicator(
      onRefresh: () => ref.refresh(scoringRulesProvider.future),
      child: ListView(
        physics: const AlwaysScrollableScrollPhysics(),
        padding: const EdgeInsets.fromLTRB(16, 12, 16, 48),
        children: [for (final rule in rules) _RuleCard(rule: rule)],
      ),
    );
  }
}

class _RuleCard extends StatelessWidget {
  const _RuleCard({required this.rule});

  final ScoringRule rule;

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
          onTap: () => context.push(AppRoutes.settingsScoringRule(rule.id)),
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
                  '${pointsText(rule.points)} points, ${rule.stateLabel}',
                  style: skipped
                      ? secondary.copyWith(color: AppColors.danger600)
                      : secondary,
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
