part of '../lead_detail_screen.dart';

mixin _LeadActions on _LeadDetailBase {
  void _showMoreOptions() {
    final isConverted = _lead!.status == LeadStatus.converted;
    // The server's delete rule for this user (`can_delete` on the detail
    // response): an assignee who did not create the lead is not offered it.
    final canDelete = _canDelete;
    showModalBottomSheet(
      context: context,
      backgroundColor: AppColors.surface,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (context) => SafeArea(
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
            ListTile(
              leading: const Icon(LucideIcons.users),
              title: const Text('Assign Users'),
              onTap: () {
                Navigator.pop(context);
                _showAssignSheet();
              },
            ),
            ListTile(
              leading: const Icon(LucideIcons.tags),
              title: const Text('Edit Tags'),
              onTap: () {
                Navigator.pop(context);
                _showTagsSheet();
              },
            ),
            ListTile(
              leading: const Icon(LucideIcons.calendarClock),
              title: const Text('Set Follow-up'),
              onTap: () {
                Navigator.pop(context);
                _pickFollowUpDate();
              },
            ),
            ListTile(
              leading: const Icon(LucideIcons.share2),
              title: const Text('Share'),
              onTap: () {
                Navigator.pop(context);
                _shareLead();
              },
            ),
            if (!isConverted)
              ListTile(
                leading: Icon(
                  LucideIcons.gitBranch,
                  color: AppColors.success600,
                ),
                title: Text(
                  'Convert Lead',
                  style: TextStyle(color: AppColors.success700),
                ),
                onTap: () {
                  Navigator.pop(context);
                  _confirmConvert();
                },
              ),
            if (canDelete)
              ListTile(
                leading: Icon(LucideIcons.trash2, color: AppColors.danger600),
                title: Text(
                  'Delete Lead',
                  style: TextStyle(color: AppColors.danger600),
                ),
                onTap: () {
                  Navigator.pop(context);
                  _confirmDelete();
                },
              ),
            const SizedBox(height: 16),
          ],
        ),
      ),
    );
  }

  Future<void> _showAssignSheet() async {
    if (_assignableUsers.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text('No assignable users available'),
          behavior: SnackBarBehavior.floating,
        ),
      );
      return;
    }
    final selected = Set<String>.from(_lead!.assignedToIds);
    final saved = await showModalBottomSheet<Set<String>>(
      context: context,
      isScrollControlled: true,
      useSafeArea: true,
      backgroundColor: AppColors.surface,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (sheetContext) {
        return _MultiSelectSheet<AssignableUser>(
          title: 'Assign Users',
          items: _assignableUsers,
          initialSelected: selected,
          idOf: (u) => u.id,
          labelOf: (u) => u.label,
          subtitleOf: (u) => null,
          leadingOf: (u) => UserAvatar(
            name: u.label,
            imageUrl: u.profilePic,
            size: AvatarSize.xs,
          ),
        );
      },
    );
    if (saved == null) return;
    await _patchLead({
      'assigned_to': saved.toList(),
    }, successMessage: 'Assignees updated');
  }

  Future<void> _showTagsSheet() async {
    final tags = await loadLookup(ref, tagsLookupProvider);
    if (!mounted) return;
    if (tags == null || tags.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(
            tags == null
                ? 'Could not load the tags. Try again.'
                : 'No tags defined for this org',
          ),
          behavior: SnackBarBehavior.floating,
        ),
      );
      return;
    }
    final selected = Set<String>.from(_lead!.tagIds);
    final saved = await showModalBottomSheet<Set<String>>(
      context: context,
      isScrollControlled: true,
      useSafeArea: true,
      backgroundColor: AppColors.surface,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (sheetContext) {
        return _MultiSelectSheet<TagLookup>(
          title: 'Edit Tags',
          items: tags,
          initialSelected: selected,
          idOf: (t) => t.id,
          labelOf: (t) => t.name,
          subtitleOf: (t) => null,
          leadingOf: (_) =>
              Icon(LucideIcons.tag, size: 14, color: AppColors.gray500),
        );
      },
    );
    if (saved == null) return;
    await _patchLead({'tags': saved.toList()}, successMessage: 'Tags updated');
  }

  Future<void> _pickFollowUpDate() async {
    // The org's day: a week from the org's today, and never before it.
    final now = orgToday();
    final initial =
        _lead!.nextFollowUp ?? DateTime(now.year, now.month, now.day + 7);
    final picked = await showDatePicker(
      context: context,
      initialDate: initial.isBefore(now) ? now : initial,
      firstDate: DateTime(now.year - 1),
      lastDate: DateTime(now.year + 3),
      helpText: 'Set next follow-up',
    );
    if (picked == null) return;
    final iso =
        '${picked.year.toString().padLeft(4, '0')}-${picked.month.toString().padLeft(2, '0')}-${picked.day.toString().padLeft(2, '0')}';
    await _patchLead({
      'next_follow_up': iso,
    }, successMessage: 'Follow-up set for ${_formatDate(picked)}');
  }

  Future<void> _shareLead() async {
    final lead = _lead!;
    // No share_plus dep, copy a useful text block to the clipboard. The user
    // can paste it anywhere (email, Slack, notes).
    final summary = [
      lead.name,
      if (lead.companyName.isNotEmpty) lead.companyName,
      if (lead.jobTitle != null && lead.jobTitle!.isNotEmpty) lead.jobTitle,
      if (_hasEmail) lead.email,
      if (_hasPhone) lead.phone,
    ].whereType<String>().join('\n');
    await Clipboard.setData(ClipboardData(text: summary));
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      const SnackBar(
        content: Text('Lead details copied to clipboard'),
        behavior: SnackBarBehavior.floating,
      ),
    );
  }

  void _confirmConvert() {
    showDialog(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: const Text('Convert Lead?'),
        content: Text(
          ref.read(moduleOnProvider('deals'))
              ? 'This creates an Account, Contact, and Opportunity from this '
                    'lead, then marks the lead as converted. This cannot be '
                    'undone from the app.'
              : 'This creates an Account and a Contact from this lead, then '
                    'marks the lead as converted. This cannot be undone from '
                    'the app.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(dialogContext),
            child: const Text('Cancel'),
          ),
          TextButton(
            onPressed: () async {
              Navigator.pop(dialogContext);
              await _convertLead();
            },
            child: Text(
              'Convert',
              style: TextStyle(color: AppColors.success700),
            ),
          ),
        ],
      ),
    );
  }

  Future<void> _convertLead() async {
    final response = await ref
        .read(leadsProvider.notifier)
        .updateLeadStatus(_lead!.id, LeadStatus.converted);
    if (!mounted) return;
    if (response.success) {
      await _fetchLead();
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text('Lead converted'),
          behavior: SnackBarBehavior.floating,
        ),
      );
    } else {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(response.message ?? 'Failed to convert lead'),
          behavior: SnackBarBehavior.floating,
          backgroundColor: AppColors.danger600,
        ),
      );
    }
  }

  Future<void> _patchLead(
    Map<String, dynamic> body, {
    required String successMessage,
  }) async {
    final response = await ref
        .read(leadsProvider.notifier)
        .updateLead(_lead!.id, body);
    if (!mounted) return;
    if (response.success) {
      await _fetchLead();
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(successMessage),
          behavior: SnackBarBehavior.floating,
        ),
      );
    } else {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(response.message ?? 'Update failed'),
          behavior: SnackBarBehavior.floating,
          backgroundColor: AppColors.danger600,
        ),
      );
    }
  }

  void _showStatusChange() {
    showModalBottomSheet(
      context: context,
      backgroundColor: AppColors.surface,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (context) => SafeArea(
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
              child: Text('Change Status', style: AppTypography.h3),
            ),
            ...LeadStatus.values.map(
              (status) => ListTile(
                leading: Container(
                  width: 12,
                  height: 12,
                  decoration: BoxDecoration(
                    color: _getStatusColor(status),
                    shape: BoxShape.circle,
                  ),
                ),
                title: Text(status.displayName),
                trailing: _lead!.status == status
                    ? Icon(LucideIcons.check, color: AppColors.primary600)
                    : null,
                onTap: () async {
                  Navigator.pop(context);
                  if (_lead!.status == status) return;

                  final messenger = ScaffoldMessenger.of(context);
                  final response = await ref
                      .read(leadsProvider.notifier)
                      .updateLeadStatus(_lead!.id, status);

                  if (mounted) {
                    if (response.success) {
                      setState(() {
                        _lead = _lead!.copyWith(status: status);
                      });
                      messenger.showSnackBar(
                        SnackBar(
                          content: Text(
                            'Status changed to ${status.displayName}',
                          ),
                          behavior: SnackBarBehavior.floating,
                        ),
                      );
                    } else {
                      messenger.showSnackBar(
                        SnackBar(
                          content: Text(
                            response.message ?? 'Failed to update status',
                          ),
                          behavior: SnackBarBehavior.floating,
                          backgroundColor: AppColors.danger600,
                        ),
                      );
                    }
                  }
                },
              ),
            ),
            const SizedBox(height: 16),
          ],
        ),
      ),
    );
  }

  void _confirmDelete() {
    showDialog(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: const Text('Delete Lead?'),
        content: const Text(
          'You can restore it from the recycle bin within 30 days.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(dialogContext),
            child: const Text('Cancel'),
          ),
          TextButton(
            onPressed: () async {
              Navigator.pop(dialogContext);
              await _deleteLead();
            },
            child: Text('Delete', style: TextStyle(color: AppColors.danger600)),
          ),
        ],
      ),
    );
  }

  Future<void> _deleteLead() async {
    final response = await ref
        .read(leadsProvider.notifier)
        .deleteLead(widget.leadId);

    if (mounted) {
      if (response.success) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text('Lead deleted'),
            behavior: SnackBarBehavior.floating,
          ),
        );
        context.pop();
      } else {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text(response.message ?? 'Failed to delete lead'),
            behavior: SnackBarBehavior.floating,
            backgroundColor: AppColors.danger600,
          ),
        );
      }
    }
  }
}
