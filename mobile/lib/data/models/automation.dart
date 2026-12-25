import '../api/schema.g.dart' as api;

Map<String, dynamic> _map(dynamic v) =>
    v is Map ? Map<String, dynamic>.from(v) : <String, dynamic>{};

List<Map<String, dynamic>> _maps(dynamic v) => v is List
    ? [
        for (final e in v)
          if (e is Map) _map(e),
      ]
    : const [];

String _str(dynamic v, [String fallback = '']) => v?.toString() ?? fallback;

String _label(String? v, String fallback) =>
    v == null || v.isEmpty ? fallback : v;

/// A deep copy of decoded JSON, so a draft never shares a list or map.
dynamic _clone(dynamic v) {
  if (v is Map) {
    return <String, dynamic>{
      for (final e in v.entries) e.key.toString(): _clone(e.value),
    };
  }
  if (v is List) return [for (final e in v) _clone(e)];
  return v;
}

class RulePerson {
  final String id;
  final String name;

  const RulePerson({required this.id, this.name = ''});

  /// Reads a `RuleOwner`; the catalogue's `AutomationCataloguePerson` is the
  /// same shape.
  factory RulePerson.fromJson(Map<String, dynamic> json) {
    final w = api.RuleOwner.fromJson(json);
    return RulePerson(id: w.id ?? '', name: w.name ?? '');
  }
}

class RuleEndpoint {
  final String id;
  final String description;

  const RuleEndpoint({required this.id, this.description = ''});

  /// Reads an `AutomationCatalogueEndpoint`.
  factory RuleEndpoint.fromJson(Map<String, dynamic> json) {
    final w = api.AutomationCatalogueEndpoint.fromJson(json);
    return RuleEndpoint(id: w.id ?? '', description: w.description ?? '');
  }
}

class RuleChoice {
  final String value;
  final String label;
  final String group;
  final bool settable;

  const RuleChoice({
    required this.value,
    required this.label,
    this.group = '',
    this.settable = true,
  });

  /// Reads an `AutomationCatalogueChoice`.
  factory RuleChoice.fromJson(Map<String, dynamic> json) {
    final w = api.AutomationCatalogueChoice.fromJson(json);
    final value = w.value ?? '';
    return RuleChoice(
      value: value,
      label: _label(w.label, value),
      group: w.group ?? '',
      settable: w.settable ?? true,
    );
  }
}

class RuleField {
  final String key;
  final String label;
  final String type;
  final List<RuleChoice> choices;
  final bool settable;

  const RuleField({
    required this.key,
    required this.label,
    this.type = 'text',
    this.choices = const [],
    this.settable = true,
  });

  /// Reads an `AutomationCatalogueField`.
  factory RuleField.fromJson(Map<String, dynamic> json) {
    final w = api.AutomationCatalogueField.fromJson(json);
    final key = w.key ?? '';
    return RuleField(
      key: key,
      label: _label(w.label, key),
      type: w.type ?? 'text',
      choices: [
        for (final c in w.choices ?? const <api.AutomationCatalogueChoice>[])
          RuleChoice.fromJson(c.json),
      ],
      settable: w.settable ?? true,
    );
  }
}

class RuleLinkSpec {
  final String id;
  final String label;
  final String objectKey;

  const RuleLinkSpec({required this.id, this.label = '', this.objectKey = ''});

  /// Reads an `AutomationCatalogueLink`.
  factory RuleLinkSpec.fromJson(Map<String, dynamic> json) {
    final w = api.AutomationCatalogueLink.fromJson(json);
    return RuleLinkSpec(
      id: w.id ?? '',
      label: w.label ?? '',
      objectKey: w.objectKey ?? '',
    );
  }
}

/// A trigger besides created and updated, read as "Ticket [label]".
class RuleEvent {
  final String key;
  final String label;

  const RuleEvent({required this.key, this.label = ''});

  /// Reads an `AutomationCatalogueEvent`.
  factory RuleEvent.fromJson(Map<String, dynamic> json) {
    final w = api.AutomationCatalogueEvent.fromJson(json);
    final key = w.key ?? '';
    return RuleEvent(key: key, label: _label(w.label, key));
  }
}

class RuleTag {
  final String id;
  final String name;

  const RuleTag({required this.id, this.name = ''});

  /// Reads an `AutomationCatalogueTag`.
  factory RuleTag.fromJson(Map<String, dynamic> json) {
    final w = api.AutomationCatalogueTag.fromJson(json);
    return RuleTag(id: w.id ?? '', name: w.name ?? '');
  }
}

class RuleParent {
  final String key;
  final String label;

  const RuleParent({required this.key, this.label = ''});

  /// Reads an `AutomationCatalogueParent`.
  factory RuleParent.fromJson(Map<String, dynamic> json) {
    final w = api.AutomationCatalogueParent.fromJson(json);
    return RuleParent(key: w.key ?? '', label: w.label ?? '');
  }
}

class AutomationObject {
  final String key;
  final String label;
  final String labelPlural;
  final List<RuleField> fields;
  final RuleParent? parent;
  final List<RuleLinkSpec> links;
  final List<RuleEvent> events;
  final bool hasTags;

  /// The fields a date trigger may name; empty on a server older than 1.59.0.
  final List<String> dateFields;

  /// Whether a rule may run every day or week; false on a server older than
  /// 1.60.0.
  final bool repeats;

  const AutomationObject({
    required this.key,
    required this.label,
    required this.labelPlural,
    this.fields = const [],
    this.parent,
    this.links = const [],
    this.events = const [],
    this.hasTags = false,
    this.dateFields = const [],
    this.repeats = false,
  });

  /// Reads an `AutomationCatalogueObject`.
  factory AutomationObject.fromJson(Map<String, dynamic> json) {
    final w = api.AutomationCatalogueObject.fromJson(json);
    final key = w.key ?? '';
    final label = _label(w.label, key);
    final parent = w.parent;
    return AutomationObject(
      key: key,
      label: label,
      labelPlural: _label(w.labelPlural, label),
      fields: [
        for (final f in w.fields ?? const <api.AutomationCatalogueField>[])
          RuleField.fromJson(f.json),
      ],
      parent: parent == null ? null : RuleParent.fromJson(parent.json),
      links: [
        for (final l in w.links ?? const <api.AutomationCatalogueLink>[])
          RuleLinkSpec.fromJson(l.json),
      ],
      events: [
        for (final e in w.events ?? const <api.AutomationCatalogueEvent>[])
          RuleEvent.fromJson(e.json),
      ],
      hasTags: w.hasTags ?? false,
      dateFields: w.dateFields ?? const [],
      repeats: w.repeats ?? false,
    );
  }
}

/// The answer of `GET /api/automation/catalogue/`.
class AutomationCatalogue {
  final List<AutomationObject> objects;
  final Map<String, List<String>> operators;
  final List<String> updateOnlyOperators;
  final List<String> actions;
  final List<RulePerson> people;
  final List<RuleEndpoint> endpoints;
  final List<RuleTag> tags;
  final int maxConditions;
  final int maxActions;

  /// The longest a rule may wait; 0 on a server older than 1.58.0.
  final int maxWaitHours;

  const AutomationCatalogue({
    this.objects = const [],
    this.operators = const {},
    this.updateOnlyOperators = const [],
    this.actions = const [],
    this.people = const [],
    this.endpoints = const [],
    this.tags = const [],
    this.maxConditions = 20,
    this.maxActions = 10,
    this.maxWaitHours = 0,
  });

  /// Reads an `AutomationCatalogueResponse`.
  factory AutomationCatalogue.fromJson(Map<String, dynamic> json) {
    final w = api.AutomationCatalogueResponse.fromJson(json);
    return AutomationCatalogue(
      objects: [
        for (final o in w.objects ?? const <api.AutomationCatalogueObject>[])
          AutomationObject.fromJson(o.json),
      ],
      operators: w.operators ?? const {},
      updateOnlyOperators: w.updateOnlyOperators ?? const [],
      actions: w.actions ?? const [],
      people: [
        for (final p in w.people ?? const <api.AutomationCataloguePerson>[])
          RulePerson.fromJson(p.json),
      ],
      endpoints: [
        for (final e
            in w.endpoints ?? const <api.AutomationCatalogueEndpoint>[])
          RuleEndpoint.fromJson(e.json),
      ],
      tags: [
        for (final t in w.tags ?? const <api.AutomationCatalogueTag>[])
          RuleTag.fromJson(t.json),
      ],
      maxConditions: w.limits?.conditions ?? 20,
      maxActions: w.limits?.actions ?? 10,
      maxWaitHours: w.limits?.waitHours ?? 0,
    );
  }
}

class TriggerDraft {
  String event;
  String? field;
  dynamic to;

  /// Only on a date trigger: days after the date, negative for before.
  int days;

  /// Only on a schedule: 0 for Monday to 6 for Sunday, null for every day.
  int? weekday;

  /// The rest is only on a button trigger.
  String label;
  String who;
  bool confirm;
  String? ask;

  TriggerDraft({
    this.event = 'created',
    this.field,
    this.to,
    this.days = 0,
    this.weekday,
    this.label = '',
    this.who = 'everyone',
    this.confirm = false,
    this.ask,
  });

  factory TriggerDraft.fromJson(dynamic json) {
    final m = _map(json);
    final field = m['field'];
    return TriggerDraft(
      event: _str(m['event'], 'created'),
      field: field is String ? field : null,
      to: _clone(m['to']),
      days: m['days'] is int ? m['days'] as int : 0,
      weekday: m['weekday'] is int ? m['weekday'] as int : null,
      label: _str(m['label']),
      who: _str(m['who'], 'everyone'),
      confirm: m['confirm'] == true,
      ask: m['ask'] is String ? m['ask'] as String : null,
    );
  }

  TriggerDraft copy() => TriggerDraft(
    event: event,
    field: field,
    to: _clone(to),
    days: days,
    weekday: weekday,
    label: label,
    who: who,
    confirm: confirm,
    ask: ask,
  );
}

class ConditionDraft {
  String field;
  String op;
  dynamic value;

  ConditionDraft({this.field = '', this.op = '', this.value});

  factory ConditionDraft.fromJson(Map<String, dynamic> json) => ConditionDraft(
    field: _str(json['field']),
    op: _str(json['op']),
    value: _clone(json['value']),
  );

  ConditionDraft copy() =>
      ConditionDraft(field: field, op: op, value: _clone(value));
}

class ActionDraft {
  String type;
  Map<String, dynamic> values;

  ActionDraft({this.type = '', Map<String, dynamic>? values})
    : values = values ?? <String, dynamic>{};

  factory ActionDraft.fromJson(Map<String, dynamic> json) => ActionDraft(
    type: _str(json['type']),
    values: {
      for (final e in json.entries)
        if (e.key != 'type') e.key: _clone(e.value),
    },
  );

  ActionDraft copy() =>
      ActionDraft(type: type, values: _clone(values) as Map<String, dynamic>);
}

class AutomationRule {
  final String id;
  final String name;
  final String objectKey;
  final TriggerDraft trigger;
  final String match;
  final List<ConditionDraft> conditions;
  final List<ActionDraft> actions;
  final bool isActive;
  final bool stopProcessing;

  /// Hours between the change and the actions; null acts at once.
  final int? waitHours;
  final RulePerson? owner;
  final DateTime? switchedOnAt;
  final String pausedReason;

  const AutomationRule({
    required this.id,
    this.name = '',
    this.objectKey = '',
    required this.trigger,
    this.match = 'all',
    this.conditions = const [],
    this.actions = const [],
    this.isActive = false,
    this.stopProcessing = false,
    this.waitHours,
    this.owner,
    this.switchedOnAt,
    this.pausedReason = '',
  });

  /// Reads a `Rule`. Its trigger, conditions and actions are free-form JSON
  /// in the schema, so the drafts read those themselves.
  factory AutomationRule.fromJson(Map<String, dynamic> json) {
    final w = api.Rule.fromJson(json);
    final owner = w.owner;
    return AutomationRule(
      id: w.id ?? '',
      name: w.name ?? '',
      objectKey: w.objectKey ?? '',
      trigger: TriggerDraft.fromJson(w.trigger),
      match: w.match ?? 'all',
      conditions: _maps(w.conditions).map(ConditionDraft.fromJson).toList(),
      actions: _maps(w.actions).map(ActionDraft.fromJson).toList(),
      isActive: w.isActive ?? false,
      stopProcessing: w.stopProcessing ?? false,
      waitHours: w.waitHours,
      owner: owner == null ? null : RulePerson.fromJson(owner.json),
      switchedOnAt: DateTime.tryParse(w.switchedOnAt ?? ''),
      pausedReason: w.pausedReason ?? '',
    );
  }
}

/// A rule as `GET rules/` lists it: the detail route carries no status.
class AutomationRuleRow extends AutomationRule {
  final String status;
  final String statusText;
  final int runs7d;
  final int failures7d;

  /// Records the rule is waiting to act on.
  final int waiting;

  const AutomationRuleRow({
    required super.id,
    super.name,
    super.objectKey,
    required super.trigger,
    super.match,
    super.conditions,
    super.actions,
    super.isActive,
    super.stopProcessing,
    super.waitHours,
    super.owner,
    super.switchedOnAt,
    super.pausedReason,
    this.status = 'off',
    this.statusText = '',
    this.runs7d = 0,
    this.failures7d = 0,
    this.waiting = 0,
  });

  /// Reads a `RuleRow`: a `Rule` with its status and last week's counts.
  factory AutomationRuleRow.fromJson(Map<String, dynamic> json) {
    final rule = AutomationRule.fromJson(json);
    final w = api.RuleRow.fromJson(json);
    return AutomationRuleRow(
      id: rule.id,
      name: rule.name,
      objectKey: rule.objectKey,
      trigger: rule.trigger,
      match: rule.match,
      conditions: rule.conditions,
      actions: rule.actions,
      isActive: rule.isActive,
      stopProcessing: rule.stopProcessing,
      waitHours: rule.waitHours,
      owner: rule.owner,
      switchedOnAt: rule.switchedOnAt,
      pausedReason: rule.pausedReason,
      status: w.status ?? 'off',
      statusText: w.statusText ?? '',
      runs7d: w.runs7d ?? 0,
      failures7d: w.failures7d ?? 0,
      waiting: w.waiting ?? 0,
    );
  }
}

class AutomationRulesAnswer {
  final String? summary;
  final List<AutomationRuleRow> rules;

  const AutomationRulesAnswer({this.summary, this.rules = const []});

  /// Reads an `AutomationRuleListResponse`.
  factory AutomationRulesAnswer.fromJson(Map<String, dynamic> json) {
    final w = api.AutomationRuleListResponse.fromJson(json);
    return AutomationRulesAnswer(
      summary: w.summary,
      rules: [
        for (final r in w.results ?? const <api.RuleRow>[])
          AutomationRuleRow.fromJson(r.json),
      ],
    );
  }
}

class RunStep {
  final int action;
  final String type;
  final String status;
  final String text;

  const RunStep({
    this.action = 0,
    this.type = '',
    this.status = '',
    this.text = '',
  });

  /// Reads an `AutomationStep`.
  factory RunStep.fromJson(Map<String, dynamic> json) {
    final w = api.AutomationStep.fromJson(json);
    return RunStep(
      action: w.action ?? 0,
      type: w.type ?? '',
      status: w.status ?? '',
      text: w.text ?? '',
    );
  }
}

class AutomationRun {
  final String id;
  final DateTime? createdAt;
  final String recordId;
  final String recordName;
  final String objectKey;
  final String status;
  final String reason;
  final List<RunStep> steps;
  final int skippedCount;
  final String? triggeredByRuleName;

  /// Who clicked the button that started the run, null for any other run.
  final String? clickedByName;
  final String answer;

  const AutomationRun({
    required this.id,
    this.createdAt,
    this.recordId = '',
    this.recordName = '',
    this.objectKey = '',
    this.status = '',
    this.reason = '',
    this.steps = const [],
    this.skippedCount = 0,
    this.triggeredByRuleName,
    this.clickedByName,
    this.answer = '',
  });

  /// Reads a `Run`.
  factory AutomationRun.fromJson(Map<String, dynamic> json) {
    final w = api.Run.fromJson(json);
    final byName = w.triggeredBy?.ruleName ?? '';
    return AutomationRun(
      id: w.id ?? '',
      createdAt: DateTime.tryParse(w.createdAt ?? ''),
      recordId: w.recordId ?? '',
      recordName: w.recordName ?? '',
      objectKey: w.objectKey ?? '',
      status: w.status ?? '',
      reason: w.reason ?? '',
      steps: [
        for (final s in w.steps ?? const <api.AutomationStep>[])
          RunStep.fromJson(s.json),
      ],
      skippedCount: w.skippedCount ?? 0,
      triggeredByRuleName: byName.isEmpty ? null : byName,
      clickedByName: w.clickedBy == null
          ? null
          : (w.clickedBy!.name ?? '').isEmpty
          ? 'a member'
          : w.clickedBy!.name,
      answer: w.answer ?? '',
    );
  }
}

/// One button of a record the person may tap.
class RecordButton {
  final String id;
  final String label;
  final bool confirm;

  /// The question to ask first, null for none.
  final String? ask;

  const RecordButton({
    required this.id,
    required this.label,
    this.confirm = false,
    this.ask,
  });

  factory RecordButton.fromJson(Map<String, dynamic> json) {
    final w = api.Button.fromJson(json);
    final ask = w.ask ?? '';
    return RecordButton(
      id: w.id ?? '',
      label: w.label ?? '',
      confirm: w.confirm ?? false,
      ask: ask.isEmpty ? null : ask,
    );
  }
}

class RunPage {
  final List<AutomationRun> runs;
  final int count;
  final int offset;

  const RunPage({this.runs = const [], this.count = 0, this.offset = 0});

  /// Reads an `AutomationRunListResponse`.
  factory RunPage.fromJson(Map<String, dynamic> json, {int offset = 0}) {
    final w = api.AutomationRunListResponse.fromJson(json);
    final runs = [
      for (final r in w.results ?? const <api.Run>[])
        AutomationRun.fromJson(r.json),
    ];
    return RunPage(runs: runs, count: w.count ?? runs.length, offset: offset);
  }
}

/// The editable form of a rule. Task 2's body builder turns it into JSON.
class RuleDraft {
  String name;
  String objectKey;
  TriggerDraft trigger;
  String match;
  List<ConditionDraft> conditions;
  List<ActionDraft> actions;
  bool stopProcessing;
  int? waitHours;

  RuleDraft({
    this.name = '',
    required this.objectKey,
    TriggerDraft? trigger,
    this.match = 'all',
    List<ConditionDraft>? conditions,
    List<ActionDraft>? actions,
    this.stopProcessing = false,
    this.waitHours,
  }) : trigger = trigger ?? TriggerDraft(),
       conditions = conditions ?? [],
       actions = actions ?? [];

  factory RuleDraft.blank(String objectKey) => RuleDraft(objectKey: objectKey);

  factory RuleDraft.from(AutomationRule rule) => RuleDraft(
    name: rule.name,
    objectKey: rule.objectKey,
    trigger: rule.trigger,
    match: rule.match,
    conditions: rule.conditions,
    actions: rule.actions,
    stopProcessing: rule.stopProcessing,
    waitHours: rule.waitHours,
  ).copy();

  RuleDraft copy() => RuleDraft(
    name: name,
    objectKey: objectKey,
    trigger: trigger.copy(),
    match: match,
    conditions: [for (final c in conditions) c.copy()],
    actions: [for (final a in actions) a.copy()],
    stopProcessing: stopProcessing,
    waitHours: waitHours,
  );
}
