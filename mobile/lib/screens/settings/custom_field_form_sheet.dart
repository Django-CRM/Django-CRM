import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/theme/theme.dart';
import '../../data/models/custom_field_definition.dart';
import '../../providers/org_modules_provider.dart';
import '../../providers/settings_provider.dart';
import 'options_editor.dart';

/// Add or edit a custom field definition.
///
/// [onSave] sends the request body and answers what the server refused, or
/// null. A refusal is shown in the sheet, which stays open with what was typed;
/// true comes back once saved. The body is a payload rather than a
/// `CustomFieldDefinition` because create and edit send genuinely different
/// ones: the edit body must not carry `key`, `target_model` or `field_type`,
/// and a model instance cannot express that absence. See
/// [customFieldCreatePayload] and [customFieldUpdatePayload].
///
/// Every rule checked here is also checked by
/// `CustomFieldDefinitionSerializer`. This is a courtesy so a hyphen in the key
/// is caught before a round trip, not a guard: the server's 400 still arrives
/// and is shown when it disagrees.
Future<bool?> showCustomFieldFormSheet(
  BuildContext context,
  CustomFieldDefinition? existing, {
  required Future<String?> Function(Map<String, dynamic> body) onSave,
}) {
  return showModalBottomSheet<bool>(
    context: context,
    isScrollControlled: true,
    useSafeArea: true,
    builder: (context) =>
        _CustomFieldFormSheet(existing: existing, onSave: onSave),
  );
}

class _CustomFieldFormSheet extends ConsumerStatefulWidget {
  const _CustomFieldFormSheet({this.existing, required this.onSave});

  final CustomFieldDefinition? existing;
  final Future<String?> Function(Map<String, dynamic> body) onSave;

  @override
  ConsumerState<_CustomFieldFormSheet> createState() =>
      _CustomFieldFormSheetState();
}

class _CustomFieldFormSheetState extends ConsumerState<_CustomFieldFormSheet> {
  late final TextEditingController _label;
  late final TextEditingController _key;
  late final TextEditingController _order;
  late String _targetModel;
  late CustomFieldType _fieldType;

  /// Worked out from [_formula] rather than typed in. Its type is the
  /// server's to say, so [_fieldType] is ignored while this is on.
  late bool _calculated;
  late final TextEditingController _formula;
  bool _saving = false;
  late bool _isRequired;
  late bool _isFilterable;

  /// Option rows for a dropdown. An existing row keeps its stored `value`
  /// untouched, because every record already holding that option refers to it;
  /// a row added here has an empty value and gets one slugified from its label
  /// at submit time.
  late List<OptionDraft> _options;

  /// True once the admin edits the key by hand, after which the label stops
  /// writing into it. Without this, correcting the label would silently
  /// overwrite a key they had deliberately chosen.
  bool _keyTouched = false;

  String? _error;

  bool get _isCreate => widget.existing == null;

  /// Build watches, so a flip redraws the sheet; a tap only reads.
  bool _targetOn(String target, {bool watch = true}) {
    final module = customFieldTargets.containsKey(target)
        ? customFieldTargetModules[target]
        : null;
    if (module == null) return true;
    return watch
        ? ref.watch(moduleOnProvider(module))
        : ref.read(moduleOnProvider(module));
  }

  /// The chosen target while its module is on, else the first one that is,
  /// as the web forms dialog does when a module goes off under it. An
  /// existing field keeps its own target, which cannot change.
  String _target({bool watch = true}) {
    if (!_isCreate || _targetOn(_targetModel, watch: watch)) {
      return _targetModel;
    }
    return customFieldTargets.keys.firstWhere(
      (t) => _targetOn(t, watch: watch),
      orElse: () => _targetModel,
    );
  }

  @override
  void initState() {
    super.initState();
    final f = widget.existing;
    _label = TextEditingController(text: f?.label ?? '');
    _key = TextEditingController(text: f?.key ?? '');
    _order = TextEditingController(text: '${f?.displayOrder ?? 0}');
    _targetModel = f?.targetModel ?? customFieldTargets.keys.first;
    _fieldType = f?.fieldType ?? CustomFieldType.text;
    _calculated = f != null && f.formula.isNotEmpty;
    _formula = TextEditingController(text: f?.formula ?? '');
    _isRequired = f?.isRequired ?? false;
    _isFilterable = f?.isFilterable ?? false;
    _options = [
      for (final o in f?.options ?? const <CustomFieldOption>[])
        OptionDraft(value: o.value, label: o.label),
    ];
  }

  @override
  void dispose() {
    _label.dispose();
    _key.dispose();
    _order.dispose();
    _formula.dispose();
    for (final option in _options) {
      option.controller.dispose();
    }
    super.dispose();
  }

  void _onLabelChanged(String value) {
    if (!_isCreate || _keyTouched) return;
    final suggestion = suggestCustomFieldKey(value);
    if (suggestion == _key.text) return;
    _key.value = TextEditingValue(
      text: suggestion,
      selection: TextSelection.collapsed(offset: suggestion.length),
    );
  }

  void _addOption() {
    setState(() => _options.add(OptionDraft(value: '', label: '')));
  }

  void _removeOption(int index) {
    setState(() => _options.removeAt(index).controller.dispose());
  }

  Future<void> _addField() async {
    final key = await showModalBottomSheet<String>(
      context: context,
      isScrollControlled: true,
      useSafeArea: true,
      builder: (_) => _FormulaFieldPicker(target: _target(watch: false)),
    );
    if (key == null || !mounted) return;
    final text = _formula.text;
    final at = _formula.selection.isValid
        ? _formula.selection
        : TextSelection.collapsed(offset: text.length);
    final inserted = '{$key}';
    _formula.value = TextEditingValue(
      text: text.replaceRange(at.start, at.end, inserted),
      selection: TextSelection.collapsed(offset: at.start + inserted.length),
    );
  }

  Future<void> _submit() async {
    final formula = _calculated ? _formula.text : null;
    final options = [
      for (final o in _options)
        CustomFieldOption(value: o.value, label: o.controller.text),
    ];
    final problem = validateCustomFieldDraft(
      isCreate: _isCreate,
      label: _label.text,
      key: _key.text,
      targetModel: _target(watch: false),
      fieldType: _fieldType,
      options: options,
      formula: formula,
    );
    if (problem != null) {
      setState(() => _error = problem);
      return;
    }

    final displayOrder = int.tryParse(_order.text.trim()) ?? 0;
    setState(() {
      _saving = true;
      _error = null;
    });
    final refused = await widget.onSave(
      _isCreate
          ? customFieldCreatePayload(
              targetModel: _target(watch: false),
              key: _key.text,
              label: _label.text,
              fieldType: _fieldType,
              isRequired: _isRequired,
              isFilterable: _isFilterable,
              displayOrder: displayOrder,
              options: options,
              formula: formula,
            )
          : customFieldUpdatePayload(
              label: _label.text,
              fieldType: _fieldType,
              isRequired: _isRequired,
              isFilterable: _isFilterable,
              displayOrder: displayOrder,
              options: options,
              formula: formula,
            ),
    );
    if (!mounted) return;
    if (refused == null) {
      Navigator.of(context).pop(true);
      return;
    }
    setState(() {
      _saving = false;
      _error = refused;
    });
  }

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: EdgeInsets.only(
        left: 16,
        right: 16,
        top: 16,
        bottom: MediaQuery.of(context).viewInsets.bottom + 16,
      ),
      child: SingleChildScrollView(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              _isCreate ? 'New custom field' : 'Edit ${widget.existing!.label}',
              style: AppTypography.h3.copyWith(fontWeight: FontWeight.w600),
            ),
            const SizedBox(height: 16),
            TextField(
              controller: _label,
              onChanged: _onLabelChanged,
              textCapitalization: TextCapitalization.sentences,
              maxLength: 128,
              decoration: const InputDecoration(
                labelText: 'Label',
                helperText: 'What the field is called on the record',
                border: OutlineInputBorder(),
                counterText: '',
              ),
            ),
            const SizedBox(height: 12),
            if (_isCreate)
              TextField(
                controller: _key,
                onChanged: (_) => _keyTouched = true,
                maxLength: 64,
                inputFormatters: [
                  FilteringTextInputFormatter.allow(RegExp(r'[a-z0-9_]')),
                ],
                decoration: const InputDecoration(
                  labelText: 'Key',
                  helperText:
                      'Lowercase letters, numbers and underscores. '
                      'Cannot be changed later.',
                  helperMaxLines: 2,
                  border: OutlineInputBorder(),
                  counterText: '',
                ),
              )
            else
              _Frozen(
                label: 'Key',
                value: widget.existing!.key,
                note:
                    'Fixed after creation. Every value already stored is filed '
                    'under this key, and changing it would leave them behind.',
              ),
            const SizedBox(height: 12),
            if (_isCreate)
              DropdownButtonFormField<String>(
                initialValue: _target(),
                isExpanded: true,
                decoration: const InputDecoration(
                  labelText: 'On record type',
                  border: OutlineInputBorder(),
                ),
                items: [
                  for (final entry in customFieldTargets.entries)
                    if (_targetOn(entry.key))
                      DropdownMenuItem(
                        value: entry.key,
                        child: Text(entry.value),
                      ),
                ],
                onChanged: (v) =>
                    setState(() => _targetModel = v ?? _targetModel),
              )
            else
              _Frozen(
                label: 'On record type',
                value: customFieldTargetLabel(widget.existing!.targetModel),
                note: 'Fixed after creation.',
              ),
            const SizedBox(height: 12),
            if (_isCreate)
              DropdownButtonFormField<CustomFieldType?>(
                initialValue: _calculated ? null : _fieldType,
                isExpanded: true,
                decoration: const InputDecoration(
                  labelText: 'Type',
                  border: OutlineInputBorder(),
                ),
                items: [
                  for (final type in CustomFieldType.values)
                    DropdownMenuItem(value: type, child: Text(type.label)),
                  const DropdownMenuItem(child: Text('Calculated (formula)')),
                ],
                onChanged: (v) => setState(() {
                  _calculated = v == null;
                  _fieldType = v ?? CustomFieldType.text;
                }),
              )
            else
              _Frozen(
                label: 'Type',
                value: widget.existing!.typeLabel,
                note:
                    'Fixed after creation. Values already stored were written '
                    'as this type and a new one would reinterpret them.',
              ),
            if (_calculated) ...[
              const SizedBox(height: 12),
              TextField(
                controller: _formula,
                minLines: 2,
                maxLines: 6,
                maxLength: 1000,
                autocorrect: false,
                enableSuggestions: false,
                smartQuotesType: SmartQuotesType.disabled,
                smartDashesType: SmartDashesType.disabled,
                style: const TextStyle(fontFamily: 'monospace'),
                decoration: const InputDecoration(
                  labelText: 'Formula',
                  hintText: '{amount} * {probability} / 100',
                  helperText:
                      'Worked out every time a record is saved. Use + - * / '
                      'and brackets, & to join text, and IF, AND, OR, NOT, '
                      'ISBLANK, ROUND, ABS, MIN and MAX. One date minus '
                      'another gives days. Text goes in double quotes.',
                  helperMaxLines: 6,
                  border: OutlineInputBorder(),
                  counterText: '',
                ),
              ),
              const SizedBox(height: 8),
              SizedBox(
                height: 44,
                child: OutlinedButton(
                  onPressed: _addField,
                  child: const Text('Add a field'),
                ),
              ),
            ] else if (_fieldType == CustomFieldType.dropdown) ...[
              const SizedBox(height: 16),
              OptionsEditor(
                options: _options,
                onAdd: _addOption,
                onRemove: _removeOption,
              ),
            ],
            const SizedBox(height: 12),
            TextField(
              controller: _order,
              keyboardType: TextInputType.number,
              inputFormatters: [FilteringTextInputFormatter.digitsOnly],
              decoration: const InputDecoration(
                labelText: 'Position',
                helperText: 'Lower numbers come first on the record',
                border: OutlineInputBorder(),
              ),
            ),
            const SizedBox(height: 4),
            // Material, not a bare Container: a SwitchListTile inside a
            // ColoredBox asserts in debug because its ink splash would be
            // painted over and never seen.
            Material(
              color: Colors.transparent,
              child: Column(
                children: [
                  if (!_calculated)
                    SwitchListTile(
                      contentPadding: EdgeInsets.zero,
                      value: _isRequired,
                      onChanged: (v) => setState(() => _isRequired = v),
                      title: const Text('Required'),
                      subtitle: const Text(
                        'Binds new saves only. Records saved before this keep '
                        'their gap.',
                      ),
                    ),
                  SwitchListTile(
                    contentPadding: EdgeInsets.zero,
                    value: _isFilterable,
                    onChanged: (v) => setState(() => _isFilterable = v),
                    title: const Text('Offer as a filter'),
                  ),
                ],
              ),
            ),
            if (_error != null) ...[
              const SizedBox(height: 8),
              Text(
                _error!,
                style: AppTypography.caption.copyWith(
                  color: AppColors.danger600,
                ),
              ),
            ],
            const SizedBox(height: 16),
            Row(
              children: [
                Expanded(
                  child: SizedBox(
                    height: 48,
                    child: OutlinedButton(
                      onPressed: () => Navigator.of(context).pop(),
                      child: const Text('Cancel'),
                    ),
                  ),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: SizedBox(
                    height: 48,
                    child: FilledButton(
                      onPressed: _saving ? null : _submit,
                      child: Text(_isCreate ? 'Add field' : 'Save field'),
                    ),
                  ),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}

/// The fields a formula on [target] may read. Answers the chosen one's key.
class _FormulaFieldPicker extends ConsumerWidget {
  const _FormulaFieldPicker({required this.target});

  final String target;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final fields = ref.watch(formulaFieldsProvider);
    return SafeArea(
      child: ConstrainedBox(
        constraints: BoxConstraints(
          maxHeight: MediaQuery.sizeOf(context).height * 0.7,
        ),
        child: fields.when(
          loading: () => const Padding(
            padding: EdgeInsets.all(32),
            child: Center(heightFactor: 1, child: CircularProgressIndicator()),
          ),
          error: (_, _) => Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                const Text('The fields could not be loaded.'),
                TextButton(
                  onPressed: () => ref.invalidate(formulaFieldsProvider),
                  child: const Text('Try again'),
                ),
              ],
            ),
          ),
          data: (all) => ListView(
            shrinkWrap: true,
            children: [
              for (final f in all)
                if (f.targetModel == target)
                  ListTile(
                    title: Text(f.label ?? ''),
                    subtitle: Text(
                      [
                        '{${f.key}}, ${f.type}',
                        if (f.values?.isNotEmpty ?? false)
                          'Values: ${f.values!.map((v) => '"$v"').join(', ')}',
                      ].join('\n'),
                    ),
                    onTap: () => Navigator.of(context).pop(f.key),
                  ),
            ],
          ),
        ),
      ),
    );
  }
}

/// A value the server will not let change after creation, shown as text with
/// the reason. Offering the input and letting the save fail would teach the
/// rule the expensive way.
class _Frozen extends StatelessWidget {
  const _Frozen({required this.label, required this.value, required this.note});

  final String label;
  final String value;
  final String note;

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          label,
          style: AppTypography.caption.copyWith(color: AppColors.textSecondary),
        ),
        const SizedBox(height: 2),
        Text(value, style: AppTypography.body),
        const SizedBox(height: 2),
        Text(
          note,
          style: AppTypography.caption.copyWith(color: AppColors.textTertiary),
        ),
      ],
    );
  }
}
