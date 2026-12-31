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
import 'report_figures.dart';
import 'report_filters.dart';
import 'report_load_error.dart';

/// Make a report, or change one of your own.
class ReportFormScreen extends ConsumerStatefulWidget {
  const ReportFormScreen({super.key, this.reportId, this.start});

  /// Null when creating.
  final String? reportId;

  /// What a new report starts as.
  final StartingPoint? start;

  @override
  ConsumerState<ReportFormScreen> createState() => _ReportFormScreenState();
}

class _ReportFormScreenState extends ConsumerState<ReportFormScreen> {
  final _name = TextEditingController();

  String _module = '';
  Map<String, List<String>> _filters = const {};

  /// Kept while a single number is shown, so switching back restores it.
  List<String> _groupBy = const [];
  String _measure = 'count';
  String _amount = '';
  String _display = 'table';
  bool _shared = false;

  bool _filled = false;
  bool _dirty = false;
  bool _saving = false;
  String? _error;

  ReportData? _preview;
  bool _previewing = false;

  /// Counts changes to the question, so the answer to an older one is dropped.
  int _version = 0;

  bool get _editing => widget.reportId != null;

  ReportQuestion get _question => ReportQuestion(
    module: _module,
    filters: _filters,
    groupBy: switch (_display) {
      'number' => const [],
      'pie' => [..._groupBy.take(1)],
      _ => _groupBy,
    },
    measure: _measure,
    amountField: _measure == 'count' ? '' : _amount,
    display: _display,
  );

  @override
  void dispose() {
    _name.dispose();
    super.dispose();
  }

  void _fill(String name, bool shared, ReportQuestion q) {
    _name.text = name;
    _shared = shared;
    _module = q.module;
    _filters = q.filters;
    _groupBy = q.groupBy;
    _measure = q.measure;
    _amount = q.amountField;
    _display = q.display;
    _filled = true;
  }

  /// Any change to what is worked out. The preview no longer matches.
  void _change(VoidCallback change) => setState(() {
    change();
    _dirty = true;
    _version++;
    _preview = null;
    _error = null;
    _previewing = false;
  });

  void _pickModule(ReportList list) => _change(() {
    _module = list.module;
    // Each list has filters, groupings and amounts of its own.
    _filters = startingFilters(list.module);
    _groupBy = [?list.groups.firstOrNull?.key];
    _measure = 'count';
    _amount = '';
  });

  Future<void> _runPreview() async {
    final problem = questionProblem(_question);
    if (problem != null) {
      setState(() => _error = problem);
      return;
    }
    final asked = _version;
    setState(() {
      _previewing = true;
      _error = null;
    });
    final answer = await ReportsApi().preview(_question);
    if (!mounted || asked != _version) return;
    setState(() {
      _previewing = false;
      _preview = answer.data;
      _error = answer.error;
    });
  }

  Future<void> _save() async {
    final problem = reportProblem(_name.text, _question);
    if (problem != null) {
      setState(() => _error = problem);
      return;
    }
    setState(() {
      _saving = true;
      _error = null;
    });
    final answer = await ReportsApi().save(
      id: widget.reportId,
      name: _name.text,
      isShared: _shared,
      question: _question,
    );
    if (!mounted) return;
    final saved = answer.report;
    if (saved == null) {
      setState(() {
        _saving = false;
        _error = answer.error;
      });
      return;
    }
    ref.invalidate(reportsProvider);
    if (_editing) {
      ref.invalidate(reportProvider(saved.id));
      ref.invalidate(reportDataProvider(saved.id));
      context.pop();
    } else {
      context.pushReplacement(AppRoutes.reportFor(saved.id));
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
          title: Text(_editing ? 'Edit report' : 'New report'),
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
    final options = ref.watch(reportOptionsProvider);
    final stored = _editing
        ? ref.watch(reportProvider(widget.reportId!))
        : null;
    // Once the form is filled a later reload must not blank it.
    if (!_filled) {
      final failed = options.error ?? stored?.error;
      if (failed != null) {
        return ReportLoadError(
          title: 'Could not open the report',
          error: failed,
          onRetry: () {
            ref.invalidate(reportOptionsProvider);
            if (_editing) ref.invalidate(reportProvider(widget.reportId!));
          },
        );
      }
      if (!options.hasValue || (stored != null && !stored.hasValue)) {
        return const Center(child: CircularProgressIndicator());
      }
    }
    final lists = options.value ?? const <ReportList>[];
    if (!_filled) {
      final report = stored?.value;
      final start = widget.start;
      if (report != null) {
        if (!report.isMine) {
          return const EmptyState(
            icon: LucideIcons.lock,
            title: 'You cannot change this report',
            description: 'Only the person who made a report can change it.',
          );
        }
        _fill(report.name, report.isShared, report.question);
      } else if (start != null &&
          reportListFor(lists, start.question.module) != null) {
        _fill(start.name, false, start.question);
      } else if (lists.isNotEmpty) {
        final list = lists.first;
        _fill(
          '',
          false,
          ReportQuestion(
            module: list.module,
            filters: startingFilters(list.module),
            groupBy: [?list.groups.firstOrNull?.key],
          ),
        );
      } else {
        return const EmptyState(
          icon: LucideIcons.chartColumn,
          title: 'There is nothing to report on',
          description: 'None of the lists a report can use is switched on.',
        );
      }
    }
    return _form(lists);
  }

  Widget _form(List<ReportList> lists) {
    final list = reportListFor(lists, _module);
    final groups = {
      for (final g in list?.groups ?? const <ReportGroupOption>[])
        g.key: g.label,
    };
    final firstGroups = list?.firstGroups(_display) ?? const {};
    final amounts = list?.amounts ?? const <String, String>{};
    return AbsorbPointer(
      absorbing: _saving,
      child: ListView(
        padding: const EdgeInsets.only(bottom: 32),
        children: [
          Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                TextField(
                  controller: _name,
                  maxLength: reportNameMax,
                  textCapitalization: TextCapitalization.sentences,
                  decoration: const InputDecoration(
                    labelText: 'Report name',
                    counterText: '',
                  ),
                  onChanged: (_) => _dirty = true,
                ),
                const SizedBox(height: 16),
                if (_editing)
                  InputDecorator(
                    decoration: const InputDecoration(
                      labelText: 'Records',
                      helperText: 'Fixed once a report is saved',
                    ),
                    child: Text(list?.label ?? readableKey(_module)),
                  )
                else
                  _Picker(
                    label: 'Records',
                    value: _module,
                    choices: {for (final l in lists) l.module: l.label},
                    onChanged: (v) =>
                        _pickModule(lists.firstWhere((l) => l.module == v)),
                  ),
                const _Section('Only include'),
                ReportFiltersEditor(
                  key: ValueKey(_module),
                  module: _module,
                  filters: _filters,
                  onChanged: (next) => _change(() => _filters = next),
                ),
                if (_module == 'leads')
                  SwitchListTile(
                    contentPadding: EdgeInsets.zero,
                    title: const Text('Include converted leads'),
                    subtitle: const Text(
                      'Leads that became customers. The leads list hides them.',
                    ),
                    value: includesConverted(_filters),
                    onChanged: (v) => _change(
                      () => _filters = {
                        for (final MapEntry(:key, :value) in _filters.entries)
                          if (key != convertedFilter) key: value,
                        if (v) convertedFilter: const ['true'],
                      },
                    ),
                  ),
                const _Section('Show'),
                _Picker(
                  label: 'As',
                  value: _display,
                  choices: reportDisplays,
                  onChanged: (v) => _change(() {
                    _display = v;
                    final first =
                        list?.firstGroups(v) ?? const <String, String>{};
                    if (v != 'number' &&
                        !first.containsKey(_groupBy.firstOrNull)) {
                      final by = first.keys.firstOrNull;
                      // The old first grouping becomes the lines.
                      _groupBy = [
                        ?by,
                        ..._groupBy.where((g) => g != by).take(1),
                      ];
                    }
                    if (v == 'pie' && _measure == 'average') _measure = 'sum';
                  }),
                ),
                if (_display != 'number') ...[
                  const SizedBox(height: 16),
                  _Picker(
                    label: 'Group by',
                    value: _groupBy.firstOrNull,
                    choices: firstGroups,
                    onChanged: (v) => _change(
                      () => _groupBy = [
                        v,
                        for (final g in _groupBy.skip(1))
                          if (g != v) g,
                      ],
                    ),
                  ),
                ],
                if (_display != 'number' && _display != 'pie') ...[
                  const SizedBox(height: 16),
                  _Picker(
                    label: 'Then by',
                    value: _groupBy.elementAtOrNull(1) ?? '',
                    choices: {
                      '': 'Nothing else',
                      for (final MapEntry(:key, :value) in groups.entries)
                        if (key != _groupBy.firstOrNull) key: value,
                    },
                    onChanged: (v) => _change(
                      () =>
                          _groupBy = [..._groupBy.take(1), if (v.isNotEmpty) v],
                    ),
                  ),
                ],
                // A list with no amounts can only be counted.
                if (amounts.isNotEmpty || _measure != 'count') ...[
                  const SizedBox(height: 16),
                  _Picker(
                    label: 'Measure',
                    value: _measure,
                    choices: {
                      for (final MapEntry(:key, :value)
                          in reportMeasures.entries)
                        if (_display != 'pie' || key != 'average') key: value,
                    },
                    onChanged: (v) => _change(() {
                      _measure = v;
                      if (_amount.isEmpty) {
                        _amount = amounts.keys.firstOrNull ?? '';
                      }
                    }),
                  ),
                ],
                if (_measure != 'count') ...[
                  const SizedBox(height: 16),
                  _Picker(
                    label: 'Amount',
                    value: _amount,
                    choices: amounts,
                    onChanged: (v) => _change(() => _amount = v),
                  ),
                ],
                const SizedBox(height: 16),
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  title: const Text('Share with everyone'),
                  subtitle: const Text(
                    'Each person sees the figures of the records they can '
                    'open. Only you can change it.',
                  ),
                  value: _shared,
                  onChanged: (v) => setState(() {
                    _shared = v;
                    _dirty = true;
                  }),
                ),
                const SizedBox(height: 16),
                // Beside the buttons: the top of the form is off screen here.
                if (_error != null) ...[
                  _ErrorBox(_error!),
                  const SizedBox(height: 16),
                ],
                OutlinedButton.icon(
                  onPressed: _previewing ? null : _runPreview,
                  icon: const Icon(LucideIcons.eye, size: 18),
                  label: Text(_previewing ? 'Working it out...' : 'Preview'),
                ),
                const SizedBox(height: 8),
                ElevatedButton(
                  onPressed: _saving ? null : _save,
                  child: Text(_saving ? 'Saving...' : 'Save report'),
                ),
              ],
            ),
          ),
          if (_preview != null) ...reportFigureRows(_preview!, _display),
        ],
      ),
    );
  }
}

class _Section extends StatelessWidget {
  const _Section(this.text);

  final String text;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(top: 24, bottom: 12),
    child: Text(text, style: AppTypography.label),
  );
}

/// A dropdown that always lists its own value: one this app does not know is
/// shown and kept rather than breaking the form.
class _Picker extends StatelessWidget {
  const _Picker({
    required this.label,
    required this.value,
    required this.choices,
    required this.onChanged,
  });

  final String label;
  final String? value;
  final Map<String, String> choices;
  final ValueChanged<String> onChanged;

  @override
  Widget build(BuildContext context) {
    final held = value;
    return DropdownButtonFormField<String>(
      // The field keeps its own value, so one changed from outside (another
      // list was picked) needs a new field.
      key: ValueKey('$label $held'),
      initialValue: held,
      isExpanded: true,
      decoration: InputDecoration(labelText: label),
      items: [
        for (final MapEntry(:key, value: text) in {
          ...choices,
          if (held != null && !choices.containsKey(held))
            held: readableKey(held),
        }.entries)
          DropdownMenuItem(
            value: key,
            child: Text(text, overflow: TextOverflow.ellipsis),
          ),
      ],
      onChanged: (v) {
        if (v != null && v != held) onChanged(v);
      },
    );
  }
}

class _ErrorBox extends StatelessWidget {
  const _ErrorBox(this.message);

  final String message;

  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.all(12),
    decoration: BoxDecoration(
      color: AppColors.danger50,
      borderRadius: AppLayout.borderRadiusMd,
      border: Border.all(color: AppColors.danger200),
    ),
    child: Text(
      message,
      style: AppTypography.caption.copyWith(color: AppColors.danger600),
    ),
  );
}
