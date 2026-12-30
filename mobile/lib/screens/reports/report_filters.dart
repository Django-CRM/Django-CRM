import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:intl/intl.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';

import '../../core/theme/theme.dart';
import '../../data/models/industries.dart';
import '../../data/models/invoice.dart' show InvoiceStatus;
import '../../data/models/lead.dart' show LeadRating, LeadStatus;
import '../../data/models/report.dart' show convertedFilter, readableKey;
import '../../data/models/ticket.dart';
import '../../providers/deal_pipelines_provider.dart';
import '../../providers/lead_sources_provider.dart';
import '../../providers/lookup_provider.dart';
import '../../services/org_date.dart';

/// The filters a report can carry, edited on the phone.
///
/// The parameters are the list's own, as `backend/common/saved_views.py` names
/// them. One this file has no editor for (a custom field, a campaign) was set
/// on the web: it is shown, can be taken off, and is otherwise sent back
/// exactly as it came.

typedef ReportChoice = ({String value, String label});

enum ReportFilterKind { choice, text, flag, dates, amounts }

class ReportFilterField {
  const ReportFilterField._(
    this.kind,
    this.label,
    this.params, {
    this.multi = false,
    this.choices,
    this.retry,
  });

  static ReportFilterField _choice(
    String label,
    String param,
    AsyncValue<List<ReportChoice>> Function(WidgetRef ref) choices, {
    bool multi = false,
    void Function(WidgetRef ref)? retry,
  }) => ReportFilterField._(
    ReportFilterKind.choice,
    label,
    [param],
    multi: multi,
    choices: choices,
    retry: retry,
  );

  static ReportFilterField _fixed(
    String label,
    String param,
    List<ReportChoice> choices, {
    bool multi = false,
  }) => _choice(label, param, (_) => AsyncData(choices), multi: multi);

  final ReportFilterKind kind;
  final String label;

  /// One parameter, or the two ends of a range.
  final List<String> params;
  final bool multi;
  final AsyncValue<List<ReportChoice>> Function(WidgetRef ref)? choices;
  final void Function(WidgetRef ref)? retry;

  bool isSet(Map<String, List<String>> filters) =>
      params.any(filters.containsKey);
}

ReportFilterField _person({bool multi = true}) => ReportFilterField._choice(
  'Assigned to',
  'assigned_to',
  (ref) => ref
      .watch(usersLookupProvider)
      .whenData(
        (rows) => [for (final u in rows) (value: u.id, label: u.displayName)],
      ),
  multi: multi,
  retry: (ref) => ref.read(usersLookupProvider.notifier).refresh(),
);

final _tags = ReportFilterField._choice(
  'Tags',
  'tags',
  (ref) => ref
      .watch(tagsLookupProvider)
      .whenData((rows) => [for (final t in rows) (value: t.id, label: t.name)]),
  multi: true,
  retry: (ref) => ref.read(tagsLookupProvider.notifier).refresh(),
);

final _account = ReportFilterField._choice(
  'Account',
  'account',
  (ref) => ref
      .watch(accountsLookupProvider)
      .whenData((rows) => [for (final a in rows) (value: a.id, label: a.name)]),
  retry: (ref) => ref.read(accountsLookupProvider.notifier).refresh(),
);

ReportFilterField _source(String param) => ReportFilterField._choice(
  'Source',
  param,
  (ref) => ref
      .watch(leadSourcesProvider)
      .whenData(
        (a) => [for (final s in a.sources) (value: s.key, label: s.label)],
      ),
  retry: (ref) => ref.read(leadSourcesProvider.notifier).refresh(),
);

final _pipeline = ReportFilterField._choice(
  'Pipeline',
  'pipeline',
  (ref) => ref
      .watch(dealPipelinesProvider)
      .whenData(
        (rows) => [
          for (final p in rows)
            if (p.id.isNotEmpty) (value: p.id, label: p.name),
        ],
      ),
  retry: (ref) => ref.read(dealPipelinesProvider.notifier).refresh(),
);

/// Two pipelines can share a stage code, which is one choice here because the
/// list filters on the code.
final _stage = ReportFilterField._choice(
  'Stage',
  'stage',
  (ref) => ref.watch(dealPipelinesProvider).whenData((rows) {
    final labels = <String, Set<String>>{};
    for (final p in rows) {
      for (final s in p.stages) {
        (labels[s.code] ??= {}).add(s.label);
      }
    }
    return [
      for (final MapEntry(:key, :value) in labels.entries)
        (value: key, label: value.join(' / ')),
    ];
  }),
  retry: (ref) => ref.read(dealPipelinesProvider.notifier).refresh(),
);

final _industry = ReportFilterField._fixed('Industry', 'industry', [
  for (final i in kIndustries) (value: i, label: i),
]);

final _active = ReportFilterField._fixed('Active or not', 'is_active', const [
  (value: 'true', label: 'Active'),
  (value: 'false', label: 'Inactive'),
]);

const _created = ReportFilterField._(ReportFilterKind.dates, 'Created', [
  'created_at__gte',
  'created_at__lte',
]);
const _search = ReportFilterField._(ReportFilterKind.text, 'Search text', [
  'search',
]);
const _city = ReportFilterField._(ReportFilterKind.text, 'City', ['city']);

final Map<String, List<ReportFilterField>> _fields = {
  'leads': [
    _person(),
    ReportFilterField._fixed('Status', 'status', [
      for (final s in LeadStatus.values) (value: s.value, label: s.label),
    ], multi: true),
    _source('source'),
    ReportFilterField._fixed('Rating', 'rating', [
      for (final r in LeadRating.values) (value: r.value, label: r.label),
    ]),
    _tags,
    _created,
    const ReportFilterField._(ReportFilterKind.dates, 'Close date', [
      'close_date__gte',
      'close_date__lte',
    ]),
    const ReportFilterField._(ReportFilterKind.flag, 'Open leads only', [
      'open',
    ]),
    const ReportFilterField._(ReportFilterKind.flag, 'Unanswered only', [
      'unanswered',
    ]),
    _city,
    _search,
  ],
  'contacts': [_person(), _tags, _created, _active, _city, _search],
  'accounts': [_person(), _industry, _tags, _created, _active, _city, _search],
  'opportunities': [
    _person(),
    _stage,
    _pipeline,
    _source('lead_source'),
    _account,
    _tags,
    _created,
    const ReportFilterField._(ReportFilterKind.dates, 'Close date', [
      'closed_on__gte',
      'closed_on__lte',
    ]),
    const ReportFilterField._(ReportFilterKind.amounts, 'Amount', [
      'amount__gte',
      'amount__lte',
    ]),
    const ReportFilterField._(ReportFilterKind.flag, 'Open deals only', [
      'open',
    ]),
    const ReportFilterField._(ReportFilterKind.flag, 'Stalled deals only', [
      'rotten',
    ]),
    _search,
  ],
  'cases': [
    _person(),
    ReportFilterField._fixed('Status', 'status', [
      for (final s in TicketStatus.values) (value: s.value, label: s.label),
    ], multi: true),
    ReportFilterField._fixed('Priority', 'priority', [
      for (final p in TicketPriority.values) (value: p.value, label: p.label),
    ]),
    ReportFilterField._fixed('Type', 'case_type', [
      for (final t in TicketType.values) (value: t.value, label: t.label),
    ]),
    _account,
    _tags,
    _created,
    const ReportFilterField._(
      ReportFilterKind.flag,
      'Past their deadline only',
      ['sla_breached'],
    ),
    _search,
  ],
  'invoices': [
    _person(multi: false),
    ReportFilterField._fixed('Status', 'status', [
      for (final s in InvoiceStatus.values) (value: s.value, label: s.label),
    ]),
    _account,
    const ReportFilterField._(ReportFilterKind.dates, 'Issued', [
      'issue_date_gte',
      'issue_date_lte',
    ]),
    const ReportFilterField._(ReportFilterKind.dates, 'Due', [
      'due_date_gte',
      'due_date_lte',
    ]),
    _search,
  ],
};

List<ReportFilterField> reportFilterFields(String module) =>
    _fields[module] ?? const [];

/// The parameters in [filters] this app has no editor for.
List<String> keptFilterKeys(String module, Map<String, List<String>> filters) {
  final known = {
    for (final f in reportFilterFields(module)) ...f.params,
    // The form's own switch.
    if (module == 'leads') convertedFilter,
  };
  return [
    for (final key in filters.keys)
      if (!known.contains(key)) key,
  ];
}

/// What a report is narrowed by, without the values: naming a person or an
/// account would take a request each.
List<String> filterNames(String module, Map<String, List<String>> filters) => [
  for (final f in reportFilterFields(module))
    if (f.isSet(filters)) f.label,
  for (final key in keptFilterKeys(module, filters)) _keptLabel(key),
];

String _keptLabel(String key) =>
    readableKey(key.startsWith('cf_') ? key.substring(3) : key);

final _uuid = RegExp(r'^[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}$');

/// Stored values as text, with an id nobody can read as "1 chosen".
String _plain(List<String> values) =>
    values.any(_uuid.hasMatch) ? '${values.length} chosen' : values.join(', ');

String _date(String value) {
  final date = DateTime.tryParse(value);
  return date == null ? value : DateFormat.yMMMd().format(date);
}

/// The filters set so far, and "Add filter".
class ReportFiltersEditor extends ConsumerWidget {
  const ReportFiltersEditor({
    super.key,
    required this.module,
    required this.filters,
    required this.onChanged,
  });

  final String module;
  final Map<String, List<String>> filters;
  final ValueChanged<Map<String, List<String>>> onChanged;

  void _put(List<String> params, List<List<String>> values) {
    final next = {...filters};
    for (final (i, param) in params.indexed) {
      values[i].isEmpty ? next.remove(param) : next[param] = values[i];
    }
    onChanged(next);
  }

  void _remove(List<String> params) =>
      _put(params, [for (final _ in params) const []]);

  Future<void> _add(BuildContext context) async {
    final field = await showModalBottomSheet<ReportFilterField>(
      context: context,
      isScrollControlled: true,
      useSafeArea: true,
      backgroundColor: AppColors.surface,
      builder: (context) => ListView(
        shrinkWrap: true,
        padding: const EdgeInsets.symmetric(vertical: 16),
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 0, 16, 8),
            child: Text('Add filter', style: AppTypography.h3),
          ),
          for (final f in reportFilterFields(module))
            if (!f.isSet(filters))
              ListTile(
                title: Text(f.label),
                onTap: () => Navigator.pop(context, f),
              ),
        ],
      ),
    );
    if (field != null && context.mounted) await _edit(context, field);
  }

  Future<void> _edit(BuildContext context, ReportFilterField field) async {
    if (field.kind == ReportFilterKind.flag) {
      _put(field.params, const [
        ['true'],
      ]);
      return;
    }
    if (field.kind == ReportFilterKind.choice) {
      final param = field.params.single;
      final chosen = await showModalBottomSheet<List<String>>(
        context: context,
        isScrollControlled: true,
        useSafeArea: true,
        backgroundColor: AppColors.surface,
        builder: (_) => FractionallySizedBox(
          heightFactor: 0.8,
          child: _ChoiceSheet(
            field: field,
            selected: filters[param] ?? const [],
          ),
        ),
      );
      if (chosen != null) _put(field.params, [chosen]);
      return;
    }
    final values = await showDialog<List<String>>(
      context: context,
      builder: (_) => _ValuesDialog(
        field: field,
        initial: [for (final p in field.params) filters[p]?.firstOrNull ?? ''],
      ),
    );
    if (values == null) return;
    _put(field.params, [
      for (final v in values) v.isEmpty ? const [] : [v],
    ]);
  }

  String _summary(WidgetRef ref, ReportFilterField field) {
    switch (field.kind) {
      case ReportFilterKind.flag:
        return 'Yes';
      case ReportFilterKind.text:
        return _plain(filters[field.params.single]!);
      case ReportFilterKind.dates || ReportFilterKind.amounts:
        final show = field.kind == ReportFilterKind.dates
            ? _date
            : (String v) => v;
        final from = filters[field.params[0]]?.firstOrNull;
        final to = filters[field.params[1]]?.firstOrNull;
        if (from == null) return 'Up to ${show(to ?? '')}';
        return to == null
            ? 'From ${show(from)}'
            : '${show(from)} to ${show(to)}';
      case ReportFilterKind.choice:
        final values = filters[field.params.single]!;
        final labels = {
          for (final c in field.choices!(ref).value ?? const <ReportChoice>[])
            c.value: c.label,
        };
        return values.every(labels.containsKey)
            ? [for (final v in values) labels[v]!].join(', ')
            : _plain(values);
    }
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final fields = reportFilterFields(module);
    final kept = keptFilterKeys(module, filters);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        for (final field in fields)
          if (field.isSet(filters))
            _FilterRow(
              label: field.label,
              value: _summary(ref, field),
              onTap: field.kind == ReportFilterKind.flag
                  ? null
                  : () => _edit(context, field),
              onRemove: () => _remove(field.params),
            ),
        for (final key in kept)
          _FilterRow(
            label: _keptLabel(key),
            value: '${_plain(filters[key]!)} (set on the web)',
            onRemove: () => _remove([key]),
          ),
        if (fields.any((f) => !f.isSet(filters)))
          Align(
            alignment: AlignmentDirectional.centerStart,
            child: TextButton.icon(
              style: TextButton.styleFrom(minimumSize: const Size(44, 44)),
              onPressed: () => _add(context),
              icon: const Icon(LucideIcons.plus, size: 18),
              label: const Text('Add filter'),
            ),
          ),
      ],
    );
  }
}

class _FilterRow extends StatelessWidget {
  const _FilterRow({
    required this.label,
    required this.value,
    required this.onRemove,
    this.onTap,
  });

  final String label;
  final String value;
  final VoidCallback? onTap;
  final VoidCallback onRemove;

  @override
  Widget build(BuildContext context) {
    return Container(
      margin: const EdgeInsets.only(bottom: 8),
      decoration: BoxDecoration(
        color: AppColors.surface,
        border: Border.all(color: AppColors.border),
        borderRadius: AppLayout.borderRadiusMd,
      ),
      child: Row(
        children: [
          Expanded(
            child: InkWell(
              onTap: onTap,
              child: Padding(
                padding: const EdgeInsets.fromLTRB(12, 8, 0, 8),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      label,
                      style: AppTypography.caption.copyWith(
                        color: AppColors.textSecondary,
                      ),
                    ),
                    Text(value, style: AppTypography.body),
                  ],
                ),
              ),
            ),
          ),
          IconButton(
            constraints: const BoxConstraints(minWidth: 44, minHeight: 44),
            tooltip: 'Remove $label',
            onPressed: onRemove,
            icon: const Icon(LucideIcons.x, size: 18),
          ),
        ],
      ),
    );
  }
}

/// One or several of a filter's choices. A stored value that is not on offer
/// (somebody who left, a deleted tag) stays listed, so saving cannot drop it
/// unseen.
class _ChoiceSheet extends ConsumerStatefulWidget {
  const _ChoiceSheet({required this.field, required this.selected});

  final ReportFilterField field;
  final List<String> selected;

  @override
  ConsumerState<_ChoiceSheet> createState() => _ChoiceSheetState();
}

class _ChoiceSheetState extends ConsumerState<_ChoiceSheet> {
  late final List<String> _selected = [...widget.selected];
  String _query = '';

  void _tap(String value) {
    if (!widget.field.multi) {
      Navigator.pop(context, [value]);
      return;
    }
    setState(
      () => _selected.contains(value)
          ? _selected.remove(value)
          : _selected.add(value),
    );
  }

  @override
  Widget build(BuildContext context) {
    final field = widget.field;
    final loaded = field.choices!(ref);
    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 16, 8, 8),
          child: Row(
            children: [
              Expanded(child: Text(field.label, style: AppTypography.h3)),
              if (field.multi)
                TextButton(
                  style: TextButton.styleFrom(minimumSize: const Size(44, 44)),
                  onPressed: () => Navigator.pop(context, _selected),
                  child: const Text('Done'),
                ),
            ],
          ),
        ),
        Expanded(child: _body(loaded)),
      ],
    );
  }

  Widget _body(AsyncValue<List<ReportChoice>> loaded) {
    // A reload clears neither the old value nor the old error, so the order
    // here is what decides.
    if (loaded.isLoading && !loaded.hasValue && !loaded.hasError) {
      return const Center(child: CircularProgressIndicator());
    }
    if (loaded.hasError) {
      return Center(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Text('Could not load the choices.', style: AppTypography.body),
            TextButton(
              style: TextButton.styleFrom(minimumSize: const Size(44, 44)),
              onPressed: () => widget.field.retry?.call(ref),
              child: const Text('Try again'),
            ),
          ],
        ),
      );
    }
    final offered = loaded.value ?? const <ReportChoice>[];
    final known = {for (final c in offered) c.value};
    final all = [
      ...offered,
      for (final v in widget.selected)
        if (!known.contains(v))
          (value: v, label: _uuid.hasMatch(v) ? 'No longer listed' : v),
    ];
    final wanted = _query.trim().toLowerCase();
    final shown = [
      for (final c in all)
        if (c.label.toLowerCase().contains(wanted)) c,
    ];
    return Column(
      children: [
        if (all.length > 8)
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 0, 16, 8),
            child: TextField(
              decoration: const InputDecoration(
                hintText: 'Search',
                prefixIcon: Icon(LucideIcons.search, size: 18),
              ),
              onChanged: (v) => setState(() => _query = v),
            ),
          ),
        Expanded(
          child: shown.isEmpty
              ? Center(
                  child: Text(
                    all.isEmpty ? 'There is nothing to choose.' : 'No match.',
                    style: AppTypography.body,
                  ),
                )
              : ListView.builder(
                  itemCount: shown.length,
                  itemBuilder: (_, i) {
                    final on = _selected.contains(shown[i].value);
                    return ListTile(
                      selected: on,
                      title: Text(shown[i].label),
                      trailing: on
                          ? const Icon(LucideIcons.check, size: 18)
                          : null,
                      onTap: () => _tap(shown[i].value),
                    );
                  },
                ),
        ),
      ],
    );
  }
}

/// A text, or the two ends of a date or amount range. Pops one string per
/// parameter, empty for an end left open.
class _ValuesDialog extends StatefulWidget {
  const _ValuesDialog({required this.field, required this.initial});

  final ReportFilterField field;
  final List<String> initial;

  @override
  State<_ValuesDialog> createState() => _ValuesDialogState();
}

class _ValuesDialogState extends State<_ValuesDialog> {
  late final List<TextEditingController> _boxes = [
    for (final v in widget.initial) TextEditingController(text: v),
  ];
  String? _error;

  @override
  void dispose() {
    for (final box in _boxes) {
      box.dispose();
    }
    super.dispose();
  }

  Future<void> _pick(int i) async {
    final today = orgToday();
    final held = DateTime.tryParse(_boxes[i].text) ?? today;
    final first = DateTime(2000);
    final last = DateTime(today.year + 10, 12, 31);
    final picked = await showDatePicker(
      context: context,
      initialDate: held.isBefore(first)
          ? first
          : held.isAfter(last)
          ? last
          : held,
      firstDate: first,
      lastDate: last,
    );
    if (picked == null || !mounted) return;
    setState(() => _boxes[i].text = DateFormat('yyyy-MM-dd').format(picked));
  }

  void _done() {
    final values = [for (final b in _boxes) b.text.trim()];
    if (widget.field.kind == ReportFilterKind.amounts &&
        values.any((v) => v.isNotEmpty && num.tryParse(v) == null)) {
      setState(() => _error = 'Enter a number, like 5000.');
      return;
    }
    if (values.length == 2 && values.every((v) => v.isNotEmpty)) {
      final backwards = widget.field.kind == ReportFilterKind.amounts
          ? num.parse(values[0]) > num.parse(values[1])
          : values[0].compareTo(values[1]) > 0;
      if (backwards) {
        setState(() => _error = 'The first is after the second.');
        return;
      }
    }
    Navigator.pop(context, values);
  }

  Widget _box(int i) {
    final field = widget.field;
    final label = field.params.length == 1
        ? 'Contains'
        : field.kind == ReportFilterKind.dates
        ? const ['From', 'To'][i]
        : const ['At least', 'At most'][i];
    if (field.kind == ReportFilterKind.dates) {
      return Row(
        children: [
          Expanded(
            child: OutlinedButton(
              style: OutlinedButton.styleFrom(minimumSize: const Size(0, 44)),
              onPressed: () => _pick(i),
              child: Text(
                _boxes[i].text.isEmpty
                    ? '$label: any day'
                    : '$label: ${_date(_boxes[i].text)}',
              ),
            ),
          ),
          if (_boxes[i].text.isNotEmpty)
            IconButton(
              tooltip: 'Clear $label',
              constraints: const BoxConstraints(minWidth: 44, minHeight: 44),
              onPressed: () => setState(() => _boxes[i].clear()),
              icon: const Icon(LucideIcons.x, size: 18),
            ),
        ],
      );
    }
    return TextField(
      controller: _boxes[i],
      autofocus: i == 0,
      maxLength: 200,
      keyboardType: field.kind == ReportFilterKind.amounts
          ? const TextInputType.numberWithOptions(decimal: true)
          : TextInputType.text,
      decoration: InputDecoration(labelText: label, counterText: ''),
    );
  }

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      title: Text(widget.field.label),
      content: SingleChildScrollView(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            for (var i = 0; i < _boxes.length; i++) ...[
              if (i > 0) const SizedBox(height: 12),
              _box(i),
            ],
            if (_error != null) ...[
              const SizedBox(height: 8),
              Text(
                _error!,
                style: AppTypography.caption.copyWith(
                  color: AppColors.danger600,
                ),
              ),
            ],
          ],
        ),
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.pop(context),
          child: const Text('Cancel'),
        ),
        TextButton(onPressed: _done, child: const Text('Done')),
      ],
    );
  }
}
