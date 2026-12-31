part of '../ticket_detail_screen.dart';

mixin _TicketFiles on _TicketDetailBase {
  /// Attachments on a ticket. `CaseDetailView` has always returned these and
  /// nothing on the phone read them, so a screenshot attached to a ticket, the
  /// single most useful thing on a support record, was invisible here.
  Widget _buildFilesTab() {
    final attachments = _detail?.attachments ?? const <Attachment>[];
    if (attachments.isEmpty) {
      return RefreshIndicator(
        onRefresh: _fetchDetail,
        child: ListView(
          physics: const AlwaysScrollableScrollPhysics(),
          children: [
            const SizedBox(height: 120),
            Center(
              child: Column(
                mainAxisAlignment: MainAxisAlignment.center,
                children: [
                  Icon(
                    LucideIcons.paperclip,
                    size: 48,
                    color: AppColors.gray400,
                  ),
                  const SizedBox(height: 16),
                  Text('No files attached', style: AppTypography.h3),
                  const SizedBox(height: 8),
                  Text(
                    _canWrite
                        ? 'Attach a screenshot, a log, or a document.'
                        : 'Nothing has been attached to this ticket.',
                    style: AppTypography.body.copyWith(
                      color: AppColors.textSecondary,
                    ),
                  ),
                  if (_canWrite) ...[
                    const SizedBox(height: 12),
                    AttachFileButton(
                      isUploading: _isUploadingAttachment,
                      onPressed: _pickAndUploadAttachment,
                    ),
                  ],
                ],
              ),
            ),
          ],
        ),
      );
    }
    return RefreshIndicator(
      onRefresh: _fetchDetail,
      child: ListView.separated(
        physics: const AlwaysScrollableScrollPhysics(),
        padding: const EdgeInsets.fromLTRB(16, 16, 16, 32),
        itemCount: attachments.length + (_canWrite ? 1 : 0),
        separatorBuilder: (_, _) => const SizedBox(height: 8),
        itemBuilder: (context, index) => index == attachments.length
            ? Align(
                alignment: Alignment.centerLeft,
                child: AttachFileButton(
                  isUploading: _isUploadingAttachment,
                  onPressed: _pickAndUploadAttachment,
                ),
              )
            : AttachmentTile(
                attachment: attachments[index],
                onOpen: _openAttachment,
              ),
      ),
    );
  }

  /// Download an attachment through the API, with the token attached. See the
  /// note on `Attachment.filePath` for why the stored path is not a URL.
  Future<void> _openAttachment(Attachment attachment) async {
    if (!attachment.hasFile) {
      _snack('That attachment has no file.');
      return;
    }
    final result = await downloadAttachment(
      url: ApiConfig.attachmentDownload(attachment.id),
      fileName: attachment.fileName,
    );
    if (!mounted || result.success) return;
    _snack(result.error ?? 'Could not download that file.');
  }

  /// Attach a file to this ticket.
  Future<void> _pickAndUploadAttachment() async {
    if (_isUploadingAttachment || _detail == null) return;
    setState(() => _isUploadingAttachment = true);

    final result = await pickAndUploadAttachment(
      target: AttachmentTarget.ticket,
      recordId: widget.ticketId,
    );

    if (!mounted) return;
    setState(() => _isUploadingAttachment = false);

    if (result.cancelled) return;
    if (!result.succeeded) {
      _snack(result.error!);
      return;
    }

    final attachmentsData = api.CaseCommentAttachmentResponse.fromJson(
      result.data ?? const {},
    ).attachments;
    if (attachmentsData != null && _detail != null) {
      setState(() {
        _detail = _detail!.copyWith(
          attachments: [
            for (final a in attachmentsData) Attachment.fromJson(a.json),
          ],
        );
      });
    } else {
      await _fetchDetail();
    }
  }

  Widget _buildActivityTab() {
    final activities = _detail?.activities ?? [];
    if (activities.isEmpty) {
      return const Center(
        child: EmptyState(
          icon: LucideIcons.clock,
          title: 'No activity yet',
          description: 'Status changes and assignments will appear here',
        ),
      );
    }
    return ListView.builder(
      padding: const EdgeInsets.all(16),
      itemCount: activities.length,
      itemBuilder: (context, i) {
        final a = activities[i];
        return _ActivityTile(activity: a);
      },
    );
  }
}
