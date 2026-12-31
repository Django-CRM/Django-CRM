import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';

import '../../core/theme/theme.dart';
import '../../data/models/report.dart';
import '../../providers/reports_provider.dart';
import '../../routes/app_routes.dart';
import '../../widgets/common/common.dart';
import 'report_figures.dart';
import 'report_load_error.dart';

/// Saved reports on one page. Each asks for its own figures, so one that fails
/// leaves the others showing.
class ReportDashboardScreen extends ConsumerStatefulWidget {
  const ReportDashboardScreen({super.key, required this.dashboardId});

  final String dashboardId;

  @override
  ConsumerState<ReportDashboardScreen> createState() =>
      _ReportDashboardScreenState();
}

class _ReportDashboardScreenState extends ConsumerState<ReportDashboardScreen> {
  bool _deleting = false;

  String get _id => widget.dashboardId;

  Future<void> _refresh() async {
    ref.invalidate(reportDashboardProvider(_id));
    try {
      final dashboard = await ref.read(reportDashboardProvider(_id).future);
      for (final r in dashboard.reports) {
        ref.invalidate(reportDataProvider(r.id));
      }
    } catch (_) {
      // The screen shows the failure.
    }
  }

  Future<void> _delete(ReportDashboard dashboard) async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Delete this dashboard?'),
        content: Text(
          dashboard.isShared
              ? '"${dashboard.name}" goes for everyone it is shared with. The '
                    'reports on it stay.'
              : '"${dashboard.name}" goes for good. The reports on it stay.',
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
    if (confirmed != true || !mounted) return;
    setState(() => _deleting = true);
    final error = await ReportsApi().deleteDashboard(dashboard.id);
    if (!mounted) return;
    final messenger = ScaffoldMessenger.of(context);
    if (error != null) {
      setState(() => _deleting = false);
      messenger.showSnackBar(SnackBar(content: Text(error)));
      return;
    }
    ref.invalidate(reportDashboardsProvider);
    context.canPop() ? context.pop() : context.go(AppRoutes.reports);
    messenger.showSnackBar(const SnackBar(content: Text('Dashboard deleted')));
  }

  @override
  Widget build(BuildContext context) {
    final async = ref.watch(reportDashboardProvider(_id));
    final dashboard = async.hasError ? null : async.value;
    return Scaffold(
      backgroundColor: AppColors.surfaceDim,
      appBar: AppBar(
        title: Text(dashboard?.name ?? 'Dashboard'),
        backgroundColor: AppColors.surface,
        elevation: 0,
        scrolledUnderElevation: 1,
        actions: [
          if (dashboard != null && dashboard.isMine)
            IconButton(
              tooltip: 'Edit',
              icon: const Icon(LucideIcons.pencil, size: 20),
              onPressed: _deleting
                  ? null
                  : () => context.push(AppRoutes.reportDashboardEditFor(_id)),
            ),
          if (dashboard != null && dashboard.canDelete)
            IconButton(
              tooltip: 'Delete',
              icon: const Icon(
                LucideIcons.trash2,
                size: 20,
                color: AppColors.danger600,
              ),
              onPressed: _deleting ? null : () => _delete(dashboard),
            ),
        ],
      ),
      body: async.when(
        loading: () => const Center(child: CircularProgressIndicator()),
        error: (error, _) => ReportLoadError(
          title: 'Could not load this dashboard',
          error: error,
          onRetry: _refresh,
          what: 'dashboard',
        ),
        data: (dashboard) => dashboard.reports.isEmpty
            ? const EmptyState(
                icon: LucideIcons.chartColumn,
                title: 'Nothing to show here',
                description:
                    'The reports on this dashboard were deleted, are not '
                    'shared with you, or use a list that is switched off.',
              )
            : RefreshIndicator(
                onRefresh: _refresh,
                child: ListView(
                  physics: const AlwaysScrollableScrollPhysics(),
                  padding: const EdgeInsets.only(bottom: 32),
                  children: [
                    for (final report in dashboard.reports)
                      _Box(key: ValueKey(report.id), report: report),
                  ],
                ),
              ),
      ),
    );
  }
}

class _Box extends ConsumerWidget {
  const _Box({super.key, required this.report});

  final SavedReport report;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final lists = ref.watch(reportOptionsProvider).value ?? const [];
    final figures = ref.watch(reportDataProvider(report.id));
    return Padding(
      padding: const EdgeInsets.only(top: 12),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Material(
            color: AppColors.surface,
            child: ListTile(
              title: Text(report.name, style: AppTypography.label),
              subtitle: Text(
                describeQuestion(report.question, lists),
                style: AppTypography.caption.copyWith(
                  color: AppColors.textSecondary,
                ),
              ),
              trailing: const Icon(
                LucideIcons.chevronRight,
                size: 18,
                color: AppColors.gray400,
              ),
              onTap: () => context.push(AppRoutes.reportFor(report.id)),
            ),
          ),
          ...figures.when(
            loading: () => const [
              Padding(
                padding: EdgeInsets.all(32),
                child: Center(child: CircularProgressIndicator()),
              ),
            ],
            error: (error, _) => [
              ReportLoadError(
                title: 'Could not load the figures',
                error: error,
                onRetry: () => ref.invalidate(reportDataProvider(report.id)),
              ),
            ],
            data: (data) =>
                reportFigureRows(data, report.question.display, most: 8),
          ),
        ],
      ),
    );
  }
}
