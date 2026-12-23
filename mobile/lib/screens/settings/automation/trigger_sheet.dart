import 'package:flutter/material.dart';

import '../../../core/theme/theme.dart';
import '../../../data/models/automation.dart';
import '../../../services/automation_text.dart';
import 'rule_sheet.dart';
import 'rule_value_field.dart';

/// Edits a rule's trigger. Returns the new trigger, or null when cancelled.
Future<TriggerDraft?> showTriggerSheet(
  BuildContext context, {
  required AutomationCatalogue catalogue,
  required AutomationObject object,
  required TriggerDraft draft,
}) => showRuleSheet<TriggerDraft>(
  context,
  (controller) => _TriggerSheet(
    catalogue: catalogue,
    object: object,
    draft: draft,
    controller: controller,
  ),
);

class _TriggerSheet extends StatefulWidget {
  const _TriggerSheet({
    required this.catalogue,
    required this.object,
    required this.draft,
    required this.controller,
  });

  final AutomationCatalogue catalogue;
  final AutomationObject object;
  final TriggerDraft draft;
  final ScrollController controller;

  @override
  State<_TriggerSheet> createState() => _TriggerSheetState();
}

class _TriggerSheetState extends State<_TriggerSheet> {
  late String _event;
  late String _field;
  late bool _onlyWhen;
  Object? _to;
  late final TextEditingController _label;
  late final TextEditingController _ask;
  late String _who;
  late bool _confirm;
  late bool _asking;

  @override
  void initState() {
    super.initState();
    final d = widget.draft.copy();
    _event = d.event.isEmpty ? 'created' : d.event;
    _field = d.field ?? '';
    _to = d.to;
    _onlyWhen = d.to != null && d.to != '';
    _label = TextEditingController(text: d.label);
    _ask = TextEditingController(text: d.ask ?? '');
    _who = d.who;
    _confirm = d.confirm;
    _asking = d.ask != null;
  }

  @override
  void dispose() {
    _label.dispose();
    _ask.dispose();
    super.dispose();
  }

  void _done() {
    if (_event == 'button') {
      final ask = _ask.text.trim();
      Navigator.of(context).pop(
        TriggerDraft(
          event: _event,
          label: _label.text.trim(),
          who: _who,
          confirm: _confirm,
          ask: _asking ? ask : null,
        ),
      );
      return;
    }
    final watching = _event == 'updated' && _field.isNotEmpty;
    Navigator.of(context).pop(
      TriggerDraft(
        event: _event,
        field: watching ? _field : null,
        to: watching && _onlyWhen ? _to : null,
      ),
    );
  }

  List<Widget> _buttonFields() => [
    const SizedBox(height: 16),
    TextField(
      controller: _label,
      maxLength: 40,
      decoration: const InputDecoration(
        labelText: 'Button label',
        hintText: 'Send for approval',
        border: OutlineInputBorder(),
      ),
    ),
    const SizedBox(height: 8),
    DropdownButtonFormField<String>(
      initialValue: _who,
      isExpanded: true,
      decoration: const InputDecoration(
        labelText: 'Who sees it',
        border: OutlineInputBorder(),
      ),
      items: const [
        DropdownMenuItem(
          value: 'everyone',
          child: Text('Everyone who can edit the record'),
        ),
        DropdownMenuItem(value: 'admins', child: Text('Admins only')),
      ],
      onChanged: (v) => setState(() => _who = v ?? _who),
    ),
    SwitchListTile(
      contentPadding: EdgeInsets.zero,
      title: const Text('Ask to confirm before it runs'),
      value: _confirm,
      onChanged: (v) => setState(() => _confirm = v),
    ),
    SwitchListTile(
      contentPadding: EdgeInsets.zero,
      title: const Text('Ask a question first'),
      value: _asking,
      onChanged: (v) => setState(() => _asking = v),
    ),
    if (_asking)
      TextField(
        controller: _ask,
        maxLength: 120,
        decoration: const InputDecoration(
          labelText: 'Question',
          hintText: 'Reason',
          helperText:
              'An answer is required. Write {answer} in a message, a task '
              'title or a text field to use it.',
          helperMaxLines: 3,
          border: OutlineInputBorder(),
        ),
      ),
    const SizedBox(height: 8),
    Text(
      'The button shows on the record while "Only if" holds. It acts as the '
      'person who taps it, so it cannot change what they cannot.',
      style: AppTypography.bodySmall.copyWith(color: AppColors.textSecondary),
    ),
  ];

  @override
  Widget build(BuildContext context) {
    final fields = withStored([
      for (final f in triggerFields(widget.object))
        RuleOption(value: f.key, label: f.label),
    ], _field);
    final field = fieldOf(widget.object, _field);
    final events = eventOptions(widget.object, widget.draft.event);
    final hint = _onlyWhen ? changeHint(field, _to) : null;
    return RuleSheetFrame(
      title: 'When',
      controller: widget.controller,
      onDone: _done,
      children: [
        Text(
          widget.object.label,
          style: AppTypography.label.copyWith(color: AppColors.textSecondary),
        ),
        const SizedBox(height: 8),
        DropdownButtonFormField<String>(
          initialValue: _event,
          isExpanded: true,
          decoration: const InputDecoration(
            labelText: 'When it runs',
            border: OutlineInputBorder(),
          ),
          items: [
            for (final o in events)
              DropdownMenuItem(
                value: o.value,
                child: Text(o.label, overflow: TextOverflow.ellipsis),
              ),
          ],
          onChanged: (v) => setState(() => _event = v ?? _event),
        ),
        if (_event == 'button') ..._buttonFields(),
        if (_event == 'updated') ...[
          const SizedBox(height: 16),
          DropdownButtonFormField<String>(
            initialValue: _field,
            isExpanded: true,
            decoration: const InputDecoration(
              labelText: 'Field',
              border: OutlineInputBorder(),
            ),
            items: [
              const DropdownMenuItem(value: '', child: Text('Any field')),
              for (final o in fields)
                DropdownMenuItem(
                  value: o.value,
                  child: Text(o.label, overflow: TextOverflow.ellipsis),
                ),
            ],
            onChanged: (v) => setState(() {
              _field = v ?? '';
              _to = null;
            }),
          ),
          if (_field.isNotEmpty) ...[
            const SizedBox(height: 8),
            SwitchListTile(
              contentPadding: EdgeInsets.zero,
              title: const Text('Only when it changes to'),
              value: _onlyWhen,
              onChanged: (v) => setState(() => _onlyWhen = v),
            ),
            if (_onlyWhen && field != null)
              RuleValueField(
                key: ValueKey('to-$_field'),
                field: field,
                kind: valueKind(field, 'eq').name,
                value: _to,
                onChanged: (v) => setState(() => _to = v),
                people: widget.catalogue.people,
              )
            else if (_onlyWhen)
              Text(
                'This field is no longer available. Choose another.',
                style: AppTypography.bodySmall.copyWith(
                  color: AppColors.textSecondary,
                ),
              ),
            if (hint != null) ...[
              const SizedBox(height: 8),
              Text(
                hint,
                style: AppTypography.bodySmall.copyWith(
                  color: AppColors.textSecondary,
                ),
              ),
            ],
          ],
        ],
      ],
    );
  }
}
