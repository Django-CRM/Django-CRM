part of '../lead_form_screen.dart';

mixin _LeadFormPickers on _LeadFormBase {
  void _showSalutationPicker() {
    showModalBottomSheet(
      context: context,
      backgroundColor: AppColors.surface,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (context) => _PickerBottomSheet(
        title: 'Salutation',
        options: [
          _PickerOption(
            label: 'None',
            isSelected: _salutation == null,
            onTap: () {
              setState(() => _salutation = null);
              Navigator.pop(context);
            },
          ),
          for (final sal in _kSalutations)
            _PickerOption(
              label: sal,
              isSelected: _salutation == sal,
              onTap: () {
                setState(() => _salutation = sal);
                Navigator.pop(context);
              },
            ),
        ],
      ),
    );
  }

  void _showStatusPicker() {
    showModalBottomSheet(
      context: context,
      backgroundColor: AppColors.surface,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (context) => _PickerBottomSheet(
        title: 'Select Status',
        options: LeadStatus.values
            .map(
              (status) => _PickerOption(
                label: status.displayName,
                isSelected: _status == status,
                color: status.color,
                icon: _statusIcon(status),
                onTap: () {
                  setState(() {
                    _status = status;
                    // Pre-fill probability with the status-appropriate default
                    // when the user hasn't typed one yet. We don't overwrite a
                    // value the user already entered.
                    if (_probabilityController.text.trim().isEmpty) {
                      _probabilityController.text =
                          _suggestedProbabilityForStatus(status).toString();
                    }
                  });
                  Navigator.pop(context);
                },
              ),
            )
            .toList(),
      ),
    );
  }

  Future<void> _showSourcePicker() async {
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
    final sources = answer.pickable(_source);
    showModalBottomSheet(
      context: context,
      backgroundColor: AppColors.surface,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (context) => _PickerBottomSheet(
        title: 'Select Source',
        options: [
          _PickerOption(
            label: 'None',
            isSelected: _source.isEmpty,
            onTap: () {
              setState(() => _source = '');
              Navigator.pop(context);
            },
          ),
          for (final source in sources)
            _PickerOption(
              label: source.pickerLabel,
              isSelected: _source == source.key,
              onTap: () {
                setState(() => _source = source.key);
                Navigator.pop(context);
              },
            ),
        ],
      ),
    );
  }

  void _showIndustryPicker() {
    showModalBottomSheet(
      context: context,
      backgroundColor: AppColors.surface,
      isScrollControlled: true,
      useSafeArea: true,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (context) => _SearchablePickerSheet(
        title: 'Industry',
        options: [
          (value: '', label: 'None'),
          for (final ind in kIndustries) (value: ind, label: ind),
        ],
        selectedValue: _industryController.text,
        onSelected: (value) {
          setState(() => _industryController.text = value);
        },
      ),
    );
  }

  void _showCountryPicker() {
    showModalBottomSheet(
      context: context,
      backgroundColor: AppColors.surface,
      isScrollControlled: true,
      useSafeArea: true,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (context) => _SearchablePickerSheet(
        title: 'Country',
        options: [
          (value: '', label: 'None'),
          for (final c in kCountries) (value: c.code, label: c.label),
        ],
        selectedValue: _countryController.text,
        onSelected: (value) {
          setState(() => _countryController.text = value);
        },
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
        options: [
          _PickerOption(
            label: 'None',
            isSelected: _currency == null || _currency!.isEmpty,
            onTap: () {
              setState(() => _currency = null);
              Navigator.pop(context);
            },
          ),
          for (final c in _kCurrencies)
            _PickerOption(
              label: c.label,
              isSelected: _currency == c.code,
              onTap: () {
                setState(() => _currency = c.code);
                Navigator.pop(context);
              },
            ),
        ],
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
      builder: (context) => _MultiSelectPickerSheet<UserLookup>(
        title: 'Assign To',
        items: users,
        selectedIds: _assignedToIds,
        getItemId: (user) => user.id,
        getItemLabel: (user) => user.displayName,
        getItemSubtitle: (user) => user.email,
        onSelectionChanged: (ids) {
          setState(() => _assignedToIds = ids);
        },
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
      builder: (context) => _MultiSelectPickerSheet<TagLookup>(
        title: 'Select Tags',
        items: tags,
        selectedIds: _tagIds,
        getItemId: (tag) => tag.id,
        getItemLabel: (tag) => tag.name,
        getItemColor: (tag) => tagColor(tag.color),
        onSelectionChanged: (ids) {
          setState(() => _tagIds = ids);
        },
      ),
    );
  }

  Future<void> _pickDate({
    required DateTime? initial,
    required ValueChanged<DateTime> onSelect,
    DateTime? firstDate,
    DateTime? lastDate,
  }) async {
    final now = orgToday();
    final first = firstDate ?? DateTime(now.year - 10);
    final last = lastDate ?? DateTime(now.year + 10);
    // A stored date outside the bounds (a Last Contacted another client wrote
    // for a day this one has not reached) would fail the picker's assertion.
    var start = initial ?? now;
    if (start.isAfter(last)) start = last;
    if (start.isBefore(first)) start = first;
    final picked = await showDatePicker(
      context: context,
      initialDate: start,
      firstDate: first,
      lastDate: last,
    );
    if (picked != null) onSelect(picked);
  }
}
