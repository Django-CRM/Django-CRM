part of '../deal_form_screen.dart';

mixin _DealFormSections on _DealFormBase, _DealFormFields, _DealFormPickers {
  Widget _buildBasicFields() {
    return Column(
      children: [
        // Deal Name
        FloatingLabelInput(
          key: _nameKey,
          label: 'Deal Name *',
          hint: 'Enterprise Contract',
          controller: _nameController,
          prefixIcon: LucideIcons.briefcase,
          maxLength: 255,
          textCapitalization: TextCapitalization.words,
          textInputAction: TextInputAction.next,
          onChanged: (_) {
            // User edited the name. Clear any stale "already exists" hint.
            if (_serverNameError != null) {
              setState(() => _serverNameError = null);
            }
          },
          validator: (value) {
            if (_serverNameError != null) return _serverNameError;
            if (value == null || value.trim().isEmpty) {
              return 'Deal name is required';
            }
            if (value.trim().length > 255) {
              return 'Deal name must be 255 characters or fewer';
            }
            return null;
          },
        ),

        const SizedBox(height: 16),

        // Amount with Currency
        Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            // Currency Selector, wider chip showing both symbol and code so
            // it reads as a discoverable dropdown rather than a passive label.
            GestureDetector(
              onTap: _showCurrencyPicker,
              child: Container(
                padding: const EdgeInsets.symmetric(
                  horizontal: 12,
                  vertical: 16,
                ),
                decoration: BoxDecoration(
                  color: AppColors.gray100,
                  borderRadius: const BorderRadius.only(
                    topLeft: Radius.circular(12),
                    bottomLeft: Radius.circular(12),
                  ),
                  border: Border.all(color: AppColors.border),
                ),
                child: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Text(
                      _currency.symbol,
                      style: AppTypography.body.copyWith(
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                    const SizedBox(width: 6),
                    Text(
                      _currency.value,
                      style: AppTypography.body.copyWith(
                        fontWeight: FontWeight.w600,
                        color: AppColors.textSecondary,
                      ),
                    ),
                    const SizedBox(width: 4),
                    Icon(
                      LucideIcons.chevronDown,
                      size: 14,
                      color: AppColors.textSecondary,
                    ),
                  ],
                ),
              ),
            ),
            // Amount Input
            Expanded(
              child: TextFormField(
                key: _amountKey,
                controller: _amountController,
                keyboardType: const TextInputType.numberWithOptions(
                  decimal: true,
                ),
                textInputAction: TextInputAction.next,
                inputFormatters: [
                  FilteringTextInputFormatter.allow(RegExp(r'[0-9.]')),
                  // Reject a second decimal point. Without this, the user can
                  // type "1.2.3" and only learn it's invalid at submit.
                  TextInputFormatter.withFunction((oldValue, newValue) {
                    if ('.'.allMatches(newValue.text).length > 1) {
                      return oldValue;
                    }
                    return newValue;
                  }),
                ],
                validator: (value) {
                  final raw = value?.trim() ?? '';
                  if (raw.isEmpty) return null; // amount is optional
                  final n = double.tryParse(raw);
                  if (n == null) return 'Enter a valid number';
                  if (n < 0) return 'Amount must be ≥ 0';
                  // Backend: DecimalField(max_digits=12, decimal_places=2) →
                  // up to 10 digits before the decimal.
                  final intPart = n.truncate().toString();
                  if (intPart.length > 10) return 'Amount is too large';
                  return null;
                },
                decoration: InputDecoration(
                  hintText: '0.00',
                  hintStyle: AppTypography.body.copyWith(
                    color: AppColors.gray400,
                  ),
                  filled: true,
                  fillColor: AppColors.gray50,
                  border: const OutlineInputBorder(
                    borderRadius: BorderRadius.only(
                      topRight: Radius.circular(12),
                      bottomRight: Radius.circular(12),
                    ),
                    borderSide: BorderSide.none,
                  ),
                  enabledBorder: OutlineInputBorder(
                    borderRadius: const BorderRadius.only(
                      topRight: Radius.circular(12),
                      bottomRight: Radius.circular(12),
                    ),
                    borderSide: BorderSide(color: AppColors.border),
                  ),
                  focusedBorder: OutlineInputBorder(
                    borderRadius: const BorderRadius.only(
                      topRight: Radius.circular(12),
                      bottomRight: Radius.circular(12),
                    ),
                    borderSide: BorderSide(
                      color: AppColors.primary500,
                      width: 2,
                    ),
                  ),
                  contentPadding: const EdgeInsets.symmetric(
                    horizontal: 16,
                    vertical: 16,
                  ),
                ),
              ),
            ),
          ],
        ),
      ],
    );
  }

  Widget _buildDealDetailsFields() {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        // Pipeline, only when there is a choice to make.
        if (ref.watch(dealPipelinesProvider).value case final pipelines?
            when pipelines.length > 1) ...[
          _buildDropdownField(
            label: 'Pipeline',
            value: _pipeline?.name ?? 'Default pipeline',
            onTap: () => _showPipelinePicker(pipelines),
          ),
          const SizedBox(height: 16),
        ],

        // Stage Dropdown
        _buildDropdownField(
          label: 'Stage',
          value: _stageLabel,
          color: _stageColor,
          onTap: _showStagePicker,
        ),

        const SizedBox(height: 16),

        // Probability
        FloatingLabelInput(
          key: _probabilityKey,
          label: 'Probability (%)',
          hint: '50',
          controller: _probabilityController,
          prefixIcon: LucideIcons.percent,
          keyboardType: TextInputType.number,
          textInputAction: TextInputAction.next,
          inputFormatters: [
            FilteringTextInputFormatter.digitsOnly,
            LengthLimitingTextInputFormatter(3),
          ],
          onChanged: (_) {
            // Once the user types anything in here, stop auto-overwriting on
            // stage change. Even clearing the field counts. They're showing
            // intent to manage it themselves.
            if (!_probabilityUserEdited) {
              _probabilityUserEdited = true;
            }
          },
          validator: (value) {
            if (value != null && value.isNotEmpty) {
              final prob = int.tryParse(value);
              if (prob == null || prob < 0 || prob > 100) {
                return 'Probability must be 0-100';
              }
            }
            return null;
          },
        ),

        const SizedBox(height: 16),

        // Close Date
        _buildDateField(
          label: 'Expected Close Date',
          value: _closeDate,
          onTap: _selectCloseDate,
        ),
      ],
    );
  }

  Widget _buildRelationshipFields() {
    final accountsAsync = ref.watch(accountsLookupProvider);
    final contactsAsync = ref.watch(contactsLookupProvider);
    final usersAsync = ref.watch(usersLookupProvider);
    final teamsAsync = ref.watch(teamsLookupProvider);
    final tagsAsync = ref.watch(tagsLookupProvider);

    final accounts = accountsAsync.value ?? const [];
    final contacts = contactsAsync.value ?? const [];
    final users = usersAsync.value ?? const [];
    final teams = teamsAsync.value ?? const [];
    final tags = tagsAsync.value ?? const [];

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        // Account Selector
        _buildSingleSelectField(
          label: 'Account',
          value: _selectedAccountId != null
              ? accounts
                    .where((a) => a.id == _selectedAccountId)
                    .firstOrNull
                    ?.name
              : null,
          placeholder: 'Select account',
          icon: LucideIcons.building2,
          isLoading: accountsAsync.isLoading,
          onTap: _showAccountPicker,
          onClear: _selectedAccountId != null
              ? () => setState(() => _selectedAccountId = null)
              : null,
        ),

        const SizedBox(height: 16),

        // Contacts Multi-Select
        _buildMultiSelectField(
          label: 'Contacts',
          selectedCount: _selectedContactIds.length,
          selectedItems: _selectedContactIds
              .map(
                (id) =>
                    contacts.where((c) => c.id == id).firstOrNull?.fullName ??
                    '',
              )
              .where((name) => name.isNotEmpty)
              .toList(),
          placeholder: 'Select contacts',
          icon: LucideIcons.users,
          isLoading: contactsAsync.isLoading,
          onTap: _showContactsPicker,
        ),

        const SizedBox(height: 16),

        // Assigned To Multi-Select
        _buildMultiSelectField(
          label: 'Assigned To',
          selectedCount: _selectedAssignedToIds.length,
          selectedItems: _selectedAssignedToIds
              .map(
                (id) =>
                    users.where((u) => u.id == id).firstOrNull?.displayName ??
                    '',
              )
              .where((name) => name.isNotEmpty)
              .toList(),
          placeholder: 'Select assignees',
          icon: LucideIcons.userCheck,
          isLoading: usersAsync.isLoading,
          onTap: _showAssignedToPicker,
        ),

        const SizedBox(height: 16),

        // Teams Multi-Select
        _buildMultiSelectField(
          label: 'Teams',
          selectedCount: _selectedTeamIds.length,
          selectedItems: _selectedTeamIds
              .map(
                (id) => teams.where((t) => t.id == id).firstOrNull?.name ?? '',
              )
              .where((name) => name.isNotEmpty)
              .toList(),
          placeholder: 'Select teams',
          icon: LucideIcons.users2,
          isLoading: teamsAsync.isLoading,
          onTap: _showTeamsPicker,
        ),

        const SizedBox(height: 16),

        // Tags Multi-Select
        _buildMultiSelectField(
          label: 'Tags',
          selectedCount: _selectedTagIds.length,
          selectedItems: _selectedTagIds
              .map(
                (id) => tags.where((t) => t.id == id).firstOrNull?.name ?? '',
              )
              .where((name) => name.isNotEmpty)
              .toList(),
          placeholder: 'Select tags',
          icon: LucideIcons.tag,
          isLoading: tagsAsync.isLoading,
          onTap: _showTagsPicker,
        ),
      ],
    );
  }

  Widget _buildClassificationFields() {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        // Opportunity Type Dropdown
        _buildDropdownField(
          label: 'Opportunity Type',
          value: _opportunityType.label,
          onTap: _showOpportunityTypePicker,
        ),

        const SizedBox(height: 16),

        // Lead Source Dropdown
        _buildDropdownField(
          label: 'Lead Source',
          value: _leadSource.isEmpty
              ? 'None'
              : shownLeadSources(
                      ref.watch(leadSourcesProvider),
                    )?.dealLabelFor(_leadSource) ??
                    leadSourceLabel(_leadSource),
          onTap: _showLeadSourcePicker,
        ),
      ],
    );
  }
}
