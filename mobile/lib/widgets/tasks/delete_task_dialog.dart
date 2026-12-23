import 'package:flutter/material.dart';

import '../../core/theme/theme.dart';

enum DeleteTaskChoice { taskOnly, withSubtasks }

/// Asks before deleting a task and, when it has any, what happens to its
/// subtasks. Null when the answer is to delete nothing.
Future<DeleteTaskChoice?> askDeleteTask(
  BuildContext context, {
  required String title,
  required int subtasks,
}) {
  return showDialog<DeleteTaskChoice>(
    context: context,
    builder: (context) {
      Widget choice(String label, DeleteTaskChoice value) => TextButton(
        onPressed: () => Navigator.pop(context, value),
        child: Text(label, style: TextStyle(color: AppColors.danger600)),
      );
      return AlertDialog(
        title: const Text('Delete Task?'),
        content: Text(
          'Are you sure you want to delete "$title"? This cannot be undone.'
          '${subtasks == 0 ? '' : ' It has $subtasks '
                    '${subtasks == 1 ? 'subtask' : 'subtasks'}. '
                    'Kept subtasks become tasks of their own.'}',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context),
            child: const Text('Cancel'),
          ),
          if (subtasks == 0)
            choice('Delete', DeleteTaskChoice.taskOnly)
          else ...[
            choice('Delete, keep subtasks', DeleteTaskChoice.taskOnly),
            choice('Delete with subtasks', DeleteTaskChoice.withSubtasks),
          ],
        ],
      );
    },
  );
}
