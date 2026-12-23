import 'package:flutter/material.dart';

import '../../config/api_config.dart';
import '../../core/theme/theme.dart';
import '../../data/api/schema.g.dart' as api;
import '../../services/api_service.dart';
import '../../services/history_text.dart';

/// What was changed on this record, by whom and when, as the web's
/// `RecordHistory`. Closed until someone opens it, so a screen never waits for
/// it. Asked for again when the screen hands over a new [record], since that
/// can be a change.
class RecordHistory extends StatefulWidget {
  const RecordHistory({
    super.key,
    required this.object,
    required this.recordId,
    required this.record,
  });

  final String object;
  final String recordId;
  final Object record;

  @override
  State<RecordHistory> createState() => _RecordHistoryState();
}

class _RecordHistoryState extends State<RecordHistory> {
  bool _open = false;
  bool _loading = false;
  bool _failed = false;
  String _field = '';
  List<api.HistoryEntry> _entries = const [];
  List<api.HistoryField> _fields = const [];
  int? _next;
  int _asked = 0;

  @override
  void didUpdateWidget(RecordHistory old) {
    super.didUpdateWidget(old);
    if (_open && !identical(old.record, widget.record)) _load();
  }

  Future<void> _load({int offset = 0}) async {
    final mine = ++_asked;
    _loading = true;
    final response = await ApiService().get(
      ApiConfig.recordHistory(widget.object, widget.recordId),
      queryParams: {
        if (_field.isNotEmpty) 'field': _field,
        if (offset > 0) 'offset': '$offset',
      },
    );
    // A newer question was asked meanwhile.
    if (!mounted || mine != _asked) return;
    final data = response.data;
    setState(() {
      _loading = false;
      _failed = !response.success || data == null;
      if (data == null || _failed) return;
      final page = api.RecordHistoryResponse.fromJson(data);
      _entries = [if (offset > 0) ..._entries, ...?page.results];
      _fields = page.fields ?? const [];
      _next = page.next;
    });
  }

  void _again({int offset = 0}) => setState(() {
    _load(offset: offset);
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      decoration: BoxDecoration(
        color: AppColors.surface,
        borderRadius: AppLayout.borderRadiusLg,
        border: Border.all(color: AppColors.border),
      ),
      child: Material(
        type: MaterialType.transparency,
        child: Theme(
          data: Theme.of(context).copyWith(dividerColor: Colors.transparent),
          child: ExpansionTile(
            title: Text('Change history', style: AppTypography.label),
            expandedCrossAxisAlignment: CrossAxisAlignment.start,
            childrenPadding: const EdgeInsets.fromLTRB(16, 0, 16, 12),
            onExpansionChanged: (open) => setState(() {
              _open = open;
              if (open) _load();
            }),
            children: _content(),
          ),
        ),
      ),
    );
  }

  List<Widget> _content() {
    return [
      if (_fields.length > 1)
        DropdownButton<String>(
          value: _field,
          isExpanded: true,
          items: [
            const DropdownMenuItem(value: '', child: Text('All fields')),
            for (final f in _fields)
              DropdownMenuItem(
                value: f.field ?? '',
                child: Text(f.label ?? '', overflow: TextOverflow.ellipsis),
              ),
          ],
          onChanged: (field) => setState(() {
            _field = field ?? '';
            _load();
          }),
        ),
      if (_failed) ...[
        _note('Could not load the change history.'),
        TextButton(onPressed: _again, child: const Text('Retry')),
      ] else if (_entries.isEmpty)
        _note(_loading ? 'Loading…' : 'No changes recorded yet.')
      else ...[
        for (final entry in _entries) _entry(entry),
        if (_next != null)
          TextButton(
            onPressed: _loading ? null : () => _again(offset: _next!),
            child: const Text('Show more'),
          ),
      ],
    ];
  }

  Widget _note(String text) => Padding(
    padding: const EdgeInsets.symmetric(vertical: 8),
    child: Text(
      text,
      style: AppTypography.caption.copyWith(color: AppColors.textSecondary),
    ),
  );

  Widget _entry(api.HistoryEntry entry) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 8),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          for (final change in entry.changes ?? const <api.HistoryChange>[])
            Text.rich(
              TextSpan(
                children: [
                  TextSpan(
                    text: '${change.label ?? ''}  ',
                    style: const TextStyle(fontWeight: FontWeight.w600),
                  ),
                  TextSpan(
                    text: historyValue(change.type, change.old),
                    style: TextStyle(color: AppColors.textSecondary),
                  ),
                  const TextSpan(text: ' → ', semanticsLabel: ' changed to '),
                  TextSpan(text: historyValue(change.type, change.new_)),
                ],
              ),
              style: AppTypography.body,
            ),
          const SizedBox(height: 2),
          Text(
            '${changedBy(entry)} · ${historyTime(entry.createdAt)}',
            style: AppTypography.caption.copyWith(
              color: AppColors.textSecondary,
            ),
          ),
        ],
      ),
    );
  }
}
