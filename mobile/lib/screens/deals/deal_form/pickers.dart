part of '../deal_form_screen.dart';

mixin _DealFormPickers on _DealFormBase {
  Future<void> _selectCloseDate() async {
    // The org's day, the same one the suggested close date counts from.
    final now = orgToday();
    // Open stages: planning for the future, so reject past dates. Closed
    // stages record what actually happened, so allow back-dating.
    final firstDate = _stageKind != dealStageOpen
        ? DateTime(now.year - 5, now.month, now.day)
        : DateTime(now.year, now.month, now.day);
    final lastDate = DateTime(now.year + 5, now.month, now.day);
    var initial = _closeDate ?? now;
    if (initial.isBefore(firstDate)) initial = firstDate;
    if (initial.isAfter(lastDate)) initial = lastDate;
    final date = await showDatePicker(
      context: context,
      initialDate: initial,
      firstDate: firstDate,
      lastDate: lastDate,
    );
    if (date != null) {
      setState(() {
        _closeDate = date;
        // Once the user explicitly picks a date, stop auto-suggesting on stage
        // changes. They've expressed intent. Clearing the date (X button)
        // resets this so the next stage change can suggest again.
        _closeDateUserEdited = true;
      });
    }
  }

  /// Moving a deal to another pipeline has to name a stage there (the server
  /// refuses otherwise), so the stage resets to that pipeline's first open
  /// one.
  void _showPipelinePicker(List<DealPipeline> pipelines) {
    showModalBottomSheet(
      context: context,
      backgroundColor: AppColors.surface,
      isScrollControlled: true,
      useSafeArea: true,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (context) => _PickerBottomSheet(
        title: 'Select Pipeline',
        options: [
          for (final pipeline in pipelines)
            _PickerOption(
              label: pipeline.name,
              subtitle: pipeline.isDefault ? 'Default' : null,
              isSelected: _pipeline?.id == pipeline.id,
              onTap: () {
                if (_pipeline?.id != pipeline.id) {
                  setState(() {
                    _pipelineId = pipeline.id;
                    _applyStage(pipeline.firstOpenStage);
                  });
                }
                Navigator.pop(context);
              },
            ),
        ],
      ),
    );
  }

  void _showStagePicker() {
    final pipeline = _pipeline;
    if (pipeline == null) {
      // Not loaded yet, or the load failed: ask again rather than offer a
      // list of stages this deal's pipeline may not have.
      ref.read(dealPipelinesProvider.notifier).refresh();
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text('The stages are still loading. Try again shortly.'),
          behavior: SnackBarBehavior.floating,
        ),
      );
      return;
    }
    showModalBottomSheet(
      context: context,
      backgroundColor: AppColors.surface,
      isScrollControlled: true,
      useSafeArea: true,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (context) => _PickerBottomSheet(
        title: 'Select Stage',
        options: [
          for (final stage in pipeline.stages)
            _PickerOption(
              label: stage.label,
              subtitle: stage.isOpen ? null : dealStageKinds[stage.kind],
              isSelected: _stageCode == stage.code,
              color: pipeline.colorOf(stage),
              onTap: () {
                setState(() => _applyStage(stage));
                Navigator.pop(context);
              },
            ),
        ],
      ),
    );
  }

  void _showOpportunityTypePicker() {
    showModalBottomSheet(
      context: context,
      backgroundColor: AppColors.surface,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (context) => _PickerBottomSheet(
        title: 'Select Opportunity Type',
        options: OpportunityType.values
            .map(
              (type) => _PickerOption(
                label: type.label,
                isSelected: _opportunityType == type,
                onTap: () {
                  setState(() => _opportunityType = type);
                  Navigator.pop(context);
                },
              ),
            )
            .toList(),
      ),
    );
  }

  Future<void> _showLeadSourcePicker() async {
    final answer = await leadSourcesForPicker(ref);
    if (!mounted) return;
    if (answer == null) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text('Could not load the lead sources. Try again.'),
          behavior: SnackBarBehavior.floating,
        ),
      );
      return;
    }
    showModalBottomSheet(
      context: context,
      backgroundColor: AppColors.surface,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (context) => _PickerBottomSheet(
        title: 'Select Lead Source',
        options: [
          _PickerOption(
            label: 'None',
            isSelected: _leadSource.isEmpty,
            onTap: () {
              setState(() => _leadSource = '');
              Navigator.pop(context);
            },
          ),
          for (final source in answer.pickableForDeal(_leadSource))
            _PickerOption(
              label: source.pickerLabel,
              isSelected: _leadSource == source.key,
              onTap: () {
                setState(() => _leadSource = source.key);
                Navigator.pop(context);
              },
            ),
        ],
      ),
    );
  }

  void _showCurrencyPicker() {
    showModalBottomSheet(
      context: context,
      backgroundColor: AppColors.surface,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (context) => _PickerBottomSheet(
        title: 'Select Currency',
        options: Currency.values
            .map(
              (curr) => _PickerOption(
                label: '${curr.label} (${curr.symbol})',
                isSelected: _currency == curr,
                onTap: () {
                  setState(() => _currency = curr);
                  Navigator.pop(context);
                },
              ),
            )
            .toList(),
      ),
    );
  }

  void _showAccountPicker() {
    final accounts = ref.read(accountOptionsProvider);
    showModalBottomSheet(
      context: context,
      backgroundColor: AppColors.surface,
      isScrollControlled: true,
      useSafeArea: true,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (context) => DraggableScrollableSheet(
        initialChildSize: 0.6,
        minChildSize: 0.3,
        maxChildSize: 0.9,
        expand: false,
        builder: (context, scrollController) => _SearchablePickerSheet(
          title: 'Select Account',
          searchHint: 'Search accounts...',
          items: accounts,
          itemBuilder: (account) => _PickerOption(
            label: account.name,
            subtitle: account.website,
            isSelected: _selectedAccountId == account.id,
            onTap: () {
              setState(() => _selectedAccountId = account.id);
              Navigator.pop(context);
            },
          ),
          searchMatcher: (account, query) =>
              account.name.toLowerCase().contains(query.toLowerCase()),
          scrollController: scrollController,
          emptyMessage: 'No accounts found',
          action: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 8),
            child: QuickAddButton(
              label: 'New account',
              onPressed: () {
                Navigator.pop(context);
                _addAccount();
              },
            ),
          ),
        ),
      ),
    );
  }

  Future<void> _addAccount() async {
    final account = await showNewAccountDialog(context);
    if (account == null || !mounted) return;
    setState(() => _selectedAccountId = account.id);
  }

  void _showContactsPicker() {
    final contacts = ref.read(contactOptionsProvider);
    showModalBottomSheet(
      context: context,
      backgroundColor: AppColors.surface,
      isScrollControlled: true,
      useSafeArea: true,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (context) => DraggableScrollableSheet(
        initialChildSize: 0.6,
        minChildSize: 0.3,
        maxChildSize: 0.9,
        expand: false,
        builder: (context, scrollController) =>
            _MultiSelectPickerSheet<ContactLookup>(
              title: 'Select Contacts',
              searchHint: 'Search contacts...',
              items: contacts,
              selectedIds: _selectedContactIds,
              getId: (c) => c.id,
              getLabel: (c) => c.fullName,
              getSubtitle: (c) => c.email,
              searchMatcher: (contact, query) =>
                  contact.fullName.toLowerCase().contains(
                    query.toLowerCase(),
                  ) ||
                  (contact.email?.toLowerCase().contains(query.toLowerCase()) ??
                      false),
              scrollController: scrollController,
              emptyMessage: 'No contacts found',
              onDone: (selectedIds) {
                setState(() => _selectedContactIds = selectedIds);
              },
            ),
      ),
    );
  }

  void _showAssignedToPicker() {
    final users = ref.read(usersProvider);
    showModalBottomSheet(
      context: context,
      backgroundColor: AppColors.surface,
      isScrollControlled: true,
      useSafeArea: true,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (context) => DraggableScrollableSheet(
        initialChildSize: 0.6,
        minChildSize: 0.3,
        maxChildSize: 0.9,
        expand: false,
        builder: (context, scrollController) =>
            _MultiSelectPickerSheet<UserLookup>(
              title: 'Assign To',
              searchHint: 'Search users...',
              items: users,
              selectedIds: _selectedAssignedToIds,
              getId: (u) => u.id,
              getLabel: (u) => u.displayName,
              getSubtitle: (u) => u.email,
              searchMatcher: (user, query) =>
                  user.displayName.toLowerCase().contains(
                    query.toLowerCase(),
                  ) ||
                  user.email.toLowerCase().contains(query.toLowerCase()),
              scrollController: scrollController,
              emptyMessage: 'No users found',
              onDone: (selectedIds) {
                setState(() => _selectedAssignedToIds = selectedIds);
              },
            ),
      ),
    );
  }

  void _showTeamsPicker() {
    final teams = ref.read(teamsProvider);
    showModalBottomSheet(
      context: context,
      backgroundColor: AppColors.surface,
      isScrollControlled: true,
      useSafeArea: true,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (context) => DraggableScrollableSheet(
        initialChildSize: 0.6,
        minChildSize: 0.3,
        maxChildSize: 0.9,
        expand: false,
        builder: (context, scrollController) =>
            _MultiSelectPickerSheet<TeamLookup>(
              title: 'Select Teams',
              searchHint: 'Search teams...',
              items: teams,
              selectedIds: _selectedTeamIds,
              getId: (t) => t.id,
              getLabel: (t) => t.name,
              getSubtitle: (t) => t.description,
              searchMatcher: (team, query) =>
                  team.name.toLowerCase().contains(query.toLowerCase()),
              scrollController: scrollController,
              emptyMessage: 'No teams found',
              onDone: (selectedIds) {
                setState(() => _selectedTeamIds = selectedIds);
              },
            ),
      ),
    );
  }

  void _showTagsPicker() {
    final tags = ref.read(tagsProvider);
    showModalBottomSheet(
      context: context,
      backgroundColor: AppColors.surface,
      isScrollControlled: true,
      useSafeArea: true,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (context) => DraggableScrollableSheet(
        initialChildSize: 0.6,
        minChildSize: 0.3,
        maxChildSize: 0.9,
        expand: false,
        builder: (context, scrollController) =>
            _MultiSelectPickerSheet<TagLookup>(
              title: 'Select Tags',
              searchHint: 'Search tags...',
              items: tags,
              selectedIds: _selectedTagIds,
              getId: (t) => t.id,
              getLabel: (t) => t.name,
              getSubtitle: null,
              searchMatcher: (tag, query) =>
                  tag.name.toLowerCase().contains(query.toLowerCase()),
              scrollController: scrollController,
              emptyMessage: 'No tags found',
              onDone: (selectedIds) {
                setState(() => _selectedTagIds = selectedIds);
              },
              tagColors: {for (var t in tags) t.id: t.color},
            ),
      ),
    );
  }
}
