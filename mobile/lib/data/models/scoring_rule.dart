import '../api/schema.g.dart' as api;
import 'automation.dart';

/// Points a lead gets while the conditions hold.
class ScoringRule {
  final String id;
  final String name;
  final String match;
  final List<ConditionDraft> conditions;
  final int points;
  final bool isActive;

  /// Why the rule is skipped, or null when it counts.
  final String? problem;

  const ScoringRule({
    required this.id,
    this.name = '',
    this.match = 'all',
    this.conditions = const [],
    this.points = 0,
    this.isActive = true,
    this.problem,
  });

  /// Reads a `ScoringRule`.
  factory ScoringRule.fromJson(Map<String, dynamic> json) {
    final w = api.ScoringRule.fromJson(json);
    final stored = json['conditions'];
    return ScoringRule(
      id: w.id ?? '',
      name: w.name ?? '',
      match: json['match']?.toString() ?? 'all',
      conditions: [
        if (stored is List)
          for (final c in stored)
            if (c is Map) ConditionDraft.fromJson(Map<String, dynamic>.from(c)),
      ],
      points: w.points ?? 0,
      isActive: w.isActive ?? true,
      problem: w.problem,
    );
  }

  /// `On`, `Off`, or `Not counted` for a rule that is on but skipped.
  String get stateLabel => !isActive
      ? 'Off'
      : problem == null
      ? 'On'
      : 'Not counted';
}

/// The rules, and a lead with the fields their conditions may read.
class ScoringRules {
  const ScoringRules({this.rules = const [], this.fields = const []});

  final List<ScoringRule> rules;
  final List<RuleField> fields;

  /// Reads a `ScoringRuleListResponse`.
  factory ScoringRules.fromJson(Map<String, dynamic> json) {
    final w = api.ScoringRuleListResponse.fromJson(json);
    return ScoringRules(
      rules: [
        for (final r in w.results ?? const <api.ScoringRule>[])
          ScoringRule.fromJson(r.json),
      ],
      fields: [
        for (final f in w.fields ?? const <api.AutomationCatalogueField>[])
          RuleField.fromJson(f.json),
      ],
    );
  }

  AutomationObject get lead => AutomationObject(
    key: 'lead',
    label: 'Lead',
    labelPlural: 'Leads',
    fields: fields,
  );
}

/// Points with their sign, since a rule can take some away.
String pointsText(int points) =>
    points > 0 ? '+$points' : '\u2212${points.abs()}';
