import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';

import '../../config/api_config.dart';
import '../../core/theme/theme.dart';
import '../../data/models/report.dart';
import '../../providers/reports_provider.dart';
import '../../routes/app_routes.dart';
import '../../widgets/common/export_csv_button.dart';
import 'report_figures.dart';
import 'report_filters.dart';
import 'report_load_error.dart';

/// One saved report and its figures, worked out for whoever is looking.
///
/// Edit shows to its owner and Delete to its owner or an admin, by the flags
/// the server sends with the report; the server refuses anyone else.
class ReportScreen extends ConsumerStatefulWidget {
  const ReportScreen({super.key, required this.reportId});

  final String reportId;

  @override
  ConsumerState<ReportScreen> createState() => _ReportScreenState();
}

class _ReportScreenState extends ConsumerState<ReportScreen> {
  bool _deleting = false;

  String get _id => widget.reportId;

  Future<void> _refresh() async {
    ref.invalidate(reportProvider(_id));
    ref.invalidate(reportDataProvider(_id));
    try {
      await ref.read(reportDataProvider(_id).future);
    } catch (_) {
      // The screen shows the failure.
    }
  }

  Future<void> _delete(SavedReport report) async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Delete this report?'),
        content: Text(
          report.isShared
              ? '"${report.name}" goes for everyone it is shared with. The '
                    'records it counts stay as they are.'
              : '"${report.name}" goes for good. The records it counts stay as '
                    'they are.',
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
    final error = await ReportsApi().delete(report.id);
    if (!mounted) return;
    final messenger = ScaffoldMessenger.of(context);
    if (error != null) {
      setState(() => _deleting = false);
      messenger.showSnackBar(SnackBar(content: Text(error)));
      return;
    }
    ref.invalidate(reportsProvider);
    context.canPop() ? context.pop() : context.go(AppRoutes.reports);
    messenger.showSnackBar(const SnackBar(content: Text('Report deleted')));
  }

  @override
  Widget build(BuildContext context) {
    final async = ref.watch(reportProvider(_id));
    final report = async.hasError ? null : async.value;
    return Scaffold(
      backgroundColor: AppColors.surfaceDim,
      appBar: AppBar(
        title: const Text('Report'),
        backgroundColor: AppColors.surface,
        elevation: 0,
        scrolledUnderElevation: 1,
        actions: [
          if (report != null) ...[
            ExportCsvButton(
              endpoint: ApiConfig.reportExport(_id),
              filePrefix: 'report-${report.question.module}',
              query: () async => const {},
            ),
            if (report.isMine)
              IconButton(
                tooltip: 'Edit',
                icon: const Icon(LucideIcons.pencil, size: 20),
                onPressed: _deleting
                    ? null
                    : () => context.push(AppRoutes.reportEditFor(_id)),
              ),
            if (report.canDelete)
              IconButton(
                tooltip: 'Delete',
                icon: const Icon(
                  LucideIcons.trash2,
                  size: 20,
                  color: AppColors.danger600,
                ),
                onPressed: _deleting ? null : () => _delete(report),
              ),
          ],
        ],
      ),
      body: async.when(
        loading: () => const Center(child: CircularProgressIndicator()),
        error: (error, _) => ReportLoadError(
          title: 'Could not load this report',
          error: error,
          onRetry: _refresh,
        ),
        data: (report) {
          final figures = ref.watch(reportDataProvider(_id));
          return RefreshIndicator(
            onRefresh: _refresh,
            child: ListView(
              physics: const AlwaysScrollableScrollPhysics(),
              padding: const EdgeInsets.only(bottom: 32),
              children: [
                _Header(report: report),
                ...figures.when(
                  loading: () => const [
                    Padding(
                      padding: EdgeInsets.all(48),
                      child: Center(child: CircularProgressIndicator()),
                    ),
                  ],
                  error: (error, _) => [
                    const SizedBox(height: 32),
                    ReportLoadError(
                      title: 'Could not load the figures',
                      error: error,
                      onRetry: _refresh,
                    ),
                  ],
                  data: (data) =>
                      reportFigureRows(data, report.question.display),
                ),
              ],
            ),
          );
        },
      ),
    );
  }
}

class _Header extends ConsumerWidget {
  const _Header({required this.report});

  final SavedReport report;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final lists = ref.watch(reportOptionsProvider).value ?? const [];
    final q = report.question;
    final narrowed = filterNames(q.module, q.filters);
    final lines = [
      describeQuestion(q, lists),
      if (narrowed.isNotEmpty) 'Filtered by ${narrowed.join(', ')}',
      if (q.module == 'leads' && includesConverted(q.filters))
        'Includes leads that became customers',
      if (!report.isShared)
        'Only you can see this report'
      else if (report.isMine)
        'Shared: everyone sees the figures of their own records'
      else if (report.ownerName.isEmpty)
        'Shared by someone who has left. The figures are of your records'
      else
        'Shared by ${report.ownerName}. The figures are of your records',
    ];
    return Container(
      color: AppColors.surface,
      padding: const EdgeInsets.fromLTRB(16, 16, 16, 12),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(report.name, style: AppTypography.h2),
          for (final line in lines) ...[
            const SizedBox(height: 4),
            Text(
              line,
              style: AppTypography.caption.copyWith(
                color: AppColors.textSecondary,
              ),
            ),
          ],
        ],
      ),
    );
  }
}
