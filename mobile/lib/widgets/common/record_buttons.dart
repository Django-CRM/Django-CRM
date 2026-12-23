import 'package:flutter/material.dart';

import '../../core/theme/theme.dart';
import '../../data/models/automation.dart';
import '../../providers/automation_provider.dart';

/// The buttons an admin added to this record (automation rules set off by a
/// tap), as the web's `RecordButtons`. Nothing is drawn when there are none.
/// The API decides who sees which and checks every tap again.
///
/// They are asked for again whenever the screen hands over a new [record],
/// since an edit can change which buttons apply. [onDone] reloads the screen.
class RecordButtons extends StatefulWidget {
  const RecordButtons({
    super.key,
    required this.object,
    required this.recordId,
    required this.record,
    required this.onDone,
    this.api,
  });

  final String object;
  final String recordId;
  final Object record;
  final Future<void> Function() onDone;
  final AutomationApi? api;

  @override
  State<RecordButtons> createState() => _RecordButtonsState();
}

class _RecordButtonsState extends State<RecordButtons> {
  late final AutomationApi _api = widget.api ?? AutomationApi();
  List<RecordButton> _buttons = const [];
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void didUpdateWidget(RecordButtons old) {
    super.didUpdateWidget(old);
    if (!identical(old.record, widget.record)) _load();
  }

  Future<void> _load() async {
    final record = widget.record;
    final found = await _api.recordButtons(widget.object, widget.recordId);
    // An answer about the record as it was before a reload is out of date.
    if (!mounted || !identical(record, widget.record)) return;
    setState(() => _buttons = found);
  }

  Future<void> _tap(RecordButton button) async {
    var answer = '';
    if (button.confirm || button.ask != null) {
      final given = await showDialog<String>(
        context: context,
        builder: (_) => _AskDialog(button: button),
      );
      if (given == null || !mounted) return;
      answer = given;
    }
    setState(() => _busy = true);
    final refusal = await _api.clickButton(button.id, widget.recordId, answer);
    if (!mounted) return;
    setState(() => _busy = false);
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(refusal ?? '${button.label}: done.'),
        behavior: SnackBarBehavior.floating,
        backgroundColor: refusal == null ? null : AppColors.danger600,
      ),
    );
    if (refusal == null) await widget.onDone();
  }

  @override
  Widget build(BuildContext context) {
    if (_buttons.isEmpty) return const SizedBox.shrink();
    return Padding(
      padding: const EdgeInsets.only(bottom: 12),
      child: Wrap(
        spacing: 8,
        runSpacing: 8,
        children: [
          for (final button in _buttons)
            OutlinedButton(
              style: OutlinedButton.styleFrom(minimumSize: const Size(44, 44)),
              onPressed: _busy ? null : () => _tap(button),
              child: Text(button.label),
            ),
        ],
      ),
    );
  }
}

/// Asks to confirm, or for the answer the button needs. Pops the answer (empty
/// for a plain confirmation), or null when cancelled.
class _AskDialog extends StatefulWidget {
  const _AskDialog({required this.button});

  final RecordButton button;

  @override
  State<_AskDialog> createState() => _AskDialogState();
}

class _AskDialogState extends State<_AskDialog> {
  final _answer = TextEditingController();

  @override
  void dispose() {
    _answer.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final ask = widget.button.ask;
    return AlertDialog(
      title: Text('${widget.button.label}?'),
      content: ask == null
          ? null
          : TextField(
              controller: _answer,
              autofocus: true,
              maxLength: 500,
              minLines: 1,
              maxLines: 4,
              decoration: InputDecoration(labelText: ask),
            ),
      actions: [
        TextButton(
          onPressed: () => Navigator.pop(context),
          child: const Text('Cancel'),
        ),
        ValueListenableBuilder(
          valueListenable: _answer,
          builder: (context, value, _) {
            final given = value.text.trim();
            return FilledButton(
              onPressed: ask != null && given.isEmpty
                  ? null
                  : () => Navigator.pop(context, given),
              child: Text(widget.button.label),
            );
          },
        ),
      ],
    );
  }
}
