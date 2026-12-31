part of '../ticket_detail_screen.dart';

class _ActivityTile extends StatelessWidget {
  final Map<String, dynamic> activity;
  const _ActivityTile({required this.activity});

  @override
  Widget build(BuildContext context) {
    final w = api.Activity.fromJson(activity);
    final action = w.action ?? '';
    final actionDisplay = w.actionDisplay ?? action;
    final freeText = w.description ?? '';
    final meta = w.metadata;
    final metadata = meta is Map<String, dynamic>
        ? meta
        : const <String, dynamic>{};

    // The fallbacks are not in the schema: until 1.2 (2026-08-08) the
    // dashboard's activity serializer shadowed `Activity`, so this timeline
    // got a flat `user.email`, `humanized_time` and `timestamp` instead of
    // `user.user_details.email` and `created_at`.
    final legacyUser = activity['user'];
    final userEmail =
        w.user?.userDetails?.email ??
        (legacyUser is Map<String, dynamic>
            ? legacyUser['email'] as String?
            : null);
    final humanized = activity['humanized_time'] as String?;
    final timestampRaw = activity['timestamp'] ?? w.createdAt;
    DateTime? timestamp;
    if (timestampRaw is String) timestamp = DateTime.tryParse(timestampRaw);

    final detail = _describe(action, actionDisplay, metadata, freeText);

    return Container(
      margin: const EdgeInsets.only(bottom: 8),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: AppColors.surface,
        borderRadius: AppLayout.borderRadiusMd,
        border: Border.all(color: AppColors.border),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Container(
            padding: const EdgeInsets.all(6),
            decoration: BoxDecoration(
              color: _iconBg(action),
              shape: BoxShape.circle,
            ),
            child: Icon(_iconFor(action), size: 14, color: _iconColor(action)),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  detail,
                  style: AppTypography.body.copyWith(
                    fontWeight: FontWeight.w500,
                  ),
                ),
                const SizedBox(height: 4),
                Text(
                  [
                    if (userEmail != null && userEmail.isNotEmpty) userEmail,
                    if (humanized != null && humanized.isNotEmpty)
                      humanized
                    else if (timestamp != null)
                      _format(timestamp),
                  ].join(' · '),
                  style: AppTypography.caption.copyWith(
                    color: AppColors.textTertiary,
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  /// Build a human-readable line for the activity. Falls back to the
  /// backend's `action_display` for verbs we don't render specially.
  String _describe(
    String action,
    String actionDisplay,
    Map<String, dynamic> meta,
    String freeText,
  ) {
    String beforeAfter(String fallback) {
      final before = meta['before']?.toString();
      final after = meta['after']?.toString();
      if (before != null && after != null) {
        return '$fallback: $before → $after';
      }
      return fallback;
    }

    switch (action) {
      case 'CREATE':
        return 'Created the ticket';
      case 'UPDATE':
        final changes = meta['changes'];
        if (changes is Map<String, dynamic> && changes.isNotEmpty) {
          final fields = changes.keys
              .map((k) => k.replaceAll('_', ' '))
              .join(', ');
          return 'Updated $fields';
        }
        return 'Updated the ticket';
      case 'STATUS_CHANGED':
        return beforeAfter('Status changed');
      case 'PRIORITY_CHANGED':
        return beforeAfter('Priority changed');
      case 'COMMENT':
        return 'Added a comment';
      case 'ASSIGN':
        return 'Updated assignees';
      case 'LINKED_SOLUTION':
        return 'Linked a solution';
      case 'UNLINKED_SOLUTION':
        return 'Unlinked a solution';
      case 'LINKED_PARENT':
        return 'Linked to a parent ticket';
      case 'UNLINKED_PARENT':
        return 'Detached from parent';
      case 'WATCHED':
        return 'Started watching';
      case 'UNWATCHED':
        return 'Stopped watching';
      case 'MENTIONED':
        return 'Mentioned a user';
      case 'APPROVAL_REQUESTED':
        return 'Requested approval';
      case 'APPROVED':
        return 'Approval granted';
      case 'REJECTED':
        return 'Approval rejected';
      case 'APPROVAL_CANCELLED':
        return 'Approval cancelled';
      case 'ESCALATED':
        return 'Escalated';
      case 'REOPENED':
        return 'Reopened';
      case 'MERGED':
        return 'Merged into another ticket';
      case 'MERGE_TARGET':
        return 'Received a merge';
      case 'UNMERGED':
      case 'UNMERGE_TARGET':
        return 'Unmerged';
      case 'ROUTED':
        return 'Routed by auto-assignment';
      case 'TIME_LOGGED':
        final minutes = meta['minutes'];
        if (minutes is num) return 'Logged ${minutes.round()}m';
        return 'Logged time';
      case 'PARENT_CLOSED_CASCADE':
        return 'Closed via parent cascade';
      default:
        if (freeText.isNotEmpty) return freeText;
        return actionDisplay.isNotEmpty ? actionDisplay : action;
    }
  }

  IconData _iconFor(String action) {
    switch (action) {
      case 'CREATE':
        return LucideIcons.plus;
      case 'STATUS_CHANGED':
        return LucideIcons.circleDot;
      case 'PRIORITY_CHANGED':
        return LucideIcons.flag;
      case 'COMMENT':
        return LucideIcons.messageSquare;
      case 'ASSIGN':
        return LucideIcons.users;
      case 'LINKED_SOLUTION':
      case 'UNLINKED_SOLUTION':
        return LucideIcons.bookOpen;
      case 'LINKED_PARENT':
      case 'UNLINKED_PARENT':
        return LucideIcons.gitBranch;
      case 'WATCHED':
      case 'UNWATCHED':
        return LucideIcons.eye;
      case 'MENTIONED':
        return LucideIcons.atSign;
      case 'APPROVAL_REQUESTED':
      case 'APPROVED':
      case 'REJECTED':
      case 'APPROVAL_CANCELLED':
        return LucideIcons.shieldCheck;
      case 'ESCALATED':
        return LucideIcons.alertTriangle;
      case 'REOPENED':
        return LucideIcons.refreshCw;
      case 'MERGED':
      case 'MERGE_TARGET':
      case 'UNMERGED':
      case 'UNMERGE_TARGET':
        return LucideIcons.gitMerge;
      case 'TIME_LOGGED':
        return LucideIcons.clock;
      case 'DELETE':
        return LucideIcons.trash2;
      default:
        return LucideIcons.activity;
    }
  }

  Color _iconColor(String action) {
    switch (action) {
      case 'ESCALATED':
      case 'REJECTED':
      case 'DELETE':
        return AppColors.danger600;
      case 'APPROVED':
      case 'CREATE':
        return AppColors.success600;
      case 'PRIORITY_CHANGED':
      case 'APPROVAL_REQUESTED':
        return AppColors.warning600;
      default:
        return AppColors.primary600;
    }
  }

  Color _iconBg(String action) {
    switch (action) {
      case 'ESCALATED':
      case 'REJECTED':
      case 'DELETE':
        return AppColors.danger50;
      case 'APPROVED':
      case 'CREATE':
        return AppColors.success50;
      case 'PRIORITY_CHANGED':
      case 'APPROVAL_REQUESTED':
        return AppColors.warning50;
      default:
        return AppColors.primary50;
    }
  }

  String _format(DateTime t) {
    final now = DateTime.now();
    final diff = now.difference(t);
    if (diff.inDays > 30) return '${(diff.inDays / 30).floor()}mo ago';
    if (diff.inDays > 0) return '${diff.inDays}d ago';
    if (diff.inHours > 0) return '${diff.inHours}h ago';
    if (diff.inMinutes > 0) return '${diff.inMinutes}m ago';
    return 'Just now';
  }
}
