part of '../ticket_detail_screen.dart';

mixin _TicketActions on _TicketDetailBase, _TicketLinks {
  Future<void> _toggleWatch() async {
    final current = _watchers?.isCurrentUserWatching ?? false;
    final ok = await ref
        .read(ticketsProvider.notifier)
        .setWatching(widget.ticketId, !current);
    if (!mounted) return;
    if (ok) {
      // Refetch watcher state instead of optimistic toggle so the count
      // stays accurate even if multiple subscribed-via paths flip.
      final fresh = await ref
          .read(ticketsProvider.notifier)
          .getWatchers(widget.ticketId);
      if (mounted) setState(() => _watchers = fresh);
    } else {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(current ? 'Failed to unwatch' : 'Failed to watch'),
          backgroundColor: AppColors.danger600,
          behavior: SnackBarBehavior.floating,
        ),
      );
    }
  }

  void _openActionSheet() {
    final c = _detail?.ticketObj;
    if (c == null) return;
    showModalBottomSheet(
      context: context,
      backgroundColor: AppColors.surface,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (_) => SafeArea(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Container(
              margin: const EdgeInsets.only(top: 12, bottom: 8),
              width: 40,
              height: 4,
              decoration: BoxDecoration(
                color: AppColors.gray300,
                borderRadius: BorderRadius.circular(2),
              ),
            ),
            if (_canWrite)
              _actionRow(
                icon: LucideIcons.users,
                label: 'Reassign',
                onTap: () {
                  Navigator.pop(context);
                  _reassign(c);
                },
              ),
            if (_canWrite)
              _actionRow(
                icon: LucideIcons.circleDot,
                label: 'Change status',
                onTap: () {
                  Navigator.pop(context);
                  _changeStatus(c);
                },
              ),
            if (_canWrite)
              _actionRow(
                icon: LucideIcons.flag,
                label: 'Change priority',
                onTap: () {
                  Navigator.pop(context);
                  _changePriority(c);
                },
              ),
            if (_canWrite && c.status != TicketStatus.closed)
              _actionRow(
                icon: LucideIcons.checkCircle,
                iconColor: AppColors.success600,
                label: 'Close ticket',
                onTap: () {
                  Navigator.pop(context);
                  _closeTicket(c);
                },
              ),
            // The server answers `can_merge` (admin or the ticket's creator)
            // and refuses the merge itself for anyone else.
            if (_detail?.canMerge == true)
              _actionRow(
                icon: LucideIcons.gitMerge,
                label: 'Merge into another ticket',
                onTap: () {
                  Navigator.pop(context);
                  _mergeInto(c);
                },
              ),
            if (_canWrite)
              _actionRow(
                icon: LucideIcons.link,
                label: c.parentSummary == null
                    ? 'Link to parent ticket'
                    : 'Change / detach parent',
                onTap: () {
                  Navigator.pop(context);
                  _linkParent(c);
                },
              ),
            if (_canWrite &&
                c.childCount > 0 &&
                c.status != TicketStatus.closed)
              _actionRow(
                icon: LucideIcons.checkCheck,
                iconColor: AppColors.success600,
                label: 'Close with children',
                onTap: () {
                  Navigator.pop(context);
                  _closeWithChildren(c);
                },
              ),
            if (_isAdmin)
              _actionRow(
                icon: LucideIcons.trash2,
                iconColor: AppColors.danger600,
                label: 'Delete ticket',
                labelColor: AppColors.danger600,
                onTap: () {
                  Navigator.pop(context);
                  _deleteTicket(c);
                },
              ),
            const SizedBox(height: 8),
          ],
        ),
      ),
    );
  }

  Future<void> _reassign(Ticket c) async {
    final users = ref.read(usersProvider);
    final initial = users.where((u) => c.assignedToIds.contains(u.id)).toList();
    final result = await MultiSelectSheet.show<UserLookup>(
      context: context,
      title: 'Reassign ticket',
      items: users,
      initialSelection: initial,
      labelOf: (u) => u.displayName,
      searchText: (u) => '${u.email} ${u.displayName}',
      leadingOf: (u) => UserAvatar(name: u.displayName, size: AvatarSize.xs),
    );
    if (result == null) return;
    await _applyUpdate({
      'assigned_to': result.map((u) => u.id).toList(),
    }, 'Reassigned');
  }

  Future<void> _changeStatus(Ticket c) async {
    final picked = await _showEnumPicker<TicketStatus>(
      title: 'Change status',
      options: TicketStatus.settable,
      current: c.status,
      labelOf: (s) => s.label,
      colorOf: (s) => s.color,
    );
    if (picked == null || picked == c.status) return;

    // A close sends no `closed_on`: the server dates it today in the org's
    // timezone.
    await _applyUpdate({'status': picked.value}, 'Status updated');
  }

  Future<void> _changePriority(Ticket c) async {
    final picked = await _showEnumPicker<TicketPriority>(
      title: 'Change priority',
      options: TicketPriority.values,
      current: c.priority,
      labelOf: (p) => p.label,
      colorOf: (p) => p.color,
    );
    if (picked == null || picked == c.priority) return;
    await _applyUpdate({'priority': picked.value}, 'Priority updated');
  }

  Future<void> _closeTicket(Ticket c) async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Close ticket?'),
        content: const Text(
          'The ticket will be marked Closed with today\'s date as the closed-on date.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx, false),
            child: const Text('Cancel'),
          ),
          TextButton(
            onPressed: () => Navigator.pop(ctx, true),
            child: const Text('Close ticket'),
          ),
        ],
      ),
    );
    if (confirmed != true) return;
    await _applyUpdate({'status': TicketStatus.closed.value}, 'Ticket closed');
  }

  Future<void> _deleteTicket(Ticket c) async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Delete ticket?'),
        content: Text(
          'You can restore "${c.name}" from the recycle bin within 30 days.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx, false),
            child: const Text('Cancel'),
          ),
          TextButton(
            style: TextButton.styleFrom(foregroundColor: AppColors.danger600),
            onPressed: () => Navigator.pop(ctx, true),
            child: const Text('Delete'),
          ),
        ],
      ),
    );
    if (confirmed != true) return;
    final response = await ref
        .read(ticketsProvider.notifier)
        .deleteTicket(widget.ticketId);
    if (!mounted) return;
    if (response.success) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text('Ticket deleted'),
          behavior: SnackBarBehavior.floating,
        ),
      );
      context.pop(true);
    } else {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(response.message ?? 'Failed to delete ticket'),
          backgroundColor: AppColors.danger600,
          behavior: SnackBarBehavior.floating,
        ),
      );
    }
  }

  Future<void> _applyUpdate(
    Map<String, dynamic> patch,
    String successMessage,
  ) async {
    final response = await ref
        .read(ticketsProvider.notifier)
        .updateTicket(widget.ticketId, patch);
    if (!mounted) return;
    if (response.success) {
      await _fetchDetail();
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text(successMessage),
            behavior: SnackBarBehavior.floating,
          ),
        );
      }
    } else {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(response.message ?? 'Failed to update ticket'),
          backgroundColor: AppColors.danger600,
          behavior: SnackBarBehavior.floating,
        ),
      );
    }
  }

  Future<T?> _showEnumPicker<T>({
    required String title,
    required List<T> options,
    required T current,
    required String Function(T) labelOf,
    Color Function(T)? colorOf,
  }) {
    return showModalBottomSheet<T>(
      context: context,
      backgroundColor: AppColors.surface,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (_) => SafeArea(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Container(
              margin: const EdgeInsets.only(top: 12),
              width: 40,
              height: 4,
              decoration: BoxDecoration(
                color: AppColors.gray300,
                borderRadius: BorderRadius.circular(2),
              ),
            ),
            Padding(
              padding: const EdgeInsets.all(16),
              child: Text(title, style: AppTypography.h3),
            ),
            for (final opt in options)
              InkWell(
                onTap: () => Navigator.pop(context, opt),
                child: Padding(
                  padding: const EdgeInsets.symmetric(
                    horizontal: 16,
                    vertical: 14,
                  ),
                  child: Row(
                    children: [
                      if (colorOf != null) ...[
                        Container(
                          width: 12,
                          height: 12,
                          decoration: BoxDecoration(
                            color: colorOf(opt),
                            shape: BoxShape.circle,
                          ),
                        ),
                        const SizedBox(width: 12),
                      ],
                      Expanded(
                        child: Text(
                          labelOf(opt),
                          style: AppTypography.body.copyWith(
                            fontWeight: opt == current
                                ? FontWeight.w600
                                : FontWeight.normal,
                            color: opt == current
                                ? AppColors.primary600
                                : AppColors.textPrimary,
                          ),
                        ),
                      ),
                      if (opt == current)
                        Icon(
                          LucideIcons.check,
                          size: 20,
                          color: AppColors.primary600,
                        ),
                    ],
                  ),
                ),
              ),
            const SizedBox(height: 16),
          ],
        ),
      ),
    );
  }
}
