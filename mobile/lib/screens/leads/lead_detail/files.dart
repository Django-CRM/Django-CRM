part of '../lead_detail_screen.dart';

mixin _LeadFiles on _LeadDetailBase {
  Widget _buildFilesTab() {
    final attachments = _lead!.attachments;
    if (attachments.isEmpty) {
      return RefreshIndicator(
        onRefresh: _fetchLead,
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
                  // This used to read "Attachments uploaded from the web
                  // appear here", which was true and was the whole problem.
                  Text(
                    'Attach a document, a business card, or a photo.',
                    style: AppTypography.body.copyWith(
                      color: AppColors.textSecondary,
                    ),
                  ),
                  const SizedBox(height: 12),
                  AttachFileButton(
                    isUploading: _isUploadingAttachment,
                    onPressed: _pickAndUploadAttachment,
                  ),
                ],
              ),
            ),
          ],
        ),
      );
    }
    return RefreshIndicator(
      onRefresh: _fetchLead,
      child: ListView.separated(
        physics: const AlwaysScrollableScrollPhysics(),
        padding: const EdgeInsets.fromLTRB(16, 16, 16, 32),
        itemCount: attachments.length + 1,
        separatorBuilder: (_, _) => const SizedBox(height: 8),
        itemBuilder: (context, index) => index == attachments.length
            ? Align(
                alignment: Alignment.centerLeft,
                child: AttachFileButton(
                  isUploading: _isUploadingAttachment,
                  onPressed: _pickAndUploadAttachment,
                ),
              )
            : AttachmentTile(attachment: attachments[index], onOpen: _openFile),
      ),
    );
  }

  /// Attach a file to this lead.
  ///
  /// The lead detail POST answers with the refreshed `attachments` array, so
  /// the tab updates without a refetch.
  Future<void> _pickAndUploadAttachment() async {
    if (_isUploadingAttachment || _lead == null) return;
    setState(() => _isUploadingAttachment = true);

    final result = await pickAndUploadAttachment(
      target: AttachmentTarget.lead,
      recordId: widget.leadId,
    );

    if (!mounted) return;
    setState(() => _isUploadingAttachment = false);

    if (result.cancelled) return;
    if (!result.succeeded) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(result.error!),
          behavior: SnackBarBehavior.floating,
          backgroundColor: AppColors.danger600,
        ),
      );
      return;
    }

    final attachmentsData = api.LeadCommentAttachmentResponse.fromJson(
      result.data ?? const {},
    ).attachments;
    if (attachmentsData != null && _lead != null) {
      setState(() {
        _lead = _lead!.copyWith(
          attachments: [
            for (final a in attachmentsData) Attachment.fromJson(a.json),
          ],
        );
      });
    } else {
      await _fetchLead();
    }
  }

  /// Download an attachment through the API, with the token attached. See the
  /// note on `Attachment.filePath` for why the stored path is not a URL.
  Future<void> _openFile(Attachment a) async {
    if (!a.hasFile) {
      _snackBar('That attachment has no file.');
      return;
    }
    final result = await downloadAttachment(
      url: ApiConfig.attachmentDownload(a.id),
      fileName: a.fileName,
    );
    if (!mounted || result.success) return;
    _snackBar(result.error ?? 'Could not download that file.');
  }
}
