import 'package:intl/intl.dart';

import '../data/api/schema.g.dart' as api;

/// How a record's change history reads, in the web's words
/// (`frontend/src/lib/v2/history.ts`).
String changedBy(api.HistoryEntry entry) {
  final actor = entry.actor ?? '';
  final person = actor.isEmpty ? 'Someone who has left' : actor;
  return switch (entry.source) {
    'automation' => 'Automation: ${entry.sourceName ?? ''}',
    'import' => '$person, by an import',
    'bulk' => '$person, in a bulk edit',
    'api' => '$person, through the API',
    'system' => 'System',
    _ => person,
  };
}

/// One side of a change, "empty" when there was nothing.
String historyValue(String? type, Object? value) {
  if (type == 'boolean') return value == true ? 'Yes' : 'No';
  if (value == null || value == '') return 'empty';
  if (value is List) return value.isEmpty ? 'empty' : value.join(', ');
  if (type == 'date') {
    final date = DateTime.tryParse('$value');
    if (date != null) return DateFormat('d MMMM yyyy').format(date);
  }
  return '$value';
}

String historyTime(String? iso) {
  final time = DateTime.tryParse(iso ?? '');
  if (time == null) return '';
  return DateFormat('d MMMM yyyy, HH:mm').format(time.toLocal());
}
