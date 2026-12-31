import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';

import '../../core/theme/theme.dart';
import '../../data/models/report.dart';
import '../../providers/reports_provider.dart';
import '../../routes/app_routes.dart';
import '../../widgets/common/common.dart';
import '../../widgets/forms/unsaved_changes.dart';
import 'report_load_error.dart';

/// Make a dashboard, or change one of your own: a name, reports in order, and
/// who sees it.
class ReportDashboardFormScreen extends ConsumerStatefulWidget {
  const ReportDashboardFormScreen({super.key, this.dashboardId});

  /// Null when creating.
  final String? dashboardId;

  @override
  ConsumerState<ReportDashboardFormScreen> createState() =>
      _ReportDashboardFormScreenState();
}

class _ReportDashboardFormScreenState
    extends ConsumerState<ReportDashboardFormScreen> {
  final _name = TextEditingController();
  List<SavedReport> _chosen = const [];
  bool _shared = false;
  bool _filled = false;
  bool _dirty = false;
  bool _saving = false;
  String? _error;

  bool get _editing => widget.dashboardId != null;

  @override
  void dispose() {
    _name.dispose();
    super.dispose();
  }

  void _change(VoidCallback change) => setState(() {
    change();
    _dirty = true;
    _error = null;
  });

  void _move(int from, int to) => _change(() {
    final next = [..._chosen];
    next.insert(to, next.removeAt(from));
    _chosen = next;
  });

  Future<void> _add(List<SavedReport> rest) async {
    final picked = await showModalBottomSheet<SavedReport>(
      context: context,
      isScrollControlled: true,
      useSafeArea: true,
      builder: (context) => ListView(
        shrinkWrap: true,
        padding: const EdgeInsets.symmetric(vertical: 8),
        children: [
          for (final r in rest)
            ListTile(
              title: Text(r.name),
              subtitle: r.isShared ? null : const Text('Only you'),
              onTap: () => Navigator.pop(context, r),
            ),
        ],
      ),
    );
    if (picked != null && mounted) {
      _change(() => _chosen = [..._chosen, picked]);
    }
  }

  Future<void> _save() async {
    final problem = _name.text.trim().isEmpty
        ? 'Give the dashboard a name.'
        : _chosen.isEmpty
        ? 'Choose at least one report.'
        : null;
    setState(() {
      _error = problem;
      _saving = problem == null;
    });
    if (problem != null) return;
    final answer = await ReportsApi().saveDashboard(
      id: widget.dashboardId,
      name: _name.text,
      isShared: _shared,
      reports: [for (final r in _chosen) r.id],
    );
    if (!mounted) return;
    final saved = answer.dashboard;
    if (saved == null) {
      setState(() {
        _saving = false;
        _error = answer.error;
      });
      return;
    }
    ref.invalidate(reportDashboardsProvider);
    if (_editing) {
      ref.invalidate(reportDashboardProvider(saved.id));
      context.pop();
    } else {
      context.pushReplacement(AppRoutes.reportDashboardFor(saved.id));
    }
  }

  @override
  Widget build(BuildContext context) {
    return UnsavedChangesGuard(
      hasUnsavedChanges: () => _dirty,
      isSaving: _saving,
      child: Scaffold(
        backgroundColor: AppColors.surfaceDim,
        appBar: AppBar(
          title: Text(_editing ? 'Edit dashboard' : 'New dashboard'),
          backgroundColor: AppColors.surface,
          elevation: 0,
          scrolledUnderElevation: 1,
          leading: IconButton(
            icon: const Icon(LucideIcons.arrowLeft),
            tooltip: 'Back',
            onPressed: _saving
                ? null
                : () => leaveForm(context, hasUnsavedChanges: _dirty),
          ),
        ),
        body: _body(),
      ),
    );
  }

  Widget _body() {
    final reports = ref.watch(reportsProvider);
    // Its limit is the server's.
    final all = ref.watch(reportDashboardsProvider);
    final stored = _editing
        ? ref.watch(reportDashboardProvider(widget.dashboardId!))
        : null;
    // Once the form is filled a later reload must not blank it.
    if (!_filled) {
      final failed = stored?.error ?? reports.error ?? all.error;
      if (failed != null) {
        return ReportLoadError(
          title: 'Could not open the dashboard',
          error: failed,
          what: 'dashboard',
          onRetry: () {
            ref.invalidate(reportsProvider);
            ref.invalidate(reportDashboardsProvider);
            if (_editing) {
              ref.invalidate(reportDashboardProvider(widget.dashboardId!));
            }
          },
        );
      }
      if (!reports.hasValue ||
          !all.hasValue ||
          (stored != null && !stored.hasValue)) {
        return const Center(child: CircularProgressIndicator());
      }
      final dashboard = stored?.value;
      if (dashboard != null) {
        if (!dashboard.isMine) {
          return const EmptyState(
            icon: LucideIcons.lock,
            title: 'You cannot change this dashboard',
            description: 'Only the person who made a dashboard can change it.',
          );
        }
        _name.text = dashboard.name;
        _shared = dashboard.isShared;
        _chosen = dashboard.reports;
      }
      _filled = true;
    }
    return _form(reports.value ?? const [], all.value?.most ?? _chosen.length);
  }

  Widget _form(List<SavedReport> reports, int most) {
    final on = {for (final r in _chosen) r.id};
    final rest = [
      for (final r in reports)
        if (!on.contains(r.id)) r,
    ];
    final full = _chosen.length >= most;
    return AbsorbPointer(
      absorbing: _saving,
      child: ListView(
        padding: const EdgeInsets.fromLTRB(16, 16, 16, 32),
        children: [
          TextField(
            controller: _name,
            maxLength: reportNameMax,
            textCapitalization: TextCapitalization.sentences,
            decoration: const InputDecoration(
              labelText: 'Dashboard name',
              counterText: '',
            ),
            onChanged: (_) => _dirty = true,
          ),
          const SizedBox(height: 24),
          Text('Reports', style: AppTypography.label),
          const SizedBox(height: 8),
          for (final (i, r) in _chosen.indexed)
            _Row(
              key: ValueKey(r.id),
              report: r,
              onUp: i == 0 ? null : () => _move(i, i - 1),
              onDown: i == _chosen.length - 1 ? null : () => _move(i, i + 1),
              onRemove: () => _change(
                () => _chosen = [
                  for (final c in _chosen)
                    if (c.id != r.id) c,
                ],
              ),
            ),
          const SizedBox(height: 8),
          OutlinedButton.icon(
            onPressed: full || rest.isEmpty ? null : () => _add(rest),
            icon: const Icon(LucideIcons.plus, size: 18),
            label: Text(
              full
                  ? 'A dashboard holds $most reports'
                  : rest.isEmpty
                  ? (reports.isEmpty
                        ? 'You have no reports yet'
                        : 'Every report is on it')
                  : 'Add a report',
            ),
          ),
          const SizedBox(height: 16),
          SwitchListTile(
            contentPadding: EdgeInsets.zero,
            title: const Text('Share with everyone'),
            subtitle: const Text(
              'Each person sees the figures of the records they can open. '
              'Every report on it has to be shared too.',
            ),
            value: _shared,
            onChanged: (v) => _change(() => _shared = v),
          ),
          const SizedBox(height: 16),
          if (_error != null) ...[
            Container(
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: AppColors.danger50,
                borderRadius: AppLayout.borderRadiusMd,
                border: Border.all(color: AppColors.danger200),
              ),
              child: Text(
                _error!,
                style: AppTypography.caption.copyWith(
                  color: AppColors.danger600,
                ),
              ),
            ),
            const SizedBox(height: 16),
          ],
          ElevatedButton(
            onPressed: _saving ? null : _save,
            child: Text(_saving ? 'Saving...' : 'Save dashboard'),
          ),
        ],
      ),
    );
  }
}

class _Row extends StatelessWidget {
  const _Row({
    super.key,
    required this.report,
    required this.onUp,
    required this.onDown,
    required this.onRemove,
  });

  final SavedReport report;
  final VoidCallback? onUp;
  final VoidCallback? onDown;
  final VoidCallback onRemove;

  @override
  Widget build(BuildContext context) => Container(
    decoration: const BoxDecoration(
      color: AppColors.surface,
      border: Border(bottom: BorderSide(color: AppColors.gray100)),
    ),
    padding: const EdgeInsets.only(left: 12),
    child: Row(
      children: [
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(report.name, style: AppTypography.body),
              if (!report.isShared)
                Text(
                  'Only you',
                  style: AppTypography.caption.copyWith(
                    color: AppColors.textSecondary,
                  ),
                ),
            ],
          ),
        ),
        IconButton(
          tooltip: 'Move ${report.name} up',
          icon: const Icon(LucideIcons.arrowUp, size: 18),
          onPressed: onUp,
        ),
        IconButton(
          tooltip: 'Move ${report.name} down',
          icon: const Icon(LucideIcons.arrowDown, size: 18),
          onPressed: onDown,
        ),
        IconButton(
          tooltip: 'Remove ${report.name}',
          icon: const Icon(LucideIcons.x, size: 18),
          onPressed: onRemove,
        ),
      ],
    ),
  );
}
