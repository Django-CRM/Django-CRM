import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';

import '../../core/theme/theme.dart';
import '../../data/models/report.dart';
import '../../providers/reports_provider.dart';
import '../../routes/app_routes.dart';
import 'report_load_error.dart';

/// Custom reports: the member's own, then the ones shared with the org. The
/// figures of a shared one are still the viewer's own.
class ReportsListScreen extends ConsumerWidget {
  const ReportsListScreen({super.key});

  Future<void> _refresh(WidgetRef ref) async {
    ref.invalidate(reportOptionsProvider);
    ref.invalidate(reportsProvider);
    try {
      await ref.read(reportsProvider.future);
    } catch (_) {
      // The screen shows the failure.
    }
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final reports = ref.watch(reportsProvider);
    final options = ref.watch(reportOptionsProvider);
    return Scaffold(
      backgroundColor: AppColors.surfaceDim,
      appBar: AppBar(
        title: const Text('Reports'),
        backgroundColor: AppColors.surface,
        elevation: 0,
        scrolledUnderElevation: 1,
        actions: [
          IconButton(
            icon: const Icon(LucideIcons.plus, size: 22),
            tooltip: 'New report',
            onPressed: () => context.push(AppRoutes.reportNew),
          ),
        ],
      ),
      body: reports.when(
        loading: () => const Center(child: CircularProgressIndicator()),
        error: (error, _) => ReportLoadError(
          title: 'Could not load the reports',
          error: error,
          onRetry: () => _refresh(ref),
        ),
        data: (rows) => RefreshIndicator(
          onRefresh: () => _refresh(ref),
          child: rows.isEmpty
              ? _Empty(options: options)
              : _list(context, rows, options.value ?? const []),
        ),
      ),
    );
  }

  Widget _list(
    BuildContext context,
    List<SavedReport> rows,
    List<ReportList> lists,
  ) {
    final mine = [
      for (final r in rows)
        if (r.isMine) r,
    ];
    final shared = [
      for (final r in rows)
        if (!r.isMine) r,
    ];
    return ListView(
      physics: const AlwaysScrollableScrollPhysics(),
      padding: const EdgeInsets.only(bottom: 32),
      children: [
        for (final (title, group) in [
          ('Yours', mine),
          ('Shared with you', shared),
        ])
          if (group.isNotEmpty) ...[
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 16, 16, 8),
              child: Text(
                title,
                style: AppTypography.label.copyWith(
                  color: AppColors.textSecondary,
                ),
              ),
            ),
            for (final r in group) _ReportTile(report: r, lists: lists),
          ],
      ],
    );
  }
}

class _ReportTile extends StatelessWidget {
  const _ReportTile({required this.report, required this.lists});

  final SavedReport report;
  final List<ReportList> lists;

  @override
  Widget build(BuildContext context) {
    final about = [
      describeQuestion(report.question, lists),
      if (report.isMine && report.isShared) 'Shared',
      if (!report.isMine && report.ownerName.isNotEmpty)
        'From ${report.ownerName}',
    ].join(' · ');
    return _Tile(
      icon: switch (report.question.display) {
        'bar' => LucideIcons.chartColumn,
        'number' => LucideIcons.hash,
        _ => LucideIcons.table,
      },
      title: report.name,
      subtitle: about,
      onTap: () => context.push(AppRoutes.reportFor(report.id)),
    );
  }
}

class _Tile extends StatelessWidget {
  const _Tile({
    required this.icon,
    required this.title,
    required this.onTap,
    this.subtitle,
  });

  final IconData icon;
  final String title;
  final String? subtitle;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return Material(
      color: AppColors.surface,
      shape: const Border(bottom: BorderSide(color: AppColors.gray100)),
      child: ListTile(
        leading: Icon(icon, size: 20, color: AppColors.textSecondary),
        title: Text(title, style: AppTypography.label),
        subtitle: subtitle == null
            ? null
            : Text(
                subtitle!,
                style: AppTypography.caption.copyWith(
                  color: AppColors.textSecondary,
                ),
              ),
        trailing: const Icon(
          LucideIcons.chevronRight,
          size: 18,
          color: AppColors.gray400,
        ),
        onTap: onTap,
      ),
    );
  }
}

/// No reports yet: a few to start from, on lists the org has on. Without the
/// options there is nothing safe to suggest, so only the button is left.
class _Empty extends StatelessWidget {
  const _Empty({required this.options});

  final AsyncValue<List<ReportList>> options;

  @override
  Widget build(BuildContext context) {
    final lists = options.value ?? const <ReportList>[];
    final starts = startingPointsFor(lists);
    return ListView(
      physics: const AlwaysScrollableScrollPhysics(),
      padding: const EdgeInsets.symmetric(vertical: 32),
      children: [
        Padding(
          padding: const EdgeInsets.symmetric(horizontal: 24),
          child: Column(
            children: [
              const Icon(
                LucideIcons.chartColumn,
                size: 36,
                color: AppColors.gray400,
              ),
              const SizedBox(height: 16),
              Text(
                'No reports yet',
                style: AppTypography.h3,
                textAlign: TextAlign.center,
              ),
              const SizedBox(height: 8),
              Text(
                'A report counts your records, or adds up their amounts, by '
                'person, status, month and more.',
                style: AppTypography.body.copyWith(
                  color: AppColors.textSecondary,
                ),
                textAlign: TextAlign.center,
              ),
              const SizedBox(height: 24),
              ElevatedButton(
                onPressed: () => context.push(AppRoutes.reportNew),
                child: const Text('New report'),
              ),
            ],
          ),
        ),
        if (starts.isNotEmpty) ...[
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 32, 16, 8),
            child: Text(
              'Or start from one of these',
              style: AppTypography.label.copyWith(
                color: AppColors.textSecondary,
              ),
            ),
          ),
          for (final s in starts)
            _Tile(
              icon: LucideIcons.chartColumn,
              title: s.name,
              subtitle: describeQuestion(s.question, lists),
              onTap: () => context.push(AppRoutes.reportNew, extra: s),
            ),
        ],
      ],
    );
  }
}
