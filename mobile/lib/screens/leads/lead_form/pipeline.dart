part of '../lead_form_screen.dart';

mixin _LeadFormPipeline on _LeadFormBase, _LeadFormPickers {
  Widget _buildPipelineSection() {
    return Column(
      key: _pipelineSectionKey,
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        _PickerField(
          label: 'Status',
          value: _status.displayName,
          leading: Icon(_statusIcon(_status), size: 20, color: _status.color),
          onTap: _isLoading ? null : _showStatusPicker,
        ),
        const SizedBox(height: 16),
        _PickerField(
          label: 'Source',
          value: _source.isEmpty ? 'None' : _sourceLabel,
          leading: Icon(
            LucideIcons.compass,
            size: 20,
            color: AppColors.textSecondary,
          ),
          onTap: _isLoading ? null : _showSourcePicker,
        ),
        const SizedBox(height: 16),
        if (_showsSourceDetail) ...[
          FloatingLabelInput(
            label: 'Sub-source (Optional)',
            hint: 'Spring open day',
            controller: _sourceDetailController,
            maxLength: 100,
            textInputAction: TextInputAction.next,
          ),
          const SizedBox(height: 16),
          FloatingLabelInput(
            label: 'Reference (Optional)',
            hint: 'An ad or listing id',
            controller: _sourceRefController,
            maxLength: 255,
            textInputAction: TextInputAction.next,
          ),
          const SizedBox(height: 16),
        ],
        if (!widget.isEditMode || _existingLead?.consent != null) ...[
          MarketingConsentField(
            value: _consent,
            onChanged: _isLoading
                ? null
                : (value) => setState(() => _consent = value),
          ),
          const SizedBox(height: 16),
        ],
        Text(
          'Rating',
          style: AppTypography.caption.copyWith(color: AppColors.textSecondary),
        ),
        const SizedBox(height: 8),
        _buildRatingSelector(),
        const SizedBox(height: 16),
        Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Expanded(
              flex: 3,
              child: FloatingLabelInput(
                key: _opportunityAmountKey,
                label: 'Estimated Value',
                hint: '0.00',
                controller: _opportunityAmountController,
                prefixIcon: LucideIcons.dollarSign,
                keyboardType: const TextInputType.numberWithOptions(
                  decimal: true,
                ),
                inputFormatters: [
                  FilteringTextInputFormatter.allow(RegExp(r'[0-9.]')),
                ],
                textInputAction: TextInputAction.next,
                validator: (value) {
                  final v = (value ?? '').trim();
                  if (v.isEmpty) return null;
                  final parsed = double.tryParse(v);
                  if (parsed == null) return 'Enter a number';
                  if (parsed < 0) return 'Must be ≥ 0';
                  return null;
                },
              ),
            ),
            const SizedBox(width: 12),
            Expanded(
              flex: 2,
              child: _PickerField(
                label: 'Currency',
                value: _currency ?? 'Select',
                onTap: _isLoading ? null : _showCurrencyPicker,
              ),
            ),
          ],
        ),
        const SizedBox(height: 16),
        Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Expanded(
              child: FloatingLabelInput(
                key: _probabilityKey,
                label: 'Probability %',
                hint: '0-100',
                controller: _probabilityController,
                prefixIcon: LucideIcons.percent,
                keyboardType: TextInputType.number,
                inputFormatters: [FilteringTextInputFormatter.digitsOnly],
                maxLength: 3,
                textInputAction: TextInputAction.next,
                validator: (value) {
                  final v = (value ?? '').trim();
                  if (v.isEmpty) return null;
                  final parsed = int.tryParse(v);
                  if (parsed == null) return 'Enter a number';
                  if (parsed < 0 || parsed > 100) return '0-100';
                  return null;
                },
              ),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: _DateField(
                label: 'Close Date',
                value: _closeDate,
                onTap: _isLoading
                    ? null
                    : () => _pickDate(
                        initial: _closeDate,
                        onSelect: (d) => setState(() => _closeDate = d),
                      ),
                onClear: _closeDate == null || _isLoading
                    ? null
                    : () => setState(() => _closeDate = null),
              ),
            ),
          ],
        ),
      ],
    );
  }

  Widget _buildActivitySection() {
    return Row(
      key: _activitySectionKey,
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Expanded(
          child: _DateField(
            label: 'Last Contacted',
            value: _lastContacted,
            onTap: _isLoading
                ? null
                : () => _pickDate(
                    initial: _lastContacted,
                    onSelect: (d) => setState(() => _lastContacted = d),
                    lastDate: orgToday(),
                  ),
            onClear: _lastContacted == null || _isLoading
                ? null
                : () => setState(() => _lastContacted = null),
          ),
        ),
        const SizedBox(width: 12),
        Expanded(
          child: _DateField(
            label: 'Next Follow-up',
            value: _nextFollowUp,
            onTap: _isLoading
                ? null
                : () => _pickDate(
                    initial: _nextFollowUp,
                    onSelect: (d) => setState(() => _nextFollowUp = d),
                  ),
            onClear: _nextFollowUp == null || _isLoading
                ? null
                : () => setState(() => _nextFollowUp = null),
          ),
        ),
      ],
    );
  }

  Widget _buildRelationshipsSection() {
    final users = ref.watch(usersProvider);
    final tags = ref.watch(tagsProvider);

    return Column(
      key: _relationshipsSectionKey,
      children: [
        _buildMultiSelectField(
          label: 'Assigned To',
          icon: LucideIcons.users,
          selectedCount: _assignedToIds.length,
          selectedLabel: _selectedUsersLabel(users),
          onTap: _isLoading ? null : _showAssignedToPicker,
        ),
        const SizedBox(height: 16),
        _buildMultiSelectField(
          label: 'Tags',
          icon: LucideIcons.tag,
          selectedCount: _tagIds.length,
          selectedLabel: _selectedTagsLabel(tags),
          onTap: _isLoading ? null : _showTagsPicker,
        ),
      ],
    );
  }

  String _selectedUsersLabel(List<UserLookup> users) {
    if (_assignedToIds.isEmpty) return 'Select users';
    final selected = users.where((u) => _assignedToIds.contains(u.id)).toList();
    if (selected.isEmpty) return '${_assignedToIds.length} selected';
    if (selected.length == 1) return selected.first.displayName;
    return '${selected.length} users selected';
  }

  String _selectedTagsLabel(List<TagLookup> tags) {
    if (_tagIds.isEmpty) return 'Select tags';
    final selected = tags.where((t) => _tagIds.contains(t.id)).toList();
    if (selected.isEmpty) return '${_tagIds.length} selected';
    if (selected.length == 1) return selected.first.name;
    return '${selected.length} tags selected';
  }

  Widget _buildMultiSelectField({
    required String label,
    required IconData icon,
    required int selectedCount,
    required String selectedLabel,
    required VoidCallback? onTap,
  }) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          label,
          style: AppTypography.caption.copyWith(color: AppColors.textSecondary),
        ),
        const SizedBox(height: 8),
        GestureDetector(
          onTap: onTap,
          child: Container(
            width: double.infinity,
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 16),
            decoration: BoxDecoration(
              color: AppColors.gray50,
              borderRadius: BorderRadius.circular(12),
              border: Border.all(color: AppColors.border),
            ),
            child: Row(
              children: [
                Icon(icon, size: 20, color: AppColors.textSecondary),
                const SizedBox(width: 12),
                Expanded(
                  child: Text(
                    selectedLabel,
                    style: AppTypography.body.copyWith(
                      color: selectedCount > 0
                          ? AppColors.textPrimary
                          : AppColors.textSecondary,
                    ),
                  ),
                ),
                if (selectedCount > 0) ...[
                  Container(
                    padding: const EdgeInsets.symmetric(
                      horizontal: 8,
                      vertical: 2,
                    ),
                    decoration: BoxDecoration(
                      color: AppColors.primary100,
                      borderRadius: BorderRadius.circular(12),
                    ),
                    child: Text(
                      selectedCount.toString(),
                      style: AppTypography.caption.copyWith(
                        color: AppColors.primary600,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                  ),
                  const SizedBox(width: 8),
                ],
                Icon(
                  LucideIcons.chevronDown,
                  size: 20,
                  color: AppColors.textSecondary,
                ),
              ],
            ),
          ),
        ),
      ],
    );
  }

  Widget _buildRatingSelector() {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.end,
      children: [
        Container(
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(12),
            border: Border.all(color: AppColors.border),
          ),
          child: Row(
            children: LeadRating.values.map((rating) {
              final isSelected = _rating == rating;
              final isFirst = rating == LeadRating.values.first;
              final isLast = rating == LeadRating.values.last;

              return Expanded(
                child: GestureDetector(
                  onTap: _isLoading
                      ? null
                      : () => setState(() => _rating = rating),
                  child: AnimatedContainer(
                    duration: AppDurations.fast,
                    padding: const EdgeInsets.symmetric(vertical: 16),
                    decoration: BoxDecoration(
                      color: isSelected ? rating.color : AppColors.surface,
                      borderRadius: BorderRadius.horizontal(
                        left: isFirst ? const Radius.circular(11) : Radius.zero,
                        right: isLast ? const Radius.circular(11) : Radius.zero,
                      ),
                    ),
                    child: Text(
                      rating.displayName,
                      textAlign: TextAlign.center,
                      style: AppTypography.label.copyWith(
                        color: isSelected
                            ? Colors.white
                            : AppColors.textSecondary,
                        fontWeight: isSelected
                            ? FontWeight.w600
                            : FontWeight.w500,
                      ),
                    ),
                  ),
                ),
              );
            }).toList(),
          ),
        ),
        if (_rating != null)
          TextButton(
            onPressed: _isLoading ? null : () => setState(() => _rating = null),
            style: TextButton.styleFrom(
              padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
              minimumSize: const Size(0, 28),
              tapTargetSize: MaterialTapTargetSize.shrinkWrap,
            ),
            child: Text(
              'Clear rating',
              style: AppTypography.caption.copyWith(
                color: AppColors.textSecondary,
              ),
            ),
          ),
      ],
    );
  }

  String get _sourceLabel => leadSourceLabel(
    _source,
    shownLeadSources(ref.watch(leadSourcesProvider))?.sources ?? const [],
  );

  /// An older API keeps no sub-source or reference, and silently drops them.
  bool get _showsSourceDetail {
    final answer = shownLeadSources(ref.watch(leadSourcesProvider));
    final lead = _existingLead;
    return (answer?.offered ?? false) ||
        (lead != null &&
            (lead.sourceDetail.isNotEmpty || lead.sourceRef.isNotEmpty));
  }
}
