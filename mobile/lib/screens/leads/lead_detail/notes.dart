part of '../lead_detail_screen.dart';

mixin _LeadNotes on _LeadDetailBase {
  Widget _buildTimelineTab() {
    final interactions = ref.watch(recordInteractionsProvider(_target)).value;
    final events = _buildTimelineEvents(interactions);
    return RefreshIndicator(
      onRefresh: _fetchLead,
      child: ListView.builder(
        physics: const AlwaysScrollableScrollPhysics(),
        padding: const EdgeInsets.fromLTRB(16, 16, 16, 32),
        itemCount: events.length + 1,
        itemBuilder: (context, index) {
          if (index == 0) {
            return InteractionsBar(
              answer: interactions,
              onLog: () async {
                if (await logActivity(context, ref, _target)) _fetchLead();
              },
            );
          }
          return TimelineEventRow(
            event: events[index - 1],
            isLast: index == events.length,
          );
        },
      ),
    );
  }

  /// Comments, files, logged interactions and enquiries, and the lead's
  /// creation, newest first.
  List<TimelineEvent> _buildTimelineEvents(RecordInteractions? interactions) {
    final lead = _lead!;
    final events = <TimelineEvent>[
      for (final c in lead.comments)
        TimelineEvent(
          icon: LucideIcons.messageSquare,
          tint: AppColors.primary600,
          ts: c.commentedOn,
          actor: c.authorName,
          summary: 'commented',
          body: c.comment,
        ),
      for (final a in lead.attachments)
        if (a.createdAt != null)
          TimelineEvent(
            icon: LucideIcons.paperclip,
            tint: AppColors.warning600,
            ts: a.createdAt!,
            actor: a.createdBy ?? '',
            summary: 'uploaded ${a.fileName}',
          ),
      for (final i in interactions?.items ?? const <Interaction>[])
        TimelineEvent.interaction(i),
      TimelineEvent(
        icon: LucideIcons.sparkles,
        tint: AppColors.success600,
        ts: lead.createdAt,
        actor: '',
        summary: 'Lead created',
      ),
    ]..sort((a, b) => b.ts.compareTo(a.ts));
    return events;
  }

  Widget _buildNotesTab() {
    final comments = _lead!.comments;

    return Column(
      children: [
        Expanded(
          child: comments.isEmpty
              ? const EmptyState(
                  icon: LucideIcons.fileText,
                  title: 'No notes yet',
                  description: 'Add a note to keep track of important details',
                )
              : ListView.builder(
                  padding: const EdgeInsets.all(16),
                  itemCount: comments.length,
                  itemBuilder: (context, index) {
                    final comment = comments[index];
                    // Backend rule (LeadCommentView): only the author or an
                    // org admin can edit/delete. The comment's commented_by
                    // serializer exposes user_details.email, which we match
                    // against the authenticated user's email.
                    final currentEmail = ref
                        .watch(currentUserProvider)
                        ?.email
                        .toLowerCase();
                    final isAdmin = ref.watch(isOrgAdminProvider);
                    final isAuthor =
                        currentEmail != null &&
                        comment.commentedByEmail?.toLowerCase() == currentEmail;
                    final canModify = isAuthor || isAdmin;
                    return _NoteCard(
                      text: comment.comment,
                      author: comment.authorName,
                      timestamp: comment.commentedOn,
                      onEdit: canModify
                          ? () => _editComment(comment.id, comment.comment)
                          : null,
                      onDelete: canModify
                          ? () => _deleteComment(comment.id)
                          : null,
                    );
                  },
                ),
        ),

        // Add Note Input
        Container(
          padding: const EdgeInsets.all(16),
          decoration: BoxDecoration(
            color: AppColors.surface,
            border: Border(top: BorderSide(color: AppColors.border)),
          ),
          child: SafeArea(
            child: Row(
              children: [
                Expanded(
                  child: TextField(
                    controller: _noteController,
                    enabled: !_isAddingNote,
                    decoration: InputDecoration(
                      hintText: 'Add a note...',
                      hintStyle: AppTypography.body.copyWith(
                        color: AppColors.textTertiary,
                      ),
                      filled: true,
                      fillColor: AppColors.gray100,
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
                    color: _isAddingNote
                        ? AppColors.gray400
                        : AppColors.primary600,
                    shape: BoxShape.circle,
                  ),
                  child: IconButton(
                    tooltip: 'Send note',
                    icon: _isAddingNote
                        ? const SizedBox(
                            width: 20,
                            height: 20,
                            child: CircularProgressIndicator(
                              strokeWidth: 2,
                              color: Colors.white,
                            ),
                          )
                        : const Icon(
                            LucideIcons.send,
                            color: Colors.white,
                            size: 20,
                          ),
                    onPressed: _isAddingNote ? null : _addComment,
                  ),
                ),
              ],
            ),
          ),
        ),
      ],
    );
  }

  Future<void> _addComment() async {
    final text = _noteController.text.trim();
    if (text.isEmpty) return;

    setState(() => _isAddingNote = true);

    final response = await ref
        .read(leadsProvider.notifier)
        .addComment(widget.leadId, text);

    if (!mounted) return;
    setState(() => _isAddingNote = false);

    if (!response.success) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(response.message ?? 'Failed to add note'),
          behavior: SnackBarBehavior.floating,
          backgroundColor: AppColors.danger600,
        ),
      );
      return;
    }

    _noteController.clear();

    // The POST returns the updated comments list, use it directly instead
    // of refetching. The previous refetch path could silently fail (provider
    // catches and returns null on any parse error), leaving the new comment
    // invisible even though the server saved it.
    final commentsData = api.LeadCommentAttachmentResponse.fromJson(
      response.data ?? const {},
    ).comments;
    if (_lead != null && commentsData != null) {
      final newComments = [
        for (final c in commentsData) Comment.fromJson(c.json),
      ];
      setState(() {
        _lead = _lead!.copyWith(comments: newComments);
      });
    } else {
      // Response missing comments (shouldn't happen), fall back to refetch
      // so the user doesn't end up staring at stale data.
      await _fetchLead();
    }

    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      const SnackBar(
        content: Text('Note added'),
        behavior: SnackBarBehavior.floating,
      ),
    );
  }

  Future<void> _editComment(String commentId, String currentText) async {
    final newText = await showDialog<String>(
      context: context,
      builder: (context) => _EditNoteDialog(initialText: currentText),
    );

    if (newText == null || newText.isEmpty || newText == currentText.trim()) {
      return;
    }

    final response = await ref
        .read(leadsProvider.notifier)
        .updateComment(commentId, newText);

    if (!mounted) return;
    if (!response.success) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(response.message ?? 'Failed to update note'),
          behavior: SnackBarBehavior.floating,
          backgroundColor: AppColors.danger600,
        ),
      );
      return;
    }

    // PATCH returns only {error, message}, patch the comment locally.
    if (_lead != null) {
      final updated = _lead!.comments.map((c) {
        return c.id == commentId
            ? Comment(
                id: c.id,
                comment: newText,
                commentedOn: c.commentedOn,
                commentedById: c.commentedById,
                commentedByName: c.commentedByName,
                commentedByEmail: c.commentedByEmail,
              )
            : c;
      }).toList();
      setState(() {
        _lead = _lead!.copyWith(comments: updated);
      });
    }

    ScaffoldMessenger.of(context).showSnackBar(
      const SnackBar(
        content: Text('Note updated'),
        behavior: SnackBarBehavior.floating,
      ),
    );
  }

  Future<void> _deleteComment(String commentId) async {
    final response = await ref
        .read(leadsProvider.notifier)
        .deleteComment(commentId);

    if (!mounted) return;
    if (!response.success) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(response.message ?? 'Failed to delete note'),
          behavior: SnackBarBehavior.floating,
          backgroundColor: AppColors.danger600,
        ),
      );
      return;
    }

    // DELETE returns only {error, message}, remove locally.
    if (_lead != null) {
      final filtered = _lead!.comments.where((c) => c.id != commentId).toList();
      setState(() {
        _lead = _lead!.copyWith(comments: filtered);
      });
    }

    ScaffoldMessenger.of(context).showSnackBar(
      const SnackBar(
        content: Text('Note deleted'),
        behavior: SnackBarBehavior.floating,
      ),
    );
  }
}
