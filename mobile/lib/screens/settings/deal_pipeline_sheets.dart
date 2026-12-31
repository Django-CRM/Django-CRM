import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../../core/theme/theme.dart';
import '../../data/models/deal_pipeline.dart';

/// Create or rename a deal pipeline. Returns the trimmed name, or null if
/// dismissed. A new pipeline starts with the six default stages, which the
/// server seeds.
Future<String?> showDealPipelineNameSheet(
  BuildContext context, {
  DealPipeline? existing,
}) {
  return showModalBottomSheet<String>(
    context: context,
    isScrollControlled: true,
    useSafeArea: true,
    builder: (context) => _DealPipelineNameSheet(existing: existing),
  );
}

/// Add or edit a stage of a deal pipeline. Returns the request body, or null
/// if dismissed. The stage's code is not editable: the server derives it once
/// and every deal in the stage stores it.
Future<Map<String, dynamic>?> showDealStageSheet(
  BuildContext context, {
  DealPipelineStage? existing,
}) {
  return showModalBottomSheet<Map<String, dynamic>>(
    context: context,
    isScrollControlled: true,
    useSafeArea: true,
    builder: (context) => _DealStageSheet(existing: existing),
  );
}

class _DealPipelineNameSheet extends StatefulWidget {
  const _DealPipelineNameSheet({this.existing});

  final DealPipeline? existing;

  @override
  State<_DealPipelineNameSheet> createState() => _DealPipelineNameSheetState();
}

class _DealPipelineNameSheetState extends State<_DealPipelineNameSheet> {
  late final TextEditingController _name = TextEditingController(
    text: widget.existing?.name ?? '',
  );
  String? _error;

  bool get _isCreate => widget.existing == null;

  @override
  void dispose() {
    _name.dispose();
    super.dispose();
  }

  void _submit() {
    final problem = dealPipelineNameProblem(_name.text);
    if (problem != null) {
      setState(() => _error = problem);
      return;
    }
    Navigator.of(context).pop(_name.text.trim());
  }

  @override
  Widget build(BuildContext context) {
    return _SheetFrame(
      title: _isCreate ? 'New pipeline' : 'Rename pipeline',
      error: _error,
      submitLabel: _isCreate ? 'Create' : 'Save',
      onSubmit: _submit,
      children: [
        TextField(
          controller: _name,
          autofocus: true,
          maxLength: dealPipelineNameMax,
          textCapitalization: TextCapitalization.sentences,
          decoration: const InputDecoration(
            labelText: 'Name',
            border: OutlineInputBorder(),
            counterText: '',
          ),
        ),
        if (_isCreate) ...[
          const SizedBox(height: 8),
          Text(
            'It starts with the default stages, from Prospecting to Closed '
            'Won and Closed Lost. You can rename or remove any of them.',
            style: AppTypography.caption.copyWith(
              color: AppColors.textSecondary,
            ),
          ),
        ],
      ],
    );
  }
}

class _DealStageSheet extends StatefulWidget {
  const _DealStageSheet({this.existing});

  final DealPipelineStage? existing;

  @override
  State<_DealStageSheet> createState() => _DealStageSheetState();
}

class _DealStageSheetState extends State<_DealStageSheet> {
  late final TextEditingController _label = TextEditingController(
    text: widget.existing?.label ?? '',
  );
  late final TextEditingController _expected = TextEditingController(
    text: widget.existing?.expectedDays?.toString() ?? '',
  );
  late final TextEditingController _warning = TextEditingController(
    text: widget.existing?.warningDays?.toString() ?? '',
  );
  late String _kind = widget.existing?.kind ?? dealStageOpen;
  late final List<({String id, TextEditingController label})> _steps = [
    for (final step in widget.existing?.steps ?? const <DealStageStep>[])
      (id: step.id, label: TextEditingController(text: step.label)),
  ];
  String? _error;

  List<DealStageStep> get _stepValues => [
    for (final step in _steps) (id: step.id, label: step.label.text),
  ];

  bool get _isCreate => widget.existing == null;

  @override
  void dispose() {
    _label.dispose();
    _expected.dispose();
    _warning.dispose();
    for (final step in _steps) {
      step.label.dispose();
    }
    super.dispose();
  }

  void _submit() {
    final problem = dealStageDraftProblem(
      label: _label.text,
      kind: _kind,
      expectedDays: _expected.text,
      warningDays: _warning.text,
      steps: _stepValues,
    );
    if (problem != null) {
      setState(() => _error = problem);
      return;
    }
    Navigator.of(context).pop(
      dealStagePayload(
        label: _label.text,
        kind: _kind,
        expectedDays: _expected.text,
        warningDays: _warning.text,
        steps: _stepValues,
      ),
    );
  }

  void _moveStep(int from, int to) =>
      setState(() => _steps.insert(to, _steps.removeAt(from)));

  void _removeStep(int index) {
    final removed = _steps[index];
    setState(() => _steps.removeAt(index));
    // Its field is still on screen until the next frame.
    WidgetsBinding.instance.addPostFrameCallback(
      (_) => removed.label.dispose(),
    );
  }

  List<Widget> _stepFields() => [
    const SizedBox(height: 16),
    Text(
      'Steps to finish before moving on',
      style: AppTypography.body.copyWith(fontWeight: FontWeight.w600),
    ),
    const SizedBox(height: 4),
    Text(
      'People tick these off on the deal. It cannot move to a later stage or '
      'be won until they are all done. It can always go back or be lost.',
      style: AppTypography.caption.copyWith(color: AppColors.textSecondary),
    ),
    for (final (i, step) in _steps.indexed)
      Padding(
        key: ObjectKey(step.label),
        padding: const EdgeInsets.only(top: 8),
        child: Row(
          children: [
            Expanded(
              child: TextField(
                controller: step.label,
                autofocus: step.id.isEmpty,
                maxLength: dealStageStepMax,
                textCapitalization: TextCapitalization.sentences,
                decoration: InputDecoration(
                  labelText: 'Step ${i + 1}',
                  border: const OutlineInputBorder(),
                  counterText: '',
                ),
              ),
            ),
            PopupMenuButton<VoidCallback>(
              tooltip: 'Change step ${i + 1}',
              onSelected: (act) => act(),
              itemBuilder: (context) => [
                if (i > 0)
                  PopupMenuItem(
                    value: () => _moveStep(i, i - 1),
                    child: const Text('Move up'),
                  ),
                if (i < _steps.length - 1)
                  PopupMenuItem(
                    value: () => _moveStep(i, i + 1),
                    child: const Text('Move down'),
                  ),
                PopupMenuItem(
                  value: () => _removeStep(i),
                  child: const Text('Remove'),
                ),
              ],
            ),
          ],
        ),
      ),
    if (_steps.length < dealStageStepsMax)
      TextButton.icon(
        onPressed: () => setState(
          () => _steps.add((id: '', label: TextEditingController())),
        ),
        icon: const Icon(Icons.add, size: 18),
        label: const Text('Add step'),
      ),
  ];

  InputDecoration _days(String label, String helper) => InputDecoration(
    labelText: label,
    helperText: helper,
    helperMaxLines: 3,
    border: const OutlineInputBorder(),
  );

  @override
  Widget build(BuildContext context) {
    return _SheetFrame(
      title: _isCreate ? 'New stage' : 'Edit stage',
      error: _error,
      submitLabel: _isCreate ? 'Add stage' : 'Save',
      onSubmit: _submit,
      children: [
        TextField(
          controller: _label,
          autofocus: _isCreate,
          maxLength: dealStageLabelMax,
          textCapitalization: TextCapitalization.sentences,
          decoration: const InputDecoration(
            labelText: 'Name',
            border: OutlineInputBorder(),
            counterText: '',
          ),
        ),
        const SizedBox(height: 12),
        DropdownButtonFormField<String>(
          initialValue: _kind,
          isExpanded: true,
          decoration: const InputDecoration(
            labelText: 'Kind',
            helperText:
                'Won and lost close a deal. Reports and goals read this, '
                'not the name.',
            helperMaxLines: 3,
            border: OutlineInputBorder(),
          ),
          items: [
            for (final entry in dealStageKinds.entries)
              DropdownMenuItem(value: entry.key, child: Text(entry.value)),
          ],
          onChanged: (v) => setState(() => _kind = v ?? _kind),
        ),
        if (_kind == dealStageOpen) ...[
          const SizedBox(height: 12),
          TextField(
            controller: _expected,
            keyboardType: TextInputType.number,
            inputFormatters: [FilteringTextInputFormatter.digitsOnly],
            decoration: _days(
              'Expected days (optional)',
              'A deal here longer than this reads Past expected, and Stalled '
                  'at one and a half times it. Empty: never ages.',
            ),
          ),
          const SizedBox(height: 12),
          TextField(
            controller: _warning,
            keyboardType: TextInputType.number,
            inputFormatters: [FilteringTextInputFormatter.digitsOnly],
            decoration: _days(
              'Warning days (optional)',
              'An earlier Past expected, before the expected days run out.',
            ),
          ),
          ..._stepFields(),
        ],
      ],
    );
  }
}

/// Title, fields, the draft's problem if any, then Cancel and the submit
/// button, all above the keyboard.
class _SheetFrame extends StatelessWidget {
  const _SheetFrame({
    required this.title,
    required this.error,
    required this.submitLabel,
    required this.onSubmit,
    required this.children,
  });

  final String title;
  final String? error;
  final String submitLabel;
  final VoidCallback onSubmit;
  final List<Widget> children;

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
              title,
              style: AppTypography.h3.copyWith(fontWeight: FontWeight.w600),
            ),
            const SizedBox(height: 12),
            ...children,
            if (error != null) ...[
              const SizedBox(height: 8),
              Text(
                error!,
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
                      onPressed: onSubmit,
                      child: Text(submitLabel),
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
