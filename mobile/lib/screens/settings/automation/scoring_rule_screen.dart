import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';

import '../../../core/theme/theme.dart';
import '../../../data/models/automation.dart';
import '../../../data/models/scoring_rule.dart';
import '../../../providers/auth_provider.dart';
import '../../../providers/automation_provider.dart';
import '../../../providers/lead_board_provider.dart';
import '../../../providers/leads_provider.dart';
import '../../../providers/scoring_rules_provider.dart';
import '../../../services/automation_text.dart';
import 'condition_sheet.dart';
import 'validation_rules_screen.dart' show ValidationNotice;

/// Creates a scoring rule, or edits the one with [ruleId].
class ScoringRuleScreen extends ConsumerWidget {
  const ScoringRuleScreen({super.key, this.ruleId});

  final String? ruleId;

  @override
  Widget build(BuildContext context, WidgetRef ref) => Scaffold(
    backgroundColor: AppColors.surfaceDim,
    appBar: AppBar(
      title: Text(ruleId == null ? 'New scoring rule' : 'Scoring rule'),
      backgroundColor: AppColors.surface,
      elevation: 0,
      scrolledUnderElevation: 1,
    ),
    body: _body(ref),
  );

  Widget _body(WidgetRef ref) {
    if (!ref.watch(isOrgAdminProvider)) {
      return const ValidationNotice(
        'Only an organization admin can see lead scoring.',
      );
    }
    final id = ruleId;
    final catalogue = ref.watch(automationCatalogueProvider);
    final rules = ref.watch(scoringRulesProvider);
    if (catalogue.isLoading || rules.isLoading) {
      return const Center(child: CircularProgressIndicator());
    }
    if (catalogue.hasError || rules.hasError) {
      return ValidationNotice(
        'Could not load the rule',
        onRetry: () {
          ref.invalidate(automationCatalogueProvider);
          ref.invalidate(scoringRulesProvider);
        },
      );
    }
    ScoringRule? rule;
    for (final r in rules.requireValue.rules) {
      if (r.id == id) rule = r;
    }
    if (id != null && rule == null) {
      return const ValidationNotice(
        'That rule does not exist, or you do not have access to it.',
      );
    }
    return _Editor(
      catalogue: catalogue.requireValue,
      object: rules.requireValue.lead,
      rule: rule,
    );
  }
}

class _Editor extends ConsumerStatefulWidget {
  const _Editor({
    required this.catalogue,
    required this.object,
    required this.rule,
  });

  final AutomationCatalogue catalogue;
  final AutomationObject object;
  final ScoringRule? rule;

  @override
  ConsumerState<_Editor> createState() => _EditorState();
}

class _EditorState extends ConsumerState<_Editor> {
  late final _name = TextEditingController(text: widget.rule?.name);
  late final _points = TextEditingController(
    text: '${widget.rule?.points ?? 10}',
  );
  late String _match = widget.rule?.match ?? 'all';
  late bool _active = widget.rule?.isActive ?? true;
  late final List<ConditionDraft> _conditions = [
    for (final c in widget.rule?.conditions ?? const <ConditionDraft>[])
      c.copy(),
  ];
  RuleErrors _errors = RuleErrors();
  bool _busy = false;

  @override
  void dispose() {
    _name.dispose();
    _points.dispose();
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
    final errors = await ref.read(scoringRulesApiProvider).save(
      widget.rule?.id,
      {
        'name': _name.text.trim(),
        'match': _match,
        'conditions': [
          for (final c in _conditions)
            {'field': c.field, 'op': c.op, 'value': c.value},
        ],
        'points': int.tryParse(_points.text.trim()),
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
        content: const Text('Leads lose these points straight away.'),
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
    final error = await ref.read(scoringRulesApiProvider).delete(id);
    if (!mounted) return;
    setState(() {
      _busy = false;
      _errors = RuleErrors(general: error);
    });
    if (error == null) _leave();
  }

  void _leave() {
    ref.invalidate(scoringRulesProvider);
    // Leads already loaded carry the old scores. Refreshed, not invalidated,
    // so the filters on screen keep applying.
    if (ref.read(leadsProvider.exists)) {
      unawaited(ref.read(leadsProvider.notifier).refresh());
    }
    if (ref.read(leadBoardProvider.exists)) {
      unawaited(ref.read(leadBoardProvider.notifier).refresh());
    }
    context.pop();
  }

  @override
  Widget build(BuildContext context) {
    final object = widget.object;
    final rule = widget.rule;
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
            helperText: 'Everyone who opens a lead sees this.',
            errorText: _errors.rows['name'],
            errorMaxLines: 3,
          ),
        ),
        const SizedBox(height: 8),
        Text('For leads where', style: AppTypography.h3),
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
              onTap: () => _editCondition(object, i),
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
            onPressed: _conditions.length >= widget.catalogue.maxConditions
                ? null
                : () => _editCondition(object),
            icon: const Icon(LucideIcons.plus, size: 16),
            label: const Text('Add condition'),
          ),
        ),
        if (_errors.rows['conditions'] case final message?) _error(message),
        const SizedBox(height: 12),
        TextField(
          controller: _points,
          keyboardType: const TextInputType.numberWithOptions(signed: true),
          decoration: InputDecoration(
            labelText: 'Points',
            helperText: 'From -100 to 100. Below 0 takes points away.',
            errorText: _errors.rows['points'],
            errorMaxLines: 3,
          ),
        ),
        const SizedBox(height: 8),
        SwitchListTile(
          contentPadding: EdgeInsets.zero,
          title: Text('Count this rule', style: AppTypography.body),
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
