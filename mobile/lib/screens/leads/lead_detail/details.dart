part of '../lead_detail_screen.dart';

mixin _LeadDetails on _LeadDetailBase {
  Widget _buildDealContent(Lead lead) {
    final rows = <Widget>[];
    if (lead.opportunityAmount != null && lead.opportunityAmount! > 0) {
      rows.add(
        _InfoRow(
          icon: LucideIcons.dollarSign,
          label: 'DEAL VALUE',
          value: _formatMoney(lead.opportunityAmount!, lead.currency),
        ),
      );
    }
    if (lead.probability != null) {
      if (rows.isNotEmpty) rows.add(const Divider(height: 24));
      rows.add(_buildProbabilityRow(lead.probability!));
    }
    if (lead.closeDate != null) {
      if (rows.isNotEmpty) rows.add(const Divider(height: 24));
      rows.add(
        _InfoRow(
          icon: LucideIcons.calendar,
          label: 'CLOSE DATE',
          value: _formatDate(lead.closeDate!),
        ),
      );
    }
    return Column(children: rows);
  }

  Widget _buildProbabilityRow(int probability) {
    final clamped = probability.clamp(0, 100);
    return Row(
      children: [
        Icon(LucideIcons.target, size: 20, color: AppColors.gray400),
        const SizedBox(width: 12),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                'PROBABILITY',
                style: AppTypography.overline.copyWith(
                  color: AppColors.textTertiary,
                  fontSize: 10,
                ),
              ),
              const SizedBox(height: 4),
              Row(
                children: [
                  Text('$probability%', style: AppTypography.body),
                  const SizedBox(width: 12),
                  Expanded(
                    child: ClipRRect(
                      borderRadius: BorderRadius.circular(3),
                      child: LinearProgressIndicator(
                        value: clamped / 100,
                        minHeight: 6,
                        backgroundColor: AppColors.gray100,
                        valueColor: AlwaysStoppedAnimation(
                          AppColors.primary600,
                        ),
                      ),
                    ),
                  ),
                ],
              ),
            ],
          ),
        ),
      ],
    );
  }

  List<Widget> _buildContactRows(Lead lead) {
    final rows = <Widget>[];
    void addRow(Widget w) {
      if (rows.isNotEmpty) rows.add(const Divider(height: 24));
      rows.add(w);
    }

    addRow(
      _InfoRow(
        icon: LucideIcons.mail,
        label: 'EMAIL',
        value: _hasEmail ? lead.email : 'Not provided',
        onTap: _hasEmail ? () => _launchEmail(lead.email) : null,
      ),
    );
    addRow(
      _InfoRow(
        icon: LucideIcons.phone,
        label: 'PHONE',
        value: _hasPhone ? lead.phone! : 'Not provided',
        onTap: _hasPhone ? () => _launchPhone(lead.phone!) : null,
      ),
    );
    if (lead.jobTitle != null && lead.jobTitle!.trim().isNotEmpty) {
      addRow(
        _InfoRow(
          icon: LucideIcons.briefcase,
          label: 'JOB TITLE',
          value: lead.jobTitle!,
        ),
      );
    }
    if (lead.website != null && lead.website!.trim().isNotEmpty) {
      addRow(
        _InfoRow(
          icon: LucideIcons.globe,
          label: 'WEBSITE',
          value: lead.website!,
          onTap: () => _launchWeb(lead.website!),
        ),
      );
    }
    if (lead.linkedinUrl != null && lead.linkedinUrl!.trim().isNotEmpty) {
      addRow(
        _InfoRow(
          icon: LucideIcons.link,
          label: 'LINKEDIN',
          value: lead.linkedinUrl!,
          onTap: () => _launchWeb(lead.linkedinUrl!),
        ),
      );
    }
    addRow(
      _InfoRow(
        icon: LucideIcons.compass,
        label: 'SOURCE',
        value: lead.source.isEmpty
            ? 'None'
            : leadSourceLabel(
                lead.source,
                shownLeadSources(ref.watch(leadSourcesProvider))?.sources ??
                    const [],
              ),
      ),
    );
    if (lead.sourceDetail.isNotEmpty) {
      addRow(
        _InfoRow(
          icon: LucideIcons.signpost,
          label: 'SUB-SOURCE',
          value: lead.sourceDetail,
        ),
      );
    }
    if (lead.sourceRef.isNotEmpty) {
      addRow(
        _InfoRow(
          icon: LucideIcons.hash,
          label: 'REFERENCE',
          value: lead.sourceRef,
        ),
      );
    }
    for (final (label, value) in campaignRows(lead.campaignTags)) {
      addRow(
        _InfoRow(
          icon: LucideIcons.megaphone,
          label: label.toUpperCase(),
          value: value,
        ),
      );
    }
    if (lead.consent case final consent?) {
      addRow(
        _InfoRow(
          icon: LucideIcons.mailCheck,
          label: 'MARKETING',
          value: consent.text,
        ),
      );
    }
    if (lead.industry != null && lead.industry!.trim().isNotEmpty) {
      addRow(
        _InfoRow(
          icon: LucideIcons.building,
          label: 'INDUSTRY',
          value: lead.industry!,
        ),
      );
    }
    addRow(
      _InfoRow(
        icon: LucideIcons.calendar,
        label: 'CREATED',
        value: _formatDate(lead.createdAt),
      ),
    );
    return rows;
  }

  Widget _buildDatesContent(Lead lead) {
    final rows = <Widget>[];
    void addRow(Widget w) {
      if (rows.isNotEmpty) rows.add(const Divider(height: 24));
      rows.add(w);
    }

    if (lead.lastContacted != null) {
      addRow(
        _InfoRow(
          icon: LucideIcons.clock,
          label: 'LAST CONTACT',
          value: _formatDate(lead.lastContacted!),
        ),
      );
    }
    if (lead.isUnanswered == true && lead.waitingSince != null) {
      final now = ref.read(clockProvider)();
      addRow(
        _InfoRow(
          icon: LucideIcons.hourglass,
          label: 'WAITING',
          value: shortElapsed(now.difference(lead.waitingSince!)),
        ),
      );
    }
    if (lead.firstResponseAt != null) {
      final elapsed = shortElapsed(
        lead.firstResponseAt!.difference(lead.createdAt),
      );
      final by = lead.firstResponseBy?.trim() ?? '';
      addRow(
        _InfoRow(
          icon: LucideIcons.timer,
          label: 'FIRST REPLY',
          value: by.isEmpty ? elapsed : '$elapsed by $by',
        ),
      );
    }
    if (lead.nextFollowUp != null) {
      addRow(
        _InfoRow(
          icon: LucideIcons.calendarClock,
          label: 'NEXT FOLLOW-UP',
          value: _formatDate(lead.nextFollowUp!),
        ),
      );
    }
    if (lead.updatedAt != null) {
      addRow(
        _InfoRow(
          icon: LucideIcons.refreshCw,
          label: 'UPDATED',
          value: _formatDate(lead.updatedAt!),
        ),
      );
    }
    return Column(children: rows);
  }

  Widget _buildAssigneesContent(Lead lead) {
    final assignees = lead.assignedTo ?? const <Map<String, dynamic>>[];
    if (assignees.isEmpty) {
      return Row(
        children: [
          Icon(LucideIcons.userX, size: 20, color: AppColors.gray400),
          const SizedBox(width: 12),
          Text(
            'Unassigned',
            style: AppTypography.body.copyWith(color: AppColors.textSecondary),
          ),
        ],
      );
    }
    return Column(
      children: [
        for (var i = 0; i < assignees.length; i++) ...[
          _buildAssigneeRow(assignees[i]),
          if (i < assignees.length - 1) const SizedBox(height: 12),
        ],
      ],
    );
  }

  Widget _buildAssigneeRow(Map<String, dynamic> a) {
    final details = api.Profile.fromJson(a).userDetails;
    String name = 'Unknown';
    String? email;
    String? pic;
    if (details != null) {
      final n = details.name?.trim();
      email = details.email?.trim();
      pic = details.profilePic?.trim();
      if (n != null && n.isNotEmpty) {
        name = n;
      } else if (email != null && email.isNotEmpty) {
        name = email.split('@').first;
      }
    }
    return Row(
      children: [
        UserAvatar(name: name, imageUrl: pic, size: AvatarSize.md),
        const SizedBox(width: 12),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                name,
                style: AppTypography.label,
                overflow: TextOverflow.ellipsis,
              ),
              if (email != null && email.isNotEmpty && email != name)
                Text(
                  email,
                  style: AppTypography.caption.copyWith(
                    color: AppColors.textSecondary,
                  ),
                  overflow: TextOverflow.ellipsis,
                ),
            ],
          ),
        ),
      ],
    );
  }

  String _formatAddress(Lead lead) {
    final parts = <String>[
      if (lead.addressLine != null && lead.addressLine!.trim().isNotEmpty)
        lead.addressLine!.trim(),
      [
        if (lead.city != null && lead.city!.trim().isNotEmpty)
          lead.city!.trim(),
        if (lead.state != null && lead.state!.trim().isNotEmpty)
          lead.state!.trim(),
        if (lead.postcode != null && lead.postcode!.trim().isNotEmpty)
          lead.postcode!.trim(),
      ].join(' '),
      if (lead.country != null && lead.country!.trim().isNotEmpty)
        lead.country!.trim(),
    ].where((p) => p.isNotEmpty).toList();
    return parts.join('\n');
  }

  String _formatMoney(double amount, String? currency) {
    final code = (currency == null || currency.isEmpty) ? 'USD' : currency;
    final prefix = switch (code) {
      'USD' => '\$',
      'EUR' => '€',
      'GBP' => '£',
      'INR' => '₹',
      'JPY' => '¥',
      _ => '',
    };
    final body = formatCompactMoney(amount);
    return prefix.isEmpty ? '$code $body' : '$prefix$body';
  }

  Future<void> _launchWeb(String url) async {
    var normalized = url.trim();
    if (!normalized.contains('://')) normalized = 'https://$normalized';
    final uri = Uri.tryParse(normalized);
    if (uri == null) return;
    await _launch(uri);
  }
}
