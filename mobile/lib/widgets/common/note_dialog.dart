import 'package:flutter/material.dart';

/// Asks for a line or two of text. Null when dismissed. With [required], the
/// confirm button does nothing until something is typed.
Future<String?> showNoteDialog(
  BuildContext context, {
  required String title,
  required String hint,
  required String action,
  String? body,
  bool required = false,
}) => showDialog<String>(
  context: context,
  builder: (_) => _NoteDialog(title, hint, action, body, required),
);

class _NoteDialog extends StatefulWidget {
  const _NoteDialog(
    this.title,
    this.hint,
    this.action,
    this.body,
    this.required,
  );

  final String title;
  final String hint;
  final String action;
  final String? body;
  final bool required;

  @override
  State<_NoteDialog> createState() => _NoteDialogState();
}

class _NoteDialogState extends State<_NoteDialog> {
  final _text = TextEditingController();

  @override
  void dispose() {
    _text.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
    title: Text(widget.title),
    scrollable: true,
    content: Column(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        if (widget.body != null) ...[
          Text(widget.body!),
          const SizedBox(height: 12),
        ],
        TextField(
          controller: _text,
          autofocus: true,
          maxLines: 3,
          minLines: 1,
          maxLength: 2000,
          textCapitalization: TextCapitalization.sentences,
          decoration: InputDecoration(hintText: widget.hint, counterText: ''),
        ),
      ],
    ),
    actions: [
      TextButton(
        onPressed: () => Navigator.pop(context),
        child: const Text('Cancel'),
      ),
      ValueListenableBuilder(
        valueListenable: _text,
        builder: (context, value, _) => TextButton(
          onPressed: widget.required && value.text.trim().isEmpty
              ? null
              : () => Navigator.pop(context, _text.text.trim()),
          child: Text(widget.action),
        ),
      ),
    ],
  );
}
