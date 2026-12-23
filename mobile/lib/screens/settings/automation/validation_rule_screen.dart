import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';

import '../../../core/theme/theme.dart';
import '../../../data/models/automation.dart';
import '../../../data/models/validation_rule.dart';
import '../../../providers/auth_provider.dart';
import '../../../providers/automation_provider.dart';
import '../../../providers/validation_rules_provider.dart';
import '../../../services/automation_text.dart';
import 'condition_sheet.dart';
import 'validation_rules_screen.dart';

/// Creates a validation rule, or edits the one with [ruleId].
class ValidationRuleScreen extends ConsumerWidget {
  const ValidationRuleScreen({super.key, this.ruleId});

  final String? ruleId;

  @override
  Widget build(BuildContext context, WidgetRef ref) => Scaffold(
    backgroundColor: AppColors.surfaceDim,
    appBar: AppBar(
      title: Text(ruleId == null ? 'New validation rule' : 'Validation rule'),
      backgroundColor: AppColors.surface,
      elevation: 0,
      scrolledUnderElevation: 1,
    ),
    body: _body(ref),
  );

  Widget _body(WidgetRef ref) {
    if (!ref.watch(isOrgAdminProvider)) {
      return const ValidationNotice(
        'Only an organization admin can see validation rules.',
      );
    }
    final id = ruleId;
    final catalogue = ref.watch(automationCatalogueProvider);
    final rules = id == null
        ? const AsyncData(<ValidationRule>[])
        : ref.watch(validationRulesProvider);
    if (catalogue.isLoading || rules.isLoading) {
      return const Center(child: CircularProgressIndicator());
    }
    if (catalogue.hasError || rules.hasError) {
      return ValidationNotice(
        'Could not load the rule',
        onRetry: () {
          ref.invalidate(automationCatalogueProvider);
          ref.invalidate(validationRulesProvider);
        },
      );
    }
    ValidationRule? rule;
    for (final r in rules.requireValue) {
      if (r.id == id) rule = r;
    }
    if (id != null && rule == null) {
      return const ValidationNotice(
        'That rule does not exist, or you do not have access to it.',
      );
    }
    return _Editor(catalogue: catalogue.requireValue, rule: rule);
  }
}

class _Editor extends ConsumerStatefulWidget {
  const _Editor({required this.catalogue, required this.rule});

  final AutomationCatalogue catalogue;
  final ValidationRule? rule;

  @override
  ConsumerState<_Editor> createState() => _EditorState();
}

class _EditorState extends ConsumerState<_Editor> {
  late final _name = TextEditingController(text: widget.rule?.name);
  late final _message = TextEditingController(text: widget.rule?.message);
  late final _objects = validationObjects(widget.catalogue);
  late String _objectKey =
      widget.rule?.objectKey ?? _objects.firstOrNull?.key ?? '';
  late String _match = widget.rule?.match ?? 'all';
  late String _field = widget.rule?.field ?? '';
  late bool _active = widget.rule?.isActive ?? true;
  late final List<ConditionDraft> _conditions = [
    for (final c in widget.rule?.conditions ?? const <ConditionDraft>[])
      c.copy(),
  ];
  RuleErrors _errors = RuleErrors();
  bool _busy = false;

  AutomationObject? get _object =>
      _objects.where((o) => o.key == _objectKey).firstOrNull;

  @override
  void dispose() {
    _name.dispose();
    _message.dispose();
    super.dispose();
  }

  Future<void> _editCondition(AutomationObject object, [int? index]) async {
    final next = await showConditionSheet(
      context,
      catalogue: widget.catalogue,
      object: object,
      event: '',
      draft: index == null ? null : _conditions[index],
    );
    if (next == null || !mounted) return;
    setState(() {
      if (index == null) {
        _conditions.add(next);
      } else {
        _conditions[index] = next;
      }
      _errors.rows.removeWhere(
        (k, _) => k == 'conditions' || k == 'conditions.$index',
      );
    });
  }

  Future<void> _save() async {
    setState(() => _busy = true);
    final errors = await ref.read(validationRulesApiProvider).save(
      widget.rule?.id,
      {
        'name': _name.text.trim(),
        if (widget.rule == null) 'object_key': _objectKey,
        'match': _match,
        'conditions': [
          for (final c in _conditions)
            {'field': c.field, 'op': c.op, 'value': c.value},
        ],
        'message': _message.text.trim(),
        'field': _field,
        'is_active': _active,
      },
    );
    if (!mounted) return;
    setState(() {
      _busy = false;
      _errors = errors ?? RuleErrors();
    });
    if (errors == null) _leave();
  }

  Future<void> _delete(String id) async {
    final sure = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Delete this rule?'),
        content: const Text('Records can be saved without it from then on.'),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx, false),
            child: const Text('Keep it'),
          ),
          TextButton(
            style: TextButton.styleFrom(foregroundColor: AppColors.danger600),
            onPressed: () => Navigator.pop(ctx, true),
            child: const Text('Delete permanently'),
          ),
        ],
      ),
    );
    if (sure != true || !mounted) return;
    setState(() => _busy = true);
    final error = await ref.read(validationRulesApiProvider).delete(id);
    if (!mounted) return;
    setState(() {
      _busy = false;
      _errors = RuleErrors(general: error);
    });
    if (error == null) _leave();
  }

  void _leave() {
    ref.invalidate(validationRulesProvider);
    context.pop();
  }

  @override
  Widget build(BuildContext context) {
    final object = _object;
    final rule = widget.rule;
    final fields = object?.fields ?? const <RuleField>[];
    final goneField = _field.isNotEmpty && fieldOf(object, _field) == null;
    return ListView(
      padding: const EdgeInsets.fromLTRB(16, 16, 16, 48),
      children: [
        if (rule != null && rule.isActive && rule.problem != null) ...[
          _error('This rule is skipped until it is fixed: ${rule.problem}'),
          const SizedBox(height: 12),
        ],
        TextField(
          controller: _name,
          maxLength: 120,
          decoration: InputDecoration(
            labelText: 'Name',
            errorText: _errors.rows['name'],
            errorMaxLines: 3,
          ),
        ),
        const SizedBox(height: 8),
        if (rule == null)
          DropdownButtonFormField<String>(
            initialValue: object?.key,
            isExpanded: true,
            decoration: const InputDecoration(labelText: 'Record type'),
            items: [
              for (final o in _objects)
                DropdownMenuItem(value: o.key, child: Text(o.label)),
            ],
            // Another record type has other fields, so the rest starts over.
            onChanged: (key) => setState(() {
              _objectKey = key ?? _objectKey;
              _conditions.clear();
              _field = '';
              _errors = RuleErrors();
            }),
          )
        else
          Text(
            'Record type: ${object?.label ?? _objectKey}',
            style: AppTypography.body,
          ),
        const SizedBox(height: 20),
        Text('Do not save when', style: AppTypography.h3),
        const SizedBox(height: 8),
        SegmentedButton<String>(
          showSelectedIcon: false,
          segments: const [
            ButtonSegment(value: 'all', label: Text('All of these')),
            ButtonSegment(value: 'any', label: Text('Any of these')),
          ],
          selected: {_match},
          onSelectionChanged: (s) => setState(() => _match = s.first),
        ),
        for (final (i, c) in _conditions.indexed) ...[
          const SizedBox(height: 8),
          Material(
            color: AppColors.surface,
            shape: RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(8),
              side: BorderSide(color: AppColors.border),
            ),
            clipBehavior: Clip.antiAlias,
            child: ListTile(
              title: Text(
                conditionSentence(c, object, widget.catalogue),
                style: AppTypography.body,
              ),
              onTap: object == null ? null : () => _editCondition(object, i),
              trailing: IconButton(
                tooltip: 'Remove condition ${i + 1}',
                icon: const Icon(LucideIcons.x, size: 18),
                constraints: const BoxConstraints(minWidth: 44, minHeight: 44),
                onPressed: () => setState(() {
                  _conditions.removeAt(i);
                  _errors.rows.removeWhere((k, _) => k.startsWith('condition'));
                }),
              ),
            ),
          ),
          if (_errors.rows['conditions.$i'] case final message?)
            _error(message),
        ],
        Align(
          alignment: Alignment.centerLeft,
          child: TextButton.icon(
            style: TextButton.styleFrom(minimumSize: const Size(44, 44)),
            onPressed:
                object == null ||
                    _conditions.length >= widget.catalogue.maxConditions
                ? null
                : () => _editCondition(object),
            icon: const Icon(LucideIcons.plus, size: 16),
            label: const Text('Add condition'),
          ),
        ),
        if (_errors.rows['conditions'] case final message?) _error(message),
        Text(
          'Describe the record you do not want. To make a phone number '
          'required, choose Phone, is empty.',
          style: AppTypography.caption.copyWith(color: AppColors.textSecondary),
        ),
        const SizedBox(height: 20),
        Text('Then say', style: AppTypography.h3),
        const SizedBox(height: 8),
        TextField(
          controller: _message,
          maxLength: 200,
          maxLines: null,
          decoration: InputDecoration(
            labelText: 'Message',
            errorText: _errors.rows['message'],
            errorMaxLines: 3,
          ),
        ),
        const SizedBox(height: 8),
        DropdownButtonFormField<String>(
          key: ValueKey('field-$_objectKey'),
          initialValue: _field,
          isExpanded: true,
          decoration: InputDecoration(
            labelText: 'Field it is about',
            errorText: _errors.rows['field'],
          ),
          items: [
            const DropdownMenuItem(value: '', child: Text('The whole record')),
            if (goneField)
              DropdownMenuItem(
                value: _field,
                child: const Text('A field that is no longer available'),
              ),
            for (final f in fields)
              DropdownMenuItem(
                value: f.key,
                child: Text(f.label, overflow: TextOverflow.ellipsis),
              ),
          ],
          onChanged: (key) => setState(() => _field = key ?? ''),
        ),
        const SizedBox(height: 8),
        SwitchListTile(
          contentPadding: EdgeInsets.zero,
          title: Text(
            'Check this rule on every save',
            style: AppTypography.body,
          ),
          value: _active,
          onChanged: (on) => setState(() => _active = on),
        ),
        if (_errors.general case final message?) _error(message),
        const SizedBox(height: 12),
        FilledButton(
          style: FilledButton.styleFrom(minimumSize: const Size(44, 48)),
          onPressed: _busy ? null : _save,
          child: const Text('Save'),
        ),
        if (rule != null) ...[
          const SizedBox(height: 12),
          TextButton(
            style: TextButton.styleFrom(
              foregroundColor: AppColors.danger600,
              minimumSize: const Size(44, 44),
            ),
            onPressed: _busy ? null : () => _delete(rule.id),
            child: const Text('Delete rule'),
          ),
        ],
      ],
    );
  }

  Widget _error(String message) => Padding(
    padding: const EdgeInsets.symmetric(vertical: 4),
    child: Text(
      message,
      style: AppTypography.caption.copyWith(color: AppColors.danger600),
    ),
  );
}
