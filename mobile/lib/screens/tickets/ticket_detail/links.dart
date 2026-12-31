part of '../ticket_detail_screen.dart';

mixin _TicketLinks on _TicketDetailBase {
  Future<void> _mergeInto(Ticket c) async {
    // The candidates come from the server, which lists only the tickets this
    // merge would accept. The loaded list is not a safe source: it holds
    // tickets the caller did not create, which a non-admin's merge refuses.
    final tickets = ref.read(ticketsProvider.notifier);
    final target = await showModalBottomSheet<Ticket>(
      context: context,
      backgroundColor: AppColors.surface,
      isScrollControlled: true,
      useSafeArea: true,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (_) => DraggableScrollableSheet(
        initialChildSize: 0.7,
        minChildSize: 0.4,
        maxChildSize: 0.95,
        expand: false,
        builder: (ctx, controller) => _TicketPickerSheet(
          title: 'Merge into…',
          controller: controller,
          search: (query) => tickets.mergeTargets(c.id, search: query),
        ),
      ),
    );
    if (target == null) return;
    if (!mounted) return;

    final confirmed = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Merge ticket?'),
        content: Text(
          '"${c.name}" will be marked Duplicate and its comments, '
          'attachments, and emails will move into "${target.name}". '
          'You can undo this from the target ticket.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx, false),
            child: const Text('Cancel'),
          ),
          TextButton(
            onPressed: () => Navigator.pop(ctx, true),
            child: const Text('Merge'),
          ),
        ],
      ),
    );
    if (confirmed != true) return;

    final res = await ref
        .read(ticketsProvider.notifier)
        .mergeInto(c.id, target.id);
    if (!mounted) return;
    if (res.success) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text('Merged into "${target.name}"'),
          behavior: SnackBarBehavior.floating,
        ),
      );
      // Source now redirects on detail fetch, pop back to the list so the
      // user isn't stuck on a now-redirecting ticket.
      context.pop(true);
    } else {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(res.message ?? 'Failed to merge'),
          backgroundColor: AppColors.danger600,
          behavior: SnackBarBehavior.floating,
        ),
      );
    }
  }

  Future<void> _unmergeSource(MergedFromSummary src) async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Unmerge ticket?'),
        content: Text(
          '"${src.name}" will be restored and its comments, attachments, '
          'and emails moved back out of this ticket.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx, false),
            child: const Text('Cancel'),
          ),
          TextButton(
            onPressed: () => Navigator.pop(ctx, true),
            child: const Text('Unmerge'),
          ),
        ],
      ),
    );
    if (confirmed != true) return;

    final res = await ref.read(ticketsProvider.notifier).unmerge(src.id);
    if (!mounted) return;
    if (res.success) {
      await _fetchDetail();
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text('Unmerged "${src.name}"'),
            behavior: SnackBarBehavior.floating,
          ),
        );
      }
    } else {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(res.message ?? 'Failed to unmerge'),
          backgroundColor: AppColors.danger600,
          behavior: SnackBarBehavior.floating,
        ),
      );
    }
  }

  bool _shouldShowTree(Ticket c) {
    if (c.parentSummary != null) return true;
    if (c.childCount > 0) return true;
    if (c.isProblem) return true;
    return false;
  }

  Widget _buildTreeCard(Ticket c) {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: AppColors.surface,
        borderRadius: AppLayout.borderRadiusLg,
        border: Border.all(color: AppColors.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(LucideIcons.gitBranch, size: 16, color: AppColors.gray600),
              const SizedBox(width: 8),
              Text(
                'LINKED TICKETS',
                style: AppTypography.overline.copyWith(
                  color: AppColors.textSecondary,
                ),
              ),
              if (c.isProblem) ...[
                const SizedBox(width: 8),
                Container(
                  padding: const EdgeInsets.symmetric(
                    horizontal: 6,
                    vertical: 2,
                  ),
                  decoration: BoxDecoration(
                    color: AppColors.danger100,
                    borderRadius: BorderRadius.circular(4),
                  ),
                  child: Text(
                    'PROBLEM',
                    style: AppTypography.caption.copyWith(
                      color: AppColors.danger700,
                      fontWeight: FontWeight.w700,
                      fontSize: 10,
                    ),
                  ),
                ),
              ],
            ],
          ),
          const SizedBox(height: 12),
          if (c.parentSummary != null)
            InkWell(
              // A parent the viewer cannot open would only answer 404.
              onTap: c.parentSummary!.restricted
                  ? null
                  : () => context.push('/tickets/${c.parentSummary!.id}'),
              child: Padding(
                padding: const EdgeInsets.symmetric(vertical: 6),
                child: Row(
                  children: [
                    Icon(
                      LucideIcons.arrowUp,
                      size: 14,
                      color: AppColors.gray500,
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            'Parent',
                            style: AppTypography.caption.copyWith(
                              color: AppColors.textTertiary,
                            ),
                          ),
                          Text(
                            c.parentSummary!.name,
                            style: AppTypography.body.copyWith(
                              fontWeight: FontWeight.w500,
                              fontStyle: c.parentSummary!.restricted
                                  ? FontStyle.italic
                                  : FontStyle.normal,
                              color: c.parentSummary!.restricted
                                  ? AppColors.textTertiary
                                  : null,
                            ),
                          ),
                        ],
                      ),
                    ),
                    if (c.parentSummary!.status != null)
                      StatusBadge.fromTicketStatus(
                        TicketStatus.fromString(c.parentSummary!.status),
                      ),
                  ],
                ),
              ),
            ),
          if (_tree != null && _tree!.children.isNotEmpty) ...[
            const Divider(height: 20),
            // Tree shows up to PARENT_MAX_DEPTH (3). We render the root-down
            // view since the user opened a node inside it.
            ..._treeRows(_tree!, depth: 0),
            if (_tree!.truncated)
              Padding(
                padding: const EdgeInsets.only(top: 8),
                child: Text(
                  'Tree truncated (max depth reached)',
                  style: AppTypography.caption.copyWith(
                    color: AppColors.textTertiary,
                  ),
                ),
              ),
          ] else if (c.parentSummary == null) ...[
            Padding(
              padding: const EdgeInsets.symmetric(vertical: 4),
              child: Text(
                '${c.childCount} linked ticket${c.childCount == 1 ? '' : 's'}',
                style: AppTypography.body.copyWith(
                  color: AppColors.textSecondary,
                ),
              ),
            ),
          ],
        ],
      ),
    );
  }

  List<Widget> _treeRows(TicketTreeNode node, {required int depth}) {
    final rows = <Widget>[];
    // Don't render the root again. It's the parent we already showed above.
    if (depth > 0) {
      rows.add(
        InkWell(
          // A ticket the viewer cannot open would only answer 404.
          onTap: node.restricted
              ? null
              : () => context.push('/tickets/${node.id}'),
          child: Padding(
            padding: EdgeInsets.fromLTRB((depth - 1) * 16.0, 6, 0, 6),
            child: Row(
              children: [
                Icon(
                  LucideIcons.cornerDownRight,
                  size: 14,
                  color: AppColors.gray400,
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(
                    node.name,
                    style: AppTypography.body.copyWith(
                      fontWeight: node.isFocused
                          ? FontWeight.w700
                          : FontWeight.w500,
                      fontStyle: node.restricted
                          ? FontStyle.italic
                          : FontStyle.normal,
                      color: node.isFocused
                          ? AppColors.primary600
                          : node.restricted
                          ? AppColors.textTertiary
                          : AppColors.textPrimary,
                    ),
                  ),
                ),
                if (node.status != null)
                  StatusBadge.fromTicketStatus(
                    TicketStatus.fromString(node.status),
                  ),
              ],
            ),
          ),
        ),
      );
    }
    for (final child in node.children) {
      rows.addAll(_treeRows(child, depth: depth + 1));
    }
    return rows;
  }

  Future<void> _linkParent(Ticket c) async {
    // For "detach", offer the action up-front when a parent already exists.
    if (c.parentSummary != null) {
      final picked = await showModalBottomSheet<String>(
        context: context,
        backgroundColor: AppColors.surface,
        shape: const RoundedRectangleBorder(
          borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
        ),
        builder: (_) => SafeArea(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const SizedBox(height: 12),
              Container(
                width: 40,
                height: 4,
                decoration: BoxDecoration(
                  color: AppColors.gray300,
                  borderRadius: BorderRadius.circular(2),
                ),
              ),
              Padding(
                padding: const EdgeInsets.all(16),
                child: Text('Parent ticket', style: AppTypography.h3),
              ),
              _actionRow(
                icon: LucideIcons.replace,
                label: 'Pick a different parent',
                onTap: () => Navigator.pop(context, 'pick'),
              ),
              _actionRow(
                icon: LucideIcons.unlink,
                iconColor: AppColors.danger600,
                // Unlinking needs write on this ticket only, so a hidden
                // parent can still be left; it just is not named.
                label: c.parentSummary!.restricted
                    ? 'Detach from parent ticket'
                    : 'Detach from "${c.parentSummary!.name}"',
                labelColor: AppColors.danger600,
                onTap: () => Navigator.pop(context, 'detach'),
              ),
              const SizedBox(height: 8),
            ],
          ),
        ),
      );
      if (picked == 'detach') {
        await _applyLink(c.id, null, 'Detached from parent');
        return;
      }
      if (picked != 'pick') return;
    }

    if (!mounted) return;
    final candidates = ref
        .read(ticketsListProvider)
        .where(
          (t) =>
              t.id != c.id &&
              t.status != TicketStatus.duplicate &&
              t.id != c.parentSummary?.id,
        )
        .toList();
    if (candidates.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text(
            'No other tickets to link to. Load more from the list first.',
          ),
          behavior: SnackBarBehavior.floating,
        ),
      );
      return;
    }
    final parent = await showModalBottomSheet<Ticket>(
      context: context,
      backgroundColor: AppColors.surface,
      isScrollControlled: true,
      useSafeArea: true,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (_) => DraggableScrollableSheet(
        initialChildSize: 0.7,
        minChildSize: 0.4,
        maxChildSize: 0.95,
        expand: false,
        builder: (ctx, controller) => _TicketPickerSheet(
          title: 'Link to parent…',
          tickets: candidates,
          controller: controller,
        ),
      ),
    );
    if (parent == null) return;
    if (!mounted) return;
    await _applyLink(c.id, parent.id, 'Linked to "${parent.name}"');
  }

  Future<void> _applyLink(
    String id,
    String? parentId,
    String successMessage,
  ) async {
    final res = await ref
        .read(ticketsProvider.notifier)
        .linkParent(id, parentId);
    if (!mounted) return;
    if (res.success) {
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
          content: Text(res.message ?? 'Failed to link parent'),
          backgroundColor: AppColors.danger600,
          behavior: SnackBarBehavior.floating,
        ),
      );
    }
  }

  Future<void> _closeWithChildren(Ticket c) async {
    // **The org setting decides how this prompt starts.** That is the whole of
    // what `Org.auto_close_children_on_parent_close` does for a person:
    // `CaseCloseWithChildrenView` reads it only when the caller omits
    // `cascade`, and this app always sends it, so hardcoding `true` here made
    // the setting inert. The settings screen says "starts ticked"/"starts
    // unticked"; this is the line that has to make that true.
    final orgSettings = await ref
        .read(orgSettingsProvider.future)
        .catchError(
          // A settings read that fails must not block closing a ticket. Falling
          // back to the model default (false) is the safer of the two: it offers
          // not to close children rather than offering to.
          (_) => const OrgSettings(),
        );
    if (!mounted) return;

    // The tickets that would actually close, from the tree this screen already
    // loaded. `childCount` was what this used to pass, and it counts direct
    // children whether open or closed, so the prompt could offer to close
    // three tickets that were closed last week and stay silent about an open
    // grandchild that was about to close.
    final openBelow = _tree?.openDescendantsOf(c.id) ?? const [];

    final choice = await showCloseWithChildrenDialog(
      context,
      ticketName: c.name,
      openNames: [for (final node in openBelow) node.name],
      startsTicked: orgSettings.autoCloseChildren,
      truncated: _tree?.subtreeTruncatedFor(c.id) ?? false,
    );
    if (choice == null || !mounted) return;
    final cascade = choice.cascade;

    final res = await ref
        .read(ticketsProvider.notifier)
        .closeWithChildren(
          c.id,
          cascade: cascade,
          resolutionComment: choice.comment,
        );
    if (!mounted) return;
    if (res.success) {
      await _fetchDetail();
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text(
              cascadeCloseMessage(
                cascade: cascade,
                cascaded: cascadedCount(res.data),
              ),
            ),
            behavior: SnackBarBehavior.floating,
          ),
        );
      }
    } else {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(res.message ?? 'Failed to close'),
          backgroundColor: AppColors.danger600,
          behavior: SnackBarBehavior.floating,
        ),
      );
    }
  }

  Widget _buildMergedFromCard(List<MergedFromSummary> sources) {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: AppColors.surface,
        borderRadius: AppLayout.borderRadiusLg,
        border: Border.all(color: AppColors.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(LucideIcons.gitMerge, size: 16, color: AppColors.gray600),
              const SizedBox(width: 8),
              Text(
                'MERGED FROM',
                style: AppTypography.overline.copyWith(
                  color: AppColors.textSecondary,
                ),
              ),
            ],
          ),
          const SizedBox(height: 8),
          for (final src in sources) ...[
            Padding(
              padding: const EdgeInsets.symmetric(vertical: 4),
              child: Row(
                children: [
                  Expanded(
                    child: Text(
                      src.name,
                      style: AppTypography.body.copyWith(
                        fontWeight: FontWeight.w500,
                      ),
                    ),
                  ),
                  // Offered only where the server says this caller may
                  // unmerge (admin, or creator of both tickets).
                  if (src.canUnmerge)
                    TextButton(
                      // Themed buttons carry an infinite minimum width, which a
                      // Row does not bound. Without this the row fails to lay
                      // out and the screen paints nothing. See
                      // AppLayout.buttonMinSizeInRow.
                      style: TextButton.styleFrom(
                        minimumSize: AppLayout.buttonMinSizeInRow,
                      ),
                      onPressed: () => _unmergeSource(src),
                      child: const Text('Unmerge'),
                    ),
                ],
              ),
            ),
          ],
        ],
      ),
    );
  }
}
