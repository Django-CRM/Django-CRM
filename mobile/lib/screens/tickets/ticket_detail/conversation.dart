part of '../ticket_detail_screen.dart';

mixin _TicketConversation on _TicketDetailBase {
  Widget _buildCommentsTab(Ticket c) {
    final internalIds = _detail?.internalCommentIds ?? const {};
    final allComments = c.comments;
    final emails = _detail?.emails ?? const [];

    final filteredComments = switch (_segment) {
      _ThreadSegment.public =>
        allComments.where((cm) => !internalIds.contains(cm.id)).toList(),
      _ThreadSegment.internal =>
        allComments.where((cm) => internalIds.contains(cm.id)).toList(),
      _ThreadSegment.emails => const <Comment>[],
    };

    final canCompose =
        (_detail?.commentPermission ?? false) &&
        _segment != _ThreadSegment.emails;

    return Column(
      children: [
        _buildThreadSegments(
          publicCount: allComments
              .where((cm) => !internalIds.contains(cm.id))
              .length,
          internalCount: allComments
              .where((cm) => internalIds.contains(cm.id))
              .length,
          emailsCount: emails.length,
        ),
        Expanded(
          child: _segment == _ThreadSegment.emails
              ? _buildEmailsList(emails)
              : _buildCommentsList(filteredComments, internalIds),
        ),
        if (canCompose) _buildCommentComposer(),
      ],
    );
  }

  Widget _buildThreadSegments({
    required int publicCount,
    required int internalCount,
    required int emailsCount,
  }) {
    Widget chip(_ThreadSegment seg, String label, IconData icon, int count) {
      final selected = _segment == seg;
      return Expanded(
        child: GestureDetector(
          onTap: () => setState(() => _segment = seg),
          child: Container(
            padding: const EdgeInsets.symmetric(vertical: 10),
            decoration: BoxDecoration(
              color: selected ? AppColors.surface : Colors.transparent,
              borderRadius: BorderRadius.circular(8),
              border: Border.all(
                color: selected ? AppColors.border : Colors.transparent,
              ),
            ),
            child: Row(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                Icon(
                  icon,
                  size: 14,
                  color: selected
                      ? AppColors.primary600
                      : AppColors.textSecondary,
                ),
                const SizedBox(width: 6),
                // Flexible, so a third of a 390px screen with large text
                // truncates the label instead of overflowing the segment.
                Flexible(
                  child: Text(
                    label,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: AppTypography.caption.copyWith(
                      color: selected
                          ? AppColors.primary600
                          : AppColors.textSecondary,
                      fontWeight: FontWeight.w600,
                    ),
                  ),
                ),
                if (count > 0) ...[
                  const SizedBox(width: 4),
                  Text(
                    '$count',
                    style: AppTypography.caption.copyWith(
                      color: selected
                          ? AppColors.primary600
                          : AppColors.textTertiary,
                    ),
                  ),
                ],
              ],
            ),
          ),
        ),
      );
    }

    return Container(
      margin: const EdgeInsets.fromLTRB(16, 12, 16, 8),
      padding: const EdgeInsets.all(4),
      decoration: BoxDecoration(
        color: AppColors.gray100,
        borderRadius: BorderRadius.circular(10),
      ),
      child: Row(
        children: [
          chip(
            _ThreadSegment.public,
            'Public',
            LucideIcons.messageSquare,
            publicCount,
          ),
          chip(
            _ThreadSegment.internal,
            'Internal',
            LucideIcons.lock,
            internalCount,
          ),
          chip(_ThreadSegment.emails, 'Emails', LucideIcons.mail, emailsCount),
        ],
      ),
    );
  }

  Widget _buildCommentsList(List<Comment> comments, Set<String> internalIds) {
    if (comments.isEmpty) {
      return EmptyState(
        icon: _segment == _ThreadSegment.internal
            ? LucideIcons.lock
            : LucideIcons.messageSquare,
        title: _segment == _ThreadSegment.internal
            ? 'No internal notes'
            : 'No comments yet',
        description: _segment == _ThreadSegment.internal
            ? 'Internal notes are visible only to your team.'
            : 'Add the first comment to get started.',
      );
    }
    final handles = mentionHandles(ref.watch(usersProvider));
    return ListView.builder(
      padding: const EdgeInsets.fromLTRB(16, 4, 16, 16),
      itemCount: comments.length,
      itemBuilder: (context, i) {
        final comment = comments[i];
        return _CommentTile(
          comment: comment,
          isInternal: internalIds.contains(comment.id),
          handles: handles,
        );
      },
    );
  }

  Widget _buildEmailsList(List<EmailMessage> emails) {
    if (emails.isEmpty) {
      return const EmptyState(
        icon: LucideIcons.mail,
        title: 'No emails',
        description:
            'Inbound and outbound emails for this ticket will appear here.',
      );
    }
    return ListView.builder(
      padding: const EdgeInsets.fromLTRB(16, 4, 16, 16),
      itemCount: emails.length,
      itemBuilder: (context, i) => _EmailTile(email: emails[i]),
    );
  }

  Widget _buildCommentComposer() {
    final isInternal = _segment == _ThreadSegment.internal;
    final macro = _composerMacro;
    final chips = macro == null
        ? const <({String key, String label})>[]
        : macroActionChips(
            macro,
          ).where((c) => _keptActions.contains(c.key)).toList();
    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: AppColors.surface,
        border: Border(top: BorderSide(color: AppColors.border)),
      ),
      child: SafeArea(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            if (chips.isNotEmpty) ...[
              // The macro's actions, applied right after this reply posts.
              // Each can be taken off; what is left is what applies.
              Text(
                'Also on send',
                style: AppTypography.caption.copyWith(
                  color: AppColors.textSecondary,
                ),
              ),
              const SizedBox(height: 4),
              Wrap(
                spacing: 6,
                runSpacing: 6,
                children: [
                  for (final chip in chips)
                    _MacroActionChip(
                      key: ValueKey('macro-action-${chip.key}'),
                      label: chip.label,
                      onRemove: _isAddingComment
                          ? null
                          : () => setState(
                              () => _keptActions = _keptActions
                                  .where((k) => k != chip.key)
                                  .toList(),
                            ),
                    ),
                ],
              ),
              const SizedBox(height: 8),
            ],
            _buildComposerRow(isInternal),
          ],
        ),
      ),
    );
  }

  Widget _buildComposerRow(bool isInternal) {
    return Row(
      children: [
        IconButton(
          tooltip: 'Mention',
          icon: const Icon(LucideIcons.atSign, size: 20),
          color: AppColors.textSecondary,
          onPressed: _isAddingComment ? null : _pickMention,
        ),
        IconButton(
          tooltip: 'Saved reply',
          icon: const Icon(LucideIcons.messageSquareQuote, size: 20),
          color: AppColors.textSecondary,
          onPressed: _isAddingComment ? null : _pickMacro,
        ),
        Expanded(
          child: TextField(
            controller: _commentController,
            enabled: !_isAddingComment,
            decoration: InputDecoration(
              hintText: isInternal
                  ? 'Add an internal note…'
                  : 'Email the customer…',
              hintStyle: AppTypography.body.copyWith(
                color: AppColors.textTertiary,
              ),
              filled: true,
              fillColor: isInternal ? AppColors.warning50 : AppColors.gray100,
              contentPadding: const EdgeInsets.symmetric(
                horizontal: 16,
                vertical: 12,
              ),
              border: OutlineInputBorder(
                borderRadius: BorderRadius.circular(24),
                borderSide: BorderSide.none,
              ),
            ),
            maxLines: null,
          ),
        ),
        const SizedBox(width: 12),
        Container(
          decoration: BoxDecoration(
            color: _isAddingComment
                ? AppColors.gray400
                : (isInternal ? AppColors.warning600 : AppColors.primary600),
            shape: BoxShape.circle,
          ),
          child: IconButton(
            tooltip: 'Send comment',
            icon: _isAddingComment
                ? const SizedBox(
                    width: 20,
                    height: 20,
                    child: CircularProgressIndicator(
                      strokeWidth: 2,
                      color: Colors.white,
                    ),
                  )
                : const Icon(LucideIcons.send, color: Colors.white, size: 20),
            onPressed: _isAddingComment ? null : _addComment,
          ),
        ),
      ],
    );
  }

  Future<void> _addComment() async {
    final text = _commentController.text.trim();
    if (text.isEmpty) return;
    final isInternal = _segment == _ThreadSegment.internal;
    setState(() => _isAddingComment = true);
    final response = await ref
        .read(ticketsProvider.notifier)
        .addComment(widget.ticketId, text, isInternal: isInternal);
    if (!mounted) return;

    if (!response.success) {
      setState(() => _isAddingComment = false);
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(response.message ?? 'Failed to add comment'),
          behavior: SnackBarBehavior.floating,
          backgroundColor: AppColors.danger600,
        ),
      );
      return;
    }

    // The kept macro actions apply now that the reply is out, the order the
    // web uses: a refusal (the close approval, a merged ticket) is reported
    // after the customer has been answered, and the reply is not undone.
    final macro = _composerMacro;
    final kept = _keptActions;
    if (macro != null && kept.isNotEmpty) {
      await _applyComposerMacro(macro, kept);
      if (!mounted) return;
    }

    // The POST response already returns the fresh `comments` and
    // `internal_notes` arrays, re-fold them into the existing _detail
    // instead of refetching the whole envelope + watchers + tree (which
    // is what made the screen feel like a full reload).
    final body = response.data;
    final current = _detail;
    if (body != null && current != null) {
      final data = api.CaseCommentAttachmentResponse.fromJson(body);
      final tagged = <_TaggedCommentLocal>[
        for (final c in data.comments ?? const <api.Comment>[])
          _TaggedCommentLocal(
            comment: Comment.fromJson(c.json),
            isInternal: false,
          ),
        for (final c in data.internalNotes ?? const <api.Comment>[])
          _TaggedCommentLocal(
            comment: Comment.fromJson(c.json),
            isInternal: true,
          ),
      ];
      tagged.sort(
        (a, b) => b.comment.commentedOn.compareTo(a.comment.commentedOn),
      );

      setState(() {
        _isAddingComment = false;
        _commentController.clear();
        _detail = TicketDetailResult(
          ticketObj: current.ticketObj.copyWith(
            comments: tagged.map((t) => t.comment).toList(),
          ),
          activities: current.activities,
          emails: current.emails,
          mergedFromCases: current.mergedFromCases,
          linkedSolutions: current.linkedSolutions,
          attachments: current.attachments,
          commentPermission: current.commentPermission,
          canMerge: current.canMerge,
          approvalRule: current.approvalRule,
          internalCommentIds: tagged
              .where((t) => t.isInternal)
              .map((t) => t.comment.id)
              .toSet(),
          customFieldDefinitions: current.customFieldDefinitions,
        );
      });
    } else {
      setState(() {
        _isAddingComment = false;
        _commentController.clear();
      });
    }
  }

  Future<void> _pickMention() async {
    final users = ref.read(usersProvider);
    final picked = await showModalBottomSheet<UserLookup>(
      context: context,
      backgroundColor: AppColors.surface,
      isScrollControlled: true,
      useSafeArea: true,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (_) => DraggableScrollableSheet(
        initialChildSize: 0.6,
        minChildSize: 0.3,
        maxChildSize: 0.95,
        expand: false,
        builder: (ctx, controller) => Column(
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
              child: Text('Mention someone', style: AppTypography.h3),
            ),
            Expanded(
              child: ListView.builder(
                controller: controller,
                itemCount: users.length,
                itemBuilder: (_, i) {
                  final u = users[i];
                  return InkWell(
                    onTap: () => Navigator.pop(context, u),
                    child: Padding(
                      padding: const EdgeInsets.symmetric(
                        horizontal: 16,
                        vertical: 12,
                      ),
                      child: Row(
                        children: [
                          UserAvatar(name: u.displayName, size: AvatarSize.xs),
                          const SizedBox(width: 12),
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(
                                  u.displayName,
                                  style: AppTypography.body.copyWith(
                                    fontWeight: FontWeight.w500,
                                  ),
                                ),
                                Text(
                                  u.email,
                                  style: AppTypography.caption.copyWith(
                                    color: AppColors.textSecondary,
                                  ),
                                ),
                              ],
                            ),
                          ),
                        ],
                      ),
                    ),
                  );
                },
              ),
            ),
          ],
        ),
      ),
    );
    if (picked == null) return;

    // Backend mention regex matches `@local-part` (the slug before "@").
    // Inserting "@$local " also auto-adds them as a watcher.
    final local = picked.email.split('@').first;
    final token = '@$local ';
    final text = _commentController.text;
    final sel = _commentController.selection;
    final insertAt = sel.isValid ? sel.start : text.length;
    final next = text.replaceRange(insertAt, insertAt, token);
    _commentController.value = TextEditingValue(
      text: next,
      selection: TextSelection.collapsed(offset: insertAt + token.length),
    );
  }

  /// Insert a saved reply, expanded against this ticket.
  ///
  /// Inserted at the cursor rather than replacing the box, so a macro can be
  /// dropped into a reply already part-written. Nothing is sent: the agent
  /// still reads it and presses send, which is the point of expanding it into
  /// the composer instead of posting it.
  Future<void> _pickMacro() async {
    final pick = await showMacroPickerSheet(context, widget.ticketId);
    if (pick == null || !mounted) return;

    // A macro with no text was applied in the sheet; the ticket changed.
    if (pick.appliedSummary != null) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(pick.appliedSummary!),
          behavior: SnackBarBehavior.floating,
        ),
      );
      await _fetchDetail();
      return;
    }

    final chips = macroActionChips(pick.macro);
    setState(() {
      _composerMacro = chips.isEmpty ? null : pick.macro;
      _keptActions = chips.map((c) => c.key).toList();
    });

    final rendered = pick.text ?? '';
    if (rendered.isEmpty) return;
    final text = _commentController.text;
    final sel = _commentController.selection;
    final insertAt = sel.isValid ? sel.start : text.length;
    final insertEnd = sel.isValid ? sel.end : text.length;
    final next = text.replaceRange(insertAt, insertEnd, rendered);
    _commentController.value = TextEditingValue(
      text: next,
      selection: TextSelection.collapsed(offset: insertAt + rendered.length),
    );
  }

  /// Apply the composer macro's kept actions after a reply went out, then
  /// clear the chips and reload, since the ticket may have changed.
  Future<void> _applyComposerMacro(Macro macro, List<String> kept) async {
    final result = await applyMacro(
      macroId: macro.id,
      ticketId: widget.ticketId,
      only: kept,
    );
    if (!mounted) return;
    setState(() {
      _composerMacro = null;
      _keptActions = const [];
    });
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(
          result.error == null
              ? result.summary!
              : "Reply posted, but the macro's actions were not applied: "
                    '${result.error}',
        ),
        behavior: SnackBarBehavior.floating,
        backgroundColor: result.error == null ? null : AppColors.danger600,
      ),
    );
    await _fetchDetail();
  }
}
