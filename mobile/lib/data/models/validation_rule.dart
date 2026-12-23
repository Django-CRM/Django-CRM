import '../api/schema.g.dart' as api;
import 'automation.dart';

/// A record the organization refuses to save, and what it says.
class ValidationRule {
  final String id;
  final String name;
  final String objectKey;
  final String match;
  final List<ConditionDraft> conditions;
  final String message;

  /// The field the message is about, or empty for the whole record.
  final String field;
  final bool isActive;

  /// Why the rule is skipped, or null when it is checked.
  final String? problem;

  const ValidationRule({
    required this.id,
    this.name = '',
    this.objectKey = '',
    this.match = 'all',
    this.conditions = const [],
    this.message = '',
    this.field = '',
    this.isActive = true,
    this.problem,
  });

  /// Reads a `ValidationRule`.
  factory ValidationRule.fromJson(Map<String, dynamic> json) {
    final w = api.ValidationRule.fromJson(json);
    final stored = json['conditions'];
    return ValidationRule(
      id: w.id ?? '',
      name: w.name ?? '',
      objectKey: w.objectKey ?? '',
      match: json['match']?.toString() ?? 'all',
      conditions: [
        if (stored is List)
          for (final c in stored)
            if (c is Map) ConditionDraft.fromJson(Map<String, dynamic>.from(c)),
      ],
      message: w.message ?? '',
      field: w.field ?? '',
      isActive: w.isActive ?? true,
      problem: w.problem,
    );
  }

  /// `On`, `Off`, or `Not checked` for a rule that is on but skipped.
  String get stateLabel => !isActive
      ? 'Off'
      : problem == null
      ? 'On'
      : 'Not checked';
}

/// The record types a rule can sit on, without their people fields: a
/// record's people are stored after it is, so no save can be judged on them.
List<AutomationObject> validationObjects(AutomationCatalogue catalogue) => [
  for (final o in catalogue.objects)
    if (!o.key.startsWith('obj:'))
      AutomationObject(
        key: o.key,
        label: o.label,
        labelPlural: o.labelPlural,
        fields: [
          for (final f in o.fields)
            if (f.type != 'people') f,
        ],
      ),
];
