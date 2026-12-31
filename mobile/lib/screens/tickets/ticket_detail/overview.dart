part of '../ticket_detail_screen.dart';

mixin _TicketOverview on _TicketDetailBase, _TicketLinks {
  Widget _buildHeaderStrip(Ticket c) {
    return Container(
      width: double.infinity,
      color: AppColors.surfaceDim,
      padding: const EdgeInsets.fromLTRB(16, 12, 16, 12),
      child: Wrap(
        spacing: 8,
        runSpacing: 6,
        crossAxisAlignment: WrapCrossAlignment.center,
        children: [
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
            decoration: BoxDecoration(
              color: c.status.color.withValues(alpha: 0.12),
              borderRadius: BorderRadius.circular(6),
            ),
            child: Text(
              c.status.label,
              style: AppTypography.caption.copyWith(
                color: c.status.color,
                fontWeight: FontWeight.w600,
              ),
            ),
          ),
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
            decoration: BoxDecoration(
              color: c.priority.color.withValues(alpha: 0.12),
              borderRadius: BorderRadius.circular(6),
            ),
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                Icon(LucideIcons.flag, size: 12, color: c.priority.color),
                const SizedBox(width: 4),
                Text(
                  c.priority.label,
                  style: AppTypography.caption.copyWith(
                    color: c.priority.color,
                    fontWeight: FontWeight.w600,
                  ),
                ),
              ],
            ),
          ),
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
            decoration: BoxDecoration(
              color: AppColors.gray100,
              borderRadius: BorderRadius.circular(6),
            ),
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                Icon(
                  c.ticketType.icon,
                  size: 12,
                  color: AppColors.textSecondary,
                ),
                const SizedBox(width: 4),
                Text(
                  c.ticketType.label,
                  style: AppTypography.caption.copyWith(
                    color: AppColors.textSecondary,
                    fontWeight: FontWeight.w600,
                  ),
                ),
              ],
            ),
          ),
          if (c.isFirstResponseSlaBreached)
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
              decoration: BoxDecoration(
                color: AppColors.danger100,
                borderRadius: BorderRadius.circular(6),
              ),
              child: Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Icon(
                    LucideIcons.alertTriangle,
                    size: 12,
                    color: AppColors.danger600,
                  ),
                  const SizedBox(width: 4),
                  Text(
                    'SLA breached',
                    style: AppTypography.caption.copyWith(
                      color: AppColors.danger600,
                      fontWeight: FontWeight.w600,
                    ),
                  ),
                ],
              ),
            ),
        ],
      ),
    );
  }

  Widget _buildOverview(Ticket c) {
    final customFieldDefinitions =
        _detail?.customFieldDefinitions ?? const <CustomFieldDefinition>[];
    return SingleChildScrollView(
      padding: const EdgeInsets.all(16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          RecordButtons(
            object: 'ticket',
            recordId: c.id,
            record: c,
            onDone: _fetchDetail,
          ),
          TicketPropertiesCard(
            ticket: c,
            watcherCount: _watchers?.count,
            isWatching: _watchers?.isCurrentUserWatching ?? false,
          ),
          if ((_detail?.mergedFromCases ?? const []).isNotEmpty) ...[
            const SizedBox(height: 16),
            _buildMergedFromCard(_detail!.mergedFromCases),
          ],
          if (_shouldShowTree(c)) ...[
            const SizedBox(height: 16),
            _buildTreeCard(c),
          ],
          if (ref.watch(moduleOnProvider('timesheet'))) ...[
            const SizedBox(height: 16),
            TicketTimePanel(
              ticketId: c.id,
              canLogTime: _canWrite,
              accountId: c.accountId,
            ),
          ],
          const SizedBox(height: 16),
          if (ref.watch(moduleOnProvider('knowledge_base')))
            TicketSolutionsPanel(
              ticketId: c.id,
              linked: _detail?.linkedSolutions ?? const [],
              onChanged: _fetchDetail,
              canEdit: _canWrite,
            ),
          TicketApprovalPanel(
            ticketId: c.id,
            approvalRule: _detail?.approvalRule,
            canWrite: _canWrite,
            isOpen: openTicketStatuses.contains(c.status),
          ),
          const SizedBox(height: 16),
          _card(
            title: 'Ticket Information',
            child: Column(
              children: [
                _InfoRow(
                  icon: LucideIcons.fileText,
                  label: 'NAME',
                  value: c.name,
                ),
                const Divider(height: 24),
                _InfoRow(
                  icon: LucideIcons.building2,
                  label: 'ACCOUNT',
                  value: c.accountName ?? 'No account linked',
                ),
                const Divider(height: 24),
                _InfoRow(
                  icon: LucideIcons.calendar,
                  label: 'CREATED',
                  value: _formatDate(c.createdAt),
                ),
                if (c.closedOn != null) ...[
                  const Divider(height: 24),
                  _InfoRow(
                    icon: LucideIcons.checkCircle,
                    label: 'CLOSED',
                    value: _formatDate(c.closedOn!),
                  ),
                ],
              ],
            ),
          ),
          const SizedBox(height: 16),
          _card(
            title: 'Assigned To',
            child: Row(
              children: [
                UserAvatar(name: c.assignedToName, size: AvatarSize.md),
                const SizedBox(width: 12),
                Expanded(
                  child: Text(c.assignedToName, style: AppTypography.label),
                ),
              ],
            ),
          ),
          if (c.contactNames.isNotEmpty) ...[
            const SizedBox(height: 16),
            _card(
              title: c.contactNames.length == 1
                  ? 'Reported by'
                  : '${c.contactNames.length} people on this ticket',
              child: Column(
                children: [
                  for (final name in c.contactNames)
                    Padding(
                      padding: const EdgeInsets.only(bottom: 8),
                      child: Row(
                        children: [
                          UserAvatar(name: name, size: AvatarSize.sm),
                          const SizedBox(width: 12),
                          Expanded(
                            child: Text(name, style: AppTypography.label),
                          ),
                        ],
                      ),
                    ),
                ],
              ),
            ),
          ],
          if (CustomFieldsDisplay.shows(customFieldDefinitions)) ...[
            const SizedBox(height: 16),
            _card(
              title: 'Custom fields',
              child: CustomFieldsDisplay(
                definitions: customFieldDefinitions,
                values: c.customFields,
              ),
            ),
          ],
          if (c.description != null && c.description!.isNotEmpty) ...[
            const SizedBox(height: 16),
            _card(
              title: 'Description',
              child: Text(
                c.description!,
                style: AppTypography.body.copyWith(
                  color: AppColors.textSecondary,
                  height: 1.5,
                ),
              ),
            ),
          ],
          // The account's other open tickets. Empty when the ticket has no
          // account, or when it is the only one open, so the card appears only
          // when it has something to say.
          if (_alsoOpen.isNotEmpty) ...[
            const SizedBox(height: 16),
            _card(
              title: 'Also open on ${c.accountName ?? 'this account'}',
              child: Column(
                children: [
                  for (final sibling in _alsoOpen)
                    _AlsoOpenRow(
                      ticket: sibling,
                      // Same literal every other jump to a ticket uses in
                      // this file; there is no builder on AppRoutes for it.
                      onTap: () => context.push('/tickets/${sibling.id}'),
                    ),
                ],
              ),
            ),
          ],
          const SizedBox(height: 16),
          RelatedObjectsSection(to: 'ticket', recordId: c.id),
          const SizedBox(height: 16),
          RecordHistory(object: 'ticket', recordId: c.id, record: c),
          const SizedBox(height: 84),
        ],
      ),
    );
  }
}
