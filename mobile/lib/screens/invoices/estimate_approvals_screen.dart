import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';

import '../../core/theme/theme.dart';
import '../../data/models/approval.dart' show ApprovalState;
import '../../data/models/estimate_approval.dart';
import '../../providers/estimate_approvals_provider.dart';
import '../../widgets/common/badge.dart';
import '../../widgets/common/note_dialog.dart';
import 'invoice_format.dart';
import 'invoice_shell.dart';

/// Estimates waiting for a second person before the client sees them, and
/// what was decided. The web's `/invoices/approvals`.
class EstimateApprovalsScreen extends ConsumerStatefulWidget {
  const EstimateApprovalsScreen({super.key});

  @override
  ConsumerState<EstimateApprovalsScreen> createState() =>
      _EstimateApprovalsScreenState();
}

class _EstimateApprovalsScreenState
    extends ConsumerState<EstimateApprovalsScreen> {
  bool _decided = false;
  bool _busy = false;

  Future<void> _run(Future<String?> Function() action, String done) async {
    setState(() => _busy = true);
    final error = await action();
    if (!mounted) return;
    setState(() => _busy = false);
    ScaffoldMessenger.of(
      context,
    ).showSnackBar(SnackBar(content: Text(error ?? done)));
  }

  Future<void> _reject(EstimateApproval a) async {
    final reason = await showNoteDialog(
      context,
      title: 'Reject ${a.estimateNumber}?',
      hint: 'What should change?',
      action: 'Reject',
      required: true,
    );
    if (reason == null || !mounted) return;
    final notifier = ref.read(estimateApprovalsProvider.notifier);
    await _run(() => notifier.reject(a.id, reason), 'Rejected');
  }

  @override
  Widget build(BuildContext context) {
    final async = ref.watch(estimateApprovalsProvider);
    final notifier = ref.read(estimateApprovalsProvider.notifier);
    return Scaffold(
      backgroundColor: AppColors.surfaceDim,
      appBar: AppBar(
        title: const Text('Estimate approvals'),
        backgroundColor: AppColors.surface,
        elevation: 0,
        scrolledUnderElevation: 1,
      ),
      body: Column(
        children: [
          InvoiceFilterChips(
            labels: const ['Waiting', 'Decided'],
            selected: _decided ? 1 : 0,
            onSelected: (i) => setState(() => _decided = i == 1),
          ),
          Expanded(
            child: async.when(
              loading: () => const Center(child: CircularProgressIndicator()),
              error: (_, _) => InvoiceErrorState(
                message: 'Could not load approvals',
                onRetry: notifier.refresh,
              ),
              data: (all) {
                final rows = [
                  for (final a in all)
                    if ((a.state != ApprovalState.pending) == _decided) a,
                ];
                if (rows.isEmpty) {
                  return InvoiceEmptyState(
                    icon: LucideIcons.shieldCheck,
                    message: _decided
                        ? 'Nothing decided yet'
                        : 'Nothing waiting',
                  );
                }
                return RefreshIndicator(
                  onRefresh: notifier.refresh,
                  child: ListView.builder(
                    padding: const EdgeInsets.only(bottom: 96),
                    itemCount: rows.length,
                    itemBuilder: (_, i) => _ApprovalCard(
                      approval: rows[i],
                      busy: _busy,
                      onApprove: () =>
                          _run(() => notifier.approve(rows[i].id), 'Approved'),
                      onReject: () => _reject(rows[i]),
                      onWithdraw: () => _run(
                        () => notifier.withdraw(rows[i].id),
                        'Withdrawn',
                      ),
                    ),
                  ),
                );
              },
            ),
          ),
        ],
      ),
    );
  }
}

class _ApprovalCard extends StatelessWidget {
  const _ApprovalCard({
    required this.approval,
    required this.busy,
    required this.onApprove,
    required this.onReject,
    required this.onWithdraw,
  });

  final EstimateApproval approval;
  final bool busy;
  final VoidCallback onApprove;
  final VoidCallback onReject;
  final VoidCallback onWithdraw;

  @override
  Widget build(BuildContext context) {
    final a = approval;
    final quiet = AppTypography.caption.copyWith(
      color: AppColors.textSecondary,
    );
    final waiting = a.state == ApprovalState.pending;
    return Container(
      color: AppColors.surface,
      margin: const EdgeInsets.only(bottom: 1),
      padding: const EdgeInsets.fromLTRB(16, 12, 16, 12),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Expanded(
                child: Text(
                  a.title,
                  style: AppTypography.body.copyWith(
                    fontWeight: FontWeight.w600,
                  ),
                ),
              ),
              const SizedBox(width: 12),
              Text(
                money(a.total, a.currencyInfo.symbol),
                style: AppTypography.body.copyWith(fontWeight: FontWeight.w600),
              ),
            ],
          ),
          const SizedBox(height: 2),
          Text(
            [a.estimateNumber, ?a.accountName, a.discountText].join(' · '),
            style: quiet,
          ),
          const SizedBox(height: 2),
          Text(
            'Rule: ${a.ruleName}. Asked by ${a.requestedBy ?? 'a former member'}',
            style: quiet,
          ),
          if (a.note.isNotEmpty) ...[
            const SizedBox(height: 8),
            Text('“${a.note}”', style: AppTypography.body),
          ],
          if (waiting && !a.isCurrent) ...[
            const SizedBox(height: 8),
            Text(
              'The estimate changed after this was asked for, so it has to be '
              'asked for again.',
              style: quiet,
            ),
          ],
          if (!waiting) ...[
            const SizedBox(height: 8),
            Wrap(
              spacing: 8,
              runSpacing: 4,
              crossAxisAlignment: WrapCrossAlignment.center,
              children: [
                StatusBadge(label: a.state.label, color: a.state.color),
                if (a.approver != null) Text('by ${a.approver}', style: quiet),
              ],
            ),
            if (a.decisionNote.isNotEmpty) ...[
              const SizedBox(height: 8),
              Text('“${a.decisionNote}”', style: AppTypography.body),
            ],
          ],
          if (a.canAct || a.canCancel) ...[
            const SizedBox(height: 10),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                if (a.canAct) ...[
                  FilledButton(
                    onPressed: busy ? null : onApprove,
                    style: FilledButton.styleFrom(
                      minimumSize: const Size(0, 44),
                    ),
                    child: const Text('Approve'),
                  ),
                  OutlinedButton(
                    onPressed: busy ? null : onReject,
                    style: OutlinedButton.styleFrom(
                      minimumSize: const Size(0, 44),
                    ),
                    child: const Text('Reject'),
                  ),
                ],
                if (a.canCancel)
                  TextButton(
                    onPressed: busy ? null : onWithdraw,
                    style: TextButton.styleFrom(minimumSize: const Size(0, 44)),
                    child: const Text('Withdraw'),
                  ),
              ],
            ),
          ],
        ],
      ),
    );
  }
}
