import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';

import '../../core/theme/theme.dart';
import '../../data/models/deal.dart' show Currency;
import '../../data/models/estimate_approval.dart';
import '../../providers/auth_provider.dart';
import '../../providers/estimate_approvals_provider.dart';
import '../../providers/lookup_provider.dart';
import '../../providers/settings_provider.dart';
import '../../widgets/common/badge.dart';
import '../invoices/invoice_shell.dart';
import '../../widgets/common/button_wrap.dart';

/// Which estimates need a second person before they are sent. Every rule an
/// estimate matches has to be approved, unlike the ticket rules, where only
/// the closest one counts. Members read it; the server takes changes from
/// admins only.
class EstimateApprovalRulesScreen extends ConsumerWidget {
  const EstimateApprovalRulesScreen({super.key});

  void _say(BuildContext context, String text) =>
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(text)));

  Future<void> _edit(
    BuildContext context,
    WidgetRef ref,
    EstimateApprovalRule? rule,
  ) async {
    final saved = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      useSafeArea: true,
      builder: (_) => _RuleSheet(rule: rule),
    );
    if (saved == true && context.mounted) _say(context, 'Rule saved');
  }

  Future<void> _toggle(
    BuildContext context,
    WidgetRef ref,
    EstimateApprovalRule rule,
  ) async {
    final error = await ref
        .read(estimateApprovalRulesProvider.notifier)
        .setActive(rule.id, !rule.isActive);
    if (!context.mounted) return;
    _say(
      context,
      error ?? (rule.isActive ? 'Rule turned off' : 'Rule turned on'),
    );
  }

  Future<void> _delete(
    BuildContext context,
    WidgetRef ref,
    EstimateApprovalRule rule,
  ) async {
    final sure = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text('Delete ${rule.name}?'),
        content: const Text(
          'A rule that has been used is turned off instead, so past approvals '
          'keep its name.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: const Text('Keep it'),
          ),
          TextButton(
            onPressed: () => Navigator.pop(context, true),
            style: TextButton.styleFrom(foregroundColor: AppColors.danger600),
            child: const Text('Delete'),
          ),
        ],
      ),
    );
    if (sure != true || !context.mounted) return;
    final result = await ref
        .read(estimateApprovalRulesProvider.notifier)
        .delete(rule.id);
    if (!context.mounted) return;
    _say(
      context,
      result.error ??
          (result.turnedOff
              ? 'That rule has been used, so it was turned off instead'
              : 'Rule deleted'),
    );
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final async = ref.watch(estimateApprovalRulesProvider);
    final isAdmin = ref.watch(isOrgAdminProvider);
    return Scaffold(
      backgroundColor: AppColors.surfaceDim,
      appBar: AppBar(
        title: const Text('Estimate approvals'),
        backgroundColor: AppColors.surface,
        elevation: 0,
        scrolledUnderElevation: 1,
        actions: [
          if (isAdmin)
            IconButton(
              icon: const Icon(LucideIcons.plus),
              tooltip: 'New rule',
              onPressed: () => _edit(context, ref, null),
            ),
        ],
      ),
      body: async.when(
        loading: () => const Center(child: CircularProgressIndicator()),
        error: (_, _) => InvoiceErrorState(
          message: 'Could not load the approval rules',
          onRetry: () =>
              ref.read(estimateApprovalRulesProvider.notifier).refresh(),
        ),
        data: (rules) {
          if (rules.isEmpty) {
            return const InvoiceEmptyState(
              icon: LucideIcons.shieldCheck,
              message:
                  'No approval rules. Estimates go straight to the client.',
            );
          }
          return RefreshIndicator(
            onRefresh: () =>
                ref.read(estimateApprovalRulesProvider.notifier).refresh(),
            child: ListView(
              padding: const EdgeInsets.only(bottom: 96),
              children: [
                for (final rule in rules)
                  _RuleRow(
                    rule: rule,
                    onEdit: isAdmin ? () => _edit(context, ref, rule) : null,
                    onToggle: () => _toggle(context, ref, rule),
                    onDelete: () => _delete(context, ref, rule),
                  ),
                Padding(
                  padding: const EdgeInsets.fromLTRB(16, 16, 16, 0),
                  child: Text(
                    'An estimate needs every rule that covers it approved. '
                    'Nobody can approve a request they made themselves.',
                    style: AppTypography.caption.copyWith(
                      color: AppColors.textSecondary,
                    ),
                  ),
                ),
              ],
            ),
          );
        },
      ),
    );
  }
}

class _RuleRow extends StatelessWidget {
  const _RuleRow({
    required this.rule,
    required this.onEdit,
    required this.onToggle,
    required this.onDelete,
  });

  final EstimateApprovalRule rule;

  /// Null for a member, who gets no controls.
  final VoidCallback? onEdit;
  final VoidCallback onToggle;
  final VoidCallback onDelete;

  @override
  Widget build(BuildContext context) {
    final quiet = AppTypography.caption.copyWith(
      color: AppColors.textSecondary,
    );
    final style = OutlinedButton.styleFrom(minimumSize: const Size(0, 44));
    return Container(
      color: AppColors.surface,
      margin: const EdgeInsets.only(bottom: 1),
      padding: const EdgeInsets.fromLTRB(16, 12, 16, 12),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            rule.name,
            style: AppTypography.body.copyWith(fontWeight: FontWeight.w600),
          ),
          const SizedBox(height: 4),
          Text(rule.covers, style: quiet),
          Text('Approved by ${rule.approvedBy}', style: quiet),
          if (!rule.isActive || rule.pendingCount > 0) ...[
            const SizedBox(height: 8),
            Wrap(
              spacing: 8,
              runSpacing: 6,
              children: [
                if (!rule.isActive)
                  StatusBadge(label: 'Turned off', color: AppColors.gray500),
                if (rule.pendingCount > 0)
                  StatusBadge(
                    label: '${rule.pendingCount} waiting',
                    color: AppColors.gray500,
                  ),
              ],
            ),
          ],
          if (onEdit != null) ...[
            const SizedBox(height: 10),
            ButtonWrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                OutlinedButton(
                  onPressed: onEdit,
                  style: style,
                  child: const Text('Edit'),
                ),
                OutlinedButton(
                  onPressed: onToggle,
                  style: style,
                  child: Text(rule.isActive ? 'Turn off' : 'Turn on'),
                ),
                OutlinedButton(
                  onPressed: onDelete,
                  style: OutlinedButton.styleFrom(
                    minimumSize: const Size(0, 44),
                    foregroundColor: AppColors.danger600,
                  ),
                  child: const Text('Delete'),
                ),
              ],
            ),
          ],
        ],
      ),
    );
  }
}

/// Writes or edits a rule. It stays open with the server's words when a save
/// is refused, and pops true once saved.
class _RuleSheet extends ConsumerStatefulWidget {
  const _RuleSheet({this.rule});

  final EstimateApprovalRule? rule;

  @override
  ConsumerState<_RuleSheet> createState() => _RuleSheetState();
}

class _RuleSheetState extends ConsumerState<_RuleSheet> {
  late final _name = TextEditingController(text: widget.rule?.name);
  late final _discount = TextEditingController(
    text: _plain(widget.rule?.minDiscountPercent),
  );
  late final _total = TextEditingController(
    text: _plain(widget.rule?.minTotal),
  );

  /// Null until picked, so the org's own currency shows once it has loaded.
  late String? _currency = (widget.rule?.currency ?? '').isEmpty
      ? null
      : widget.rule!.currency;
  late String _role = widget.rule?.approverRole ?? 'ADMIN';
  late final Set<String> _people = {
    for (final p in widget.rule?.approvers ?? const []) p.id,
  };
  String? _error;
  bool _busy = false;

  static String _plain(double? value) => value == null
      ? ''
      : value.toStringAsFixed(2).replaceFirst(RegExp(r'\.?0+$'), '');

  @override
  void dispose() {
    _name.dispose();
    _discount.dispose();
    _total.dispose();
    super.dispose();
  }

  Future<void> _save(String currency) async {
    final problem = estimateRuleProblem(
      name: _name.text,
      minDiscountPercent: _discount.text,
      minTotal: _total.text,
    );
    if (problem != null) {
      setState(() => _error = problem);
      return;
    }
    setState(() {
      _busy = true;
      _error = null;
    });
    final error = await ref
        .read(estimateApprovalRulesProvider.notifier)
        .save(
          widget.rule?.id,
          estimateRulePayload(
            name: _name.text,
            minDiscountPercent: _discount.text,
            minTotal: _total.text,
            currency: currency,
            approverRole: _role,
            approverIds: _people.toList(),
          ),
        );
    if (!mounted) return;
    if (error == null) {
      Navigator.pop(context, true);
      return;
    }
    setState(() {
      _busy = false;
      _error = error;
    });
  }

  @override
  Widget build(BuildContext context) {
    final people = ref.watch(usersProvider);
    final offered = {for (final p in people) p.id};
    final currency =
        _currency ??
        Currency.fromString(
          ref.watch(orgSettingsProvider).value?.defaultCurrency,
        ).value;
    final quiet = AppTypography.caption.copyWith(
      color: AppColors.textSecondary,
    );
    final digits = [FilteringTextInputFormatter.allow(RegExp(r'[0-9.]'))];
    const decimal = TextInputType.numberWithOptions(decimal: true);
    return Padding(
      padding: EdgeInsets.fromLTRB(
        16,
        16,
        16,
        MediaQuery.viewInsetsOf(context).bottom + 16,
      ),
      child: SingleChildScrollView(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              widget.rule == null ? 'New rule' : 'Edit ${widget.rule!.name}',
              style: AppTypography.h3,
            ),
            const SizedBox(height: 16),
            TextField(
              controller: _name,
              maxLength: 128,
              textCapitalization: TextCapitalization.sentences,
              decoration: const InputDecoration(
                labelText: 'Rule name',
                border: OutlineInputBorder(),
                counterText: '',
              ),
            ),
            const SizedBox(height: 16),
            TextField(
              controller: _discount,
              keyboardType: decimal,
              inputFormatters: digits,
              decoration: const InputDecoration(
                labelText: 'Discount of at least (%)',
                helperText: 'On lines and overall, off the list price',
                border: OutlineInputBorder(),
              ),
            ),
            const SizedBox(height: 12),
            Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Expanded(
                  child: TextField(
                    controller: _total,
                    keyboardType: decimal,
                    inputFormatters: digits,
                    decoration: const InputDecoration(
                      labelText: 'Total of at least',
                      border: OutlineInputBorder(),
                    ),
                  ),
                ),
                const SizedBox(width: 8),
                SizedBox(
                  width: 116,
                  child: DropdownButtonFormField<String>(
                    key: ValueKey(currency),
                    initialValue: currency,
                    isExpanded: true,
                    decoration: const InputDecoration(
                      labelText: 'Currency',
                      border: OutlineInputBorder(),
                    ),
                    items: [
                      for (final c in Currency.values)
                        DropdownMenuItem(value: c.value, child: Text(c.value)),
                    ],
                    onChanged: (v) => setState(() => _currency = v),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 8),
            Text(
              'Fill in both and an estimate must meet both. Leave both empty '
              'and every estimate needs approval.',
              style: quiet,
            ),
            const SizedBox(height: 16),
            DropdownButtonFormField<String>(
              initialValue: _role,
              isExpanded: true,
              decoration: const InputDecoration(
                labelText: 'Approved by',
                border: OutlineInputBorder(),
              ),
              items: const [
                DropdownMenuItem(value: 'ADMIN', child: Text('Any admin')),
                DropdownMenuItem(
                  value: 'MANAGER',
                  child: Text('A manager of their team'),
                ),
              ],
              onChanged: (v) => setState(() => _role = v ?? _role),
            ),
            const SizedBox(height: 12),
            Text('Or by any of these people', style: quiet),
            const SizedBox(height: 8),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                for (final p in people)
                  FilterChip(
                    label: Text(p.displayName),
                    selected: _people.contains(p.id),
                    onSelected: (on) => setState(
                      () => on ? _people.add(p.id) : _people.remove(p.id),
                    ),
                  ),
                // Named on the rule but not offered, as when their account is
                // off: shown, or saving would drop them unseen.
                for (final p in widget.rule?.approvers ?? const [])
                  if (!offered.contains(p.id) && _people.contains(p.id))
                    FilterChip(
                      label: Text(p.email),
                      selected: true,
                      onSelected: (_) => setState(() => _people.remove(p.id)),
                    ),
              ],
            ),
            if (_error != null) ...[
              const SizedBox(height: 12),
              Text(
                _error!,
                style: AppTypography.body.copyWith(color: AppColors.danger600),
              ),
            ],
            const SizedBox(height: 16),
            SizedBox(
              width: double.infinity,
              height: 48,
              child: FilledButton(
                onPressed: _busy ? null : () => _save(currency),
                child: const Text('Save rule'),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
