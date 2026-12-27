import '../api/schema.g.dart' as api;

/// Per-org schema row describing a single custom field on an entity.
///
/// Mirrors `common.models.CustomFieldDefinition` on the backend. The form
/// renderer uses `fieldType` to pick the input widget and `options` for
/// dropdown choices. Values live on the entity itself under `custom_fields`.
class CustomFieldDefinition {
  final String id;
  final String targetModel;
  final String key;
  final String label;
  final CustomFieldType fieldType;
  final List<CustomFieldOption> options;
  final bool isRequired;

  /// Set on a calculated field, whose value the server works out from the
  /// record's other fields. Read, never typed in: see [TypedCustomFields].
  final String formula;

  /// Whether the field is offered as a list filter. Read by the settings
  /// screen only; the form renderer has no use for it.
  final bool isFilterable;

  final int displayOrder;
  final bool isActive;

  /// How many records of [targetModel] predate this field and carry no value
  /// for it. Computed server-side and only present when the request did not
  /// pass `include_counts=false`, so it is 0 on the form-rendering path.
  ///
  /// This is the number the settings screen exists to show: marking a field
  /// required binds writes from that moment on and backfills nothing, so
  /// "Required" beside a non-zero count is a promise the stored data does not
  /// keep.
  final int recordsMissingValue;

  const CustomFieldDefinition({
    required this.id,
    required this.targetModel,
    required this.key,
    required this.label,
    required this.fieldType,
    this.options = const [],
    this.isRequired = false,
    this.formula = '',
    this.isFilterable = false,
    this.displayOrder = 0,
    this.isActive = true,
    this.recordsMissingValue = 0,
  });

  String get typeLabel => formula.isEmpty
      ? fieldType.label
      : 'Calculated ${fieldType.label.toLowerCase()}';

  /// Reads a `CustomFieldDefinitionRow`, the `/api/custom-fields/` row.
  /// Detail responses send the plain `CustomFieldDefinition`, which is the
  /// same without `records_missing_value`.
  factory CustomFieldDefinition.fromJson(Map<String, dynamic> json) {
    final w = api.CustomFieldDefinitionRow.fromJson(json);
    // A list of `{value, label}`, or `{}` for a field that has none.
    final rawOptions = w.options;
    final List<CustomFieldOption> parsedOptions = [];
    if (rawOptions is List) {
      for (final o in rawOptions) {
        if (o is Map<String, dynamic>) {
          final value = o['value']?.toString() ?? '';
          if (value.isEmpty) continue;
          parsedOptions.add(
            CustomFieldOption(
              value: value,
              label: o['label']?.toString() ?? value,
            ),
          );
        }
      }
    }
    return CustomFieldDefinition(
      id: w.id ?? '',
      targetModel: w.targetModel ?? '',
      key: w.key ?? '',
      label: w.label ?? '',
      fieldType: CustomFieldType.fromString(w.fieldType),
      options: parsedOptions,
      isRequired: w.isRequired ?? false,
      formula: w.formula ?? '',
      isFilterable: w.isFilterable ?? false,
      displayOrder: w.displayOrder ?? 0,
      isActive: w.isActive ?? true,
      recordsMissingValue: w.recordsMissingValue ?? 0,
    );
  }
}

/// The fields a person fills in, so not the calculated ones.
extension TypedCustomFields on Iterable<CustomFieldDefinition> {
  List<CustomFieldDefinition> get typed =>
      where((d) => d.formula.isEmpty).toList(growable: false);
}

class CustomFieldOption {
  final String value;
  final String label;
  const CustomFieldOption({required this.value, required this.label});
}

enum CustomFieldType {
  text('text', 'Text'),
  textarea('textarea', 'Long text'),
  number('number', 'Number'),
  dropdown('dropdown', 'Dropdown'),
  date('date', 'Date'),
  checkbox('checkbox', 'Checkbox');

  final String value;

  /// Matches `FIELD_TYPE_LABEL` in `frontend/src/lib/v2/enums.ts`, so the two
  /// clients name the same type the same way.
  final String label;

  const CustomFieldType(this.value, this.label);

  static CustomFieldType fromString(String? value) {
    return CustomFieldType.values.firstWhere(
      (t) => t.value == value,
      orElse: () => CustomFieldType.text,
    );
  }
}

/// The record types the backend will attach a custom field to, with the names
/// this app already uses for them elsewhere (`Case` is a ticket, `Opportunity`
/// is a deal).
///
/// Mirrors the custom-field targets in `backend/common/object_registry.py` and
/// `TARGET_MODEL_LABEL` in `frontend/src/lib/v2/enums.ts`.
/// `CustomFieldDefinitionSerializer` rejects anything outside this set, so
/// offering a wider list would only produce a 400.
const Map<String, String> customFieldTargets = {
  'Account': 'Accounts',
  'Case': 'Tickets',
  'Contact': 'Contacts',
  'Estimate': 'Estimates',
  'Invoice': 'Invoices',
  'Lead': 'Leads',
  'Opportunity': 'Deals',
  'RecurringInvoice': 'Recurring invoices',
  'Task': 'Tasks',
};

/// The module that serves each target; Account and Contact are always on.
/// Twin of `TARGET_MODULES` in `frontend/src/lib/v2/modules.ts`.
const Map<String, String> customFieldTargetModules = {
  'Lead': 'leads',
  'Opportunity': 'deals',
  'Case': 'tickets',
  'Task': 'tasks',
  'Invoice': 'invoices',
  'Estimate': 'invoices',
  'RecurringInvoice': 'invoices',
};

String customFieldTargetLabel(String targetModel) =>
    customFieldTargets[targetModel] ?? targetModel;

/// The `custom_field_definitions` a detail response carries beside its record:
/// the active fields for that record type, in display order. Empty when the
/// key is absent or malformed.
///
/// Nine detail components publish the key with the same type, so the body is
/// read as `EstimateDetail`, the one that carries little else.
List<CustomFieldDefinition> customFieldDefinitionsIn(
  Map<String, dynamic>? body,
) {
  if (body == null) return const [];
  final rows = api.EstimateDetail.fromJson(body).customFieldDefinitions;
  if (rows == null) return const [];
  return rows
      .map((row) => CustomFieldDefinition.fromJson(row.json))
      .toList(growable: false);
}

/// The required fields in [definitions] that [values] leaves empty, keyed by
/// field key, each with the sentence shown beside it.
///
/// `common.custom_fields.validate_payload` refuses the same saves; this only
/// saves the round trip. A checkbox the user never touched counts as `false`,
/// which is set; [sendableCustomFields] puts that `false` on the wire, as the
/// web does.
Map<String, String> missingRequiredCustomFields(
  List<CustomFieldDefinition> definitions,
  Map<String, dynamic> values,
) {
  return {
    for (final def in definitions.typed)
      if (def.isRequired &&
          def.fieldType != CustomFieldType.checkbox &&
          _isBlank(values[def.key]))
        def.key: '${def.label} is required',
  };
}

/// The sentence for a number field holding text that is not a number, such
/// as `1.2.3`, or null. The input keeps what was typed, so this is the only
/// place the mistake shows before the server refuses it.
String? customFieldNumberError(CustomFieldDefinition def, Object? value) {
  if (def.fieldType != CustomFieldType.number) return null;
  if (value is! String || value.trim().isEmpty) return null;
  return num.tryParse(value.trim()) == null
      ? '${def.label} must be a number'
      : null;
}

/// Everything to flag beside a field before saving: unparseable numbers and
/// missing required fields.
Map<String, String> customFieldProblems(
  List<CustomFieldDefinition> definitions,
  Map<String, dynamic> values,
) {
  return {
    for (final def in definitions)
      def.key: ?customFieldNumberError(def, values[def.key]),
    ...missingRequiredCustomFields(definitions, values),
  };
}

/// The server's sentence for each field in [definitions] that a refused save
/// named, keyed by field key, such as `{'budget': 'Budget is required'}`.
///
/// A refused save answers `errors.custom_fields`, such as
/// `{"budget": "is required"}`, with a message or a list of them per key, as
/// `saveRefusal` reads it on the web. A key with no field in [definitions] is left out: the form
/// has nowhere to put it, so the save's own message still carries it.
Map<String, String> customFieldRefusal(
  Object? body,
  List<CustomFieldDefinition> definitions,
) {
  final errors = body is Map ? body['errors'] : null;
  final raw = errors is Map ? errors['custom_fields'] : null;
  if (raw is! Map) return const {};
  final result = <String, String>{};
  for (final def in definitions.typed) {
    final detail = raw[def.key];
    final text = detail is List ? detail.join(' ') : detail?.toString();
    if (text == null || text.trim().isEmpty) continue;
    result[def.key] = '${def.label} ${text.trim()}';
  }
  return result;
}

/// [errors] less the fields whose value differs between [before] and
/// [after], so a field's message goes once that field is edited and the
/// others stay.
Map<String, String> withoutEditedFields(
  Map<String, String> errors,
  Map<String, dynamic> before,
  Map<String, dynamic> after,
) {
  if (errors.isEmpty) return errors;
  return {
    for (final entry in errors.entries)
      if (before[entry.key] == after[entry.key]) entry.key: entry.value,
  };
}

/// [values] with an explicit `false` for each checkbox they leave unset. An
/// unticked box sends nothing otherwise, and the server reads a required
/// checkbox with no value as missing.
Map<String, dynamic> sendableCustomFields(
  List<CustomFieldDefinition> definitions,
  Map<String, dynamic> values,
) {
  return {
    ...values,
    for (final def in definitions.typed)
      if (def.fieldType == CustomFieldType.checkbox && values[def.key] == null)
        def.key: false,
  };
}

bool _isBlank(Object? value) =>
    value == null || (value is String && value.trim().isEmpty);

/// Whether [key] is a key the server will accept.
///
/// `CustomFieldDefinitionSerializer.validate_key` requires
/// `[a-z][a-z0-9_]*`. Hyphens are the trap: they read as natural in a slug and
/// are refused, so the form says so rather than letting the save fail.
bool isValidCustomFieldKey(String key) =>
    RegExp(r'^[a-z][a-z0-9_]*$').hasMatch(key);

/// A starting key derived from the label, for the create form only.
///
/// Typing a lowercase underscored slug on a phone keyboard is several mode
/// switches, so the field is pre-filled and still editable. It is a default,
/// not a rule: whatever is in the box at submit time is what gets sent, and
/// [isValidCustomFieldKey] is what decides whether it may be.
///
/// Returns `''` when nothing usable survives (a label of only punctuation, or
/// one starting with a digit, which the server's leading-letter rule refuses),
/// leaving the admin to type one.
String suggestCustomFieldKey(String label) {
  final slug = label
      .toLowerCase()
      .replaceAll(RegExp(r'[^a-z0-9]+'), '_')
      .replaceAll(RegExp(r'^_+|_+$'), '');
  if (slug.isEmpty) return '';
  return isValidCustomFieldKey(slug) ? slug : '';
}

/// "Very High" to "very-high", for a NEW dropdown option only.
///
/// An existing option's value is stored on every record that uses it, so a
/// relabel must leave the value untouched. This mirrors `slugifyOptionValue`
/// in `frontend/src/lib/server/v2/custom-fields.ts`, hyphens included: option
/// values are free-form on the server and only the field `key` is slug-checked.
String slugifyOptionValue(String label) => label
    .toLowerCase()
    .trim()
    .replaceAll(RegExp(r'[^a-z0-9]+'), '-')
    .replaceAll(RegExp(r'^-+|-+$'), '');

/// What a custom-field form has to say before it can be submitted, or `null`.
///
/// Extracted from the form so it is testable without driving the widget, and
/// so the create and edit paths cannot drift: both call this.
///
/// [isCreate] decides whether [key] and [targetModel] are checked at all. They
/// are frozen after creation (`CustomFieldDefinitionSerializer.validate`), so
/// the edit form does not offer them and has nothing to validate.
String? validateCustomFieldDraft({
  required bool isCreate,
  required String label,
  required String key,
  required String targetModel,
  required CustomFieldType fieldType,
  required List<CustomFieldOption> options,
  String? formula,
}) {
  if (label.trim().isEmpty) return 'Give the field a label.';
  if (isCreate) {
    if (key.trim().isEmpty) return 'Give the field a key.';
    if (!isValidCustomFieldKey(key.trim())) {
      return 'A key is lowercase letters, numbers and underscores, '
          'starting with a letter. No hyphens or spaces.';
    }
    if (!customFieldTargets.containsKey(targetModel)) {
      return 'Choose the record type this field belongs to.';
    }
  }
  if (formula != null) {
    return formula.trim().isEmpty ? 'Write the formula.' : null;
  }
  if (fieldType == CustomFieldType.dropdown) {
    final rows = options.where((o) => o.label.trim().isNotEmpty).toList();
    if (rows.isEmpty) return 'A dropdown needs at least one option.';
    final seen = <String>{};
    for (final row in rows) {
      final value = row.value.isNotEmpty
          ? row.value
          : slugifyOptionValue(row.label);
      if (value.isEmpty) {
        return 'An option needs at least one letter or number in its name.';
      }
      if (!seen.add(value)) {
        return 'Two options would both be stored as "$value". Rename one.';
      }
    }
  }
  return null;
}

/// The body for `POST /custom-fields/`.
///
/// `org` is set from the JWT server-side and `records_missing_value` is
/// computed, so neither appears here. `is_active` is left off too: the model
/// defaults it to true and a new field is always on.
///
/// `options` rides only on a dropdown. `validate_definition_options` refuses a
/// non-empty options list on any other type, so sending one turns a valid text
/// field into a 400.
///
/// With a [formula] the field is calculated: its type is left off, because the
/// server takes it from the result, and it is never required.
Map<String, dynamic> customFieldCreatePayload({
  required String targetModel,
  required String key,
  required String label,
  required CustomFieldType fieldType,
  required bool isRequired,
  required bool isFilterable,
  required int displayOrder,
  required List<CustomFieldOption> options,
  String? formula,
}) {
  final body = <String, dynamic>{
    'target_model': targetModel,
    'key': key.trim(),
    'label': label.trim(),
    if (formula == null) 'field_type': fieldType.value,
    'formula': ?formula?.trim(),
    'is_required': isRequired && formula == null,
    'is_filterable': isFilterable,
    'display_order': displayOrder,
  };
  if (formula == null && fieldType == CustomFieldType.dropdown) {
    body['options'] = _optionRows(options);
  }
  return body;
}

/// The body for `PUT /custom-fields/<id>/`.
///
/// `key`, `target_model` and `field_type` are absent on purpose.
/// `CustomFieldDefinitionSerializer.validate` refuses a change to any of the
/// three with a 400, and it is right to: values live in each record's
/// `custom_fields` JSON keyed by `key`, so changing the key orphans them,
/// changing the target leaves them on the old entity, and changing the type
/// reinterprets values written under the old one.
Map<String, dynamic> customFieldUpdatePayload({
  required String label,
  required CustomFieldType fieldType,
  required bool isRequired,
  required bool isFilterable,
  required int displayOrder,
  required List<CustomFieldOption> options,
  String? formula,
}) {
  final body = <String, dynamic>{
    'label': label.trim(),
    'formula': ?formula?.trim(),
    'is_required': isRequired && formula == null,
    'is_filterable': isFilterable,
    'display_order': displayOrder,
  };
  if (formula == null && fieldType == CustomFieldType.dropdown) {
    body['options'] = _optionRows(options);
  }
  return body;
}

/// The body for turning a field back on.
///
/// Only `is_active`, and that is the whole point. Reusing the edit payload
/// would send `label` too, and a reactivate control has no label to send: the
/// field would come back with its name blanked. The web learned this the same
/// way, which is why its `activate` action calls `updateCustomField` directly
/// instead of going through its form reader.
Map<String, dynamic> customFieldActivatePayload() => {'is_active': true};

List<Map<String, String>> _optionRows(List<CustomFieldOption> options) {
  final rows = <Map<String, String>>[];
  for (final option in options) {
    final label = option.label.trim();
    if (label.isEmpty) continue;
    final value = option.value.isNotEmpty
        ? option.value
        : slugifyOptionValue(label);
    if (value.isEmpty) continue;
    rows.add({'value': value, 'label': label});
  }
  return rows;
}
