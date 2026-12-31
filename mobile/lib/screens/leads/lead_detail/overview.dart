part of '../lead_detail_screen.dart';

mixin _LeadOverview on _LeadDetailBase, _LeadDetails, _LeadActions {
  Widget _buildHeader() {
    final lead = _lead!;
    // Salutation only, matching `Lead.__str__` on the server, which composes
    // salutation + first + last. `title` is the lead's subject ("Website
    // Inquiry"), not an honorific, and prefixing it here turned Eric Scott
    // into "Consultation Request Eric Scott" on 21 of this org's 22 leads.
    final salutation = lead.salutation?.trim() ?? '';
    final displayName = salutation.isEmpty
        ? lead.name
        : '$salutation ${lead.name}';
    final subject = lead.title?.trim() ?? '';
    final whatsApp = whatsAppUri(lead.phoneE164, lead.firstName);

    return Container(
      decoration: BoxDecoration(
        gradient: LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: [
            AppColors.primary50,
            AppColors.primary100.withValues(alpha: 0.5),
          ],
        ),
      ),
      child: SafeArea(
        bottom: false,
        // FlexibleSpaceBar shrinks the background height as the SliverAppBar
        // collapses on scroll, wrapping the content in a non-scrollable
        // SingleChildScrollView lets it clip cleanly instead of throwing a
        // RenderFlex-overflow assertion mid-collapse.
        child: SingleChildScrollView(
          physics: const NeverScrollableScrollPhysics(),
          padding: const EdgeInsets.fromLTRB(24, 56, 24, 12),
          child: Column(
            mainAxisAlignment: MainAxisAlignment.center,
            mainAxisSize: MainAxisSize.min,
            children: [
              UserAvatar(name: lead.name, size: AvatarSize.lg),
              const SizedBox(height: 10),
              Text(
                displayName,
                style: AppTypography.h2.copyWith(color: AppColors.textPrimary),
                textAlign: TextAlign.center,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
              ),
              const SizedBox(height: 2),
              Text(
                lead.company,
                style: AppTypography.caption.copyWith(
                  color: AppColors.textSecondary,
                ),
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
              ),
              // The subject keeps its place on the screen, below the name
              // rather than inside it.
              if (subject.isNotEmpty) ...[
                const SizedBox(height: 2),
                Text(
                  subject,
                  style: AppTypography.caption.copyWith(
                    color: AppColors.textTertiary,
                  ),
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                ),
              ],
              const SizedBox(height: 10),
              // Status badge is tap-to-change so users don't have to dig
              // through the kebab for a workflow they hit constantly.
              Row(
                mainAxisAlignment: MainAxisAlignment.center,
                children: [
                  InkWell(
                    borderRadius: BorderRadius.circular(6),
                    onTap: _showStatusChange,
                    child: Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        StatusBadge.fromLeadStatus(lead.status),
                        const SizedBox(width: 2),
                        Icon(
                          LucideIcons.chevronDown,
                          size: 14,
                          color: AppColors.textTertiary,
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(width: 8),
                  _RatingChip(rating: lead.rating),
                ],
              ),
              if (_stage != null) ...[
                const SizedBox(height: 8),
                _StageLine(stage: _stage!),
              ],
              const SizedBox(height: 12),
              Row(
                children: [
                  for (final action in [
                    RoundActionButton(
                      icon: LucideIcons.phone,
                      label: 'Call',
                      enabled: _hasPhone,
                      onTap: () => _launchPhone(lead.phone),
                    ),
                    RoundActionButton(
                      icon: LucideIcons.mail,
                      label: 'Email',
                      enabled: _hasEmail,
                      onTap: () => _launchEmail(lead.email),
                    ),
                    RoundActionButton(
                      icon: LucideIcons.messageSquare,
                      label: 'Message',
                      enabled: _hasPhone,
                      onTap: () => _launchSms(lead.phone),
                    ),
                    if (whatsApp != null)
                      RoundActionButton(
                        icon: LucideIcons.messageCircle,
                        label: 'WhatsApp',
                        onTap: () => launchAndOfferLog(
                          whatsApp,
                          kind: InteractionKind.whatsapp,
                          target: _target,
                          personName: _personName,
                          mode: LaunchMode.externalApplication,
                        ),
                      ),
                  ])
                    Expanded(child: action),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _buildOverviewTab() {
    return RefreshIndicator(
      onRefresh: _fetchLead,
      child: _buildOverviewScroll(),
    );
  }

  Widget _buildOverviewScroll() {
    final lead = _lead!;
    final hasDeal =
        (lead.opportunityAmount != null && lead.opportunityAmount! > 0) ||
        lead.probability != null ||
        lead.closeDate != null;
    final hasAddress = [
      lead.addressLine,
      lead.city,
      lead.state,
      lead.postcode,
      lead.country,
    ].any((s) => s != null && s.trim().isNotEmpty);
    final hasDates =
        lead.lastContacted != null ||
        (lead.isUnanswered == true && lead.waitingSince != null) ||
        lead.firstResponseAt != null ||
        lead.nextFollowUp != null ||
        lead.updatedAt != null;

    return SingleChildScrollView(
      physics: const AlwaysScrollableScrollPhysics(),
      padding: const EdgeInsets.all(16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          RecordButtons(
            object: 'lead',
            recordId: lead.id,
            record: lead,
            onDone: _fetchLead,
          ),
          DuplicatesPanel(module: DuplicateModule.leads, recordId: lead.id),
          // Deal card, most valuable info on a lead. Shown first when present.
          if (hasDeal) ...[
            _buildCard(title: 'Deal', child: _buildDealContent(lead)),
            const SizedBox(height: 16),
          ],

          if (lead.score case final score?) ...[
            _buildCard(
              title: 'Score $score',
              child: _scoreRules.isEmpty
                  ? Text(
                      'No scoring rule fits this lead yet.',
                      style: AppTypography.caption.copyWith(
                        color: AppColors.textSecondary,
                      ),
                    )
                  : Column(
                      children: [
                        for (final rule in _scoreRules)
                          Padding(
                            padding: const EdgeInsets.symmetric(vertical: 3),
                            child: Row(
                              children: [
                                Expanded(
                                  child: Text(
                                    rule.name,
                                    style: AppTypography.body,
                                  ),
                                ),
                                const SizedBox(width: 12),
                                Text(
                                  pointsText(rule.points),
                                  style: AppTypography.label,
                                ),
                              ],
                            ),
                          ),
                      ],
                    ),
            ),
            const SizedBox(height: 16),
          ],

          // Contact Information
          _buildCard(
            title: 'Contact Information',
            child: Column(children: _buildContactRows(lead)),
          ),

          const SizedBox(height: 16),

          // Address
          if (hasAddress) ...[
            _buildCard(
              title: 'Address',
              child: _InfoRow(
                icon: LucideIcons.mapPin,
                label: 'LOCATION',
                value: _formatAddress(lead),
              ),
            ),
            const SizedBox(height: 16),
          ],

          // Dates
          if (hasDates) ...[
            _buildCard(title: 'Dates', child: _buildDatesContent(lead)),
            const SizedBox(height: 16),
          ],

          // Assigned To, render all assignees, not just the first one. The
          // backend lets a lead belong to multiple users and the count alone
          // changes who's responsible for follow-up.
          _buildCard(title: 'Assigned To', child: _buildAssigneesContent(lead)),

          const SizedBox(height: 16),

          if (CustomFieldsDisplay.shows(_customFieldDefinitions)) ...[
            _buildCard(
              title: 'Custom fields',
              child: CustomFieldsDisplay(
                definitions: _customFieldDefinitions,
                values: lead.customFieldValues,
              ),
            ),
            const SizedBox(height: 16),
          ],

          // Tags
          if (lead.tags.isNotEmpty) ...[
            _buildCard(
              title: 'Tags',
              child: Wrap(
                spacing: 8,
                runSpacing: 8,
                children: lead.tags
                    .map((tag) => LabelPill(label: tag))
                    .toList(),
              ),
            ),
            const SizedBox(height: 16),
          ],

          // Description Preview
          if (lead.description != null && lead.description!.isNotEmpty)
            _buildCard(
              title: 'Description',
              child: Text(
                lead.description!.length > 200
                    ? '${lead.description!.substring(0, 200)}…'
                    : lead.description!,
                style: AppTypography.body.copyWith(
                  color: AppColors.textSecondary,
                  height: 1.5,
                ),
              ),
            ),

          const SizedBox(height: 16),
          RelatedObjectsSection(to: 'lead', recordId: lead.id),
          const SizedBox(height: 16),
          RecordHistory(object: 'lead', recordId: lead.id, record: lead),
          PersonalDataExport(object: 'lead', recordId: lead.id),
          const SizedBox(height: 8),
        ],
      ),
    );
  }
}
