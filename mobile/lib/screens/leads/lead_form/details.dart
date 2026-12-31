part of '../lead_form_screen.dart';

mixin _LeadFormDetails on _LeadFormBase, _LeadFormPickers {
  bool get _hasName =>
      _firstNameController.text.trim().isNotEmpty ||
      _lastNameController.text.trim().isNotEmpty;

  Widget _buildPersonSection() {
    return Column(
      key: _personSectionKey,
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        FloatingLabelInput(
          key: _firstNameKey,
          label: 'First Name',
          hint: 'John',
          controller: _firstNameController,
          prefixIcon: LucideIcons.user,
          maxLength: 50,
          textCapitalization: TextCapitalization.words,
          textInputAction: TextInputAction.next,
          validator: (_) => _hasName ? null : 'Add a first or a last name',
        ),
        const SizedBox(height: 16),
        FloatingLabelInput(
          key: _lastNameKey,
          label: 'Last Name',
          hint: 'Doe',
          controller: _lastNameController,
          prefixIcon: LucideIcons.user,
          maxLength: 50,
          textCapitalization: TextCapitalization.words,
          textInputAction: TextInputAction.next,
        ),
        const SizedBox(height: 16),
        FloatingLabelInput(
          key: _companyKey,
          label: 'Company (Optional)',
          hint: 'Acme Inc.',
          controller: _companyController,
          prefixIcon: LucideIcons.building2,
          maxLength: 255,
          textCapitalization: TextCapitalization.words,
          textInputAction: TextInputAction.next,
        ),
        const SizedBox(height: 16),
        FloatingLabelInput(
          key: _emailKey,
          label: 'Email (Optional)',
          hint: 'john@acme.com',
          controller: _emailController,
          prefixIcon: LucideIcons.mail,
          keyboardType: TextInputType.emailAddress,
          maxLength: 254,
          textInputAction: TextInputAction.next,
          validator: (value) {
            final v = (value ?? '').trim();
            if (v.isEmpty) return null;
            if (!_emailRegex.hasMatch(v)) return 'Enter a valid email';
            return null;
          },
        ),
        if (!widget.isEditMode)
          DuplicateNotice(
            module: DuplicateModule.leads,
            fields: {
              'first_name': _firstNameController,
              'last_name': _lastNameController,
              'company_name': _companyController,
              'email': _emailController,
              'phone': _phoneController,
            },
          ),
        const SizedBox(height: 16),
        FloatingLabelInput(
          key: _phoneKey,
          label: 'Phone (Optional)',
          hint: '+1 (555) 123-4567',
          controller: _phoneController,
          prefixIcon: LucideIcons.phone,
          keyboardType: TextInputType.phone,
          maxLength: 20,
          textInputAction: TextInputAction.next,
          inputFormatters: [FilteringTextInputFormatter.allow(_phoneAllowed)],
          onSubmitted: (_) => _normalizePhoneInPlace(),
          validator: (value) {
            final v = (value ?? '').trim();
            if (v.isEmpty) return null;
            // Backend's flexible_phone_validator wants at least a few digits.
            final digits = v.replaceAll(RegExp(r'\D'), '');
            if (digits.length < 6) return 'Enter a valid phone';
            return null;
          },
        ),
      ],
    );
  }

  // Reformats the phone field on blur/submit: collapses multiple spaces, trims,
  // and removes stray separators around digits. Intentionally light-touch.
  // We don't enforce a region format because the backend accepts anything
  // with >=6 digits.
  void _normalizePhoneInPlace() {
    final raw = _phoneController.text;
    if (raw.isEmpty) return;
    var trimmed = raw.trim().replaceAll(RegExp(r'\s+'), ' ');
    // Strip trailing/leading separators that aren't digits/+.
    trimmed = trimmed.replaceAll(RegExp(r'^[^\d+]+|[^\d)]+$'), '');
    if (trimmed != raw) {
      _phoneController.text = trimmed;
      _phoneController.selection = TextSelection.collapsed(
        offset: trimmed.length,
      );
    }
  }

  String? _urlValidator(String? value) {
    final v = (value ?? '').trim();
    if (v.isEmpty) return null;
    final uri = Uri.tryParse(v);
    if (uri == null ||
        !(uri.hasScheme && uri.hasAuthority) ||
        (uri.scheme != 'http' && uri.scheme != 'https')) {
      return 'Enter a valid URL (https://...)';
    }
    return null;
  }

  Widget _buildDetailsSection() {
    return Column(
      key: _detailsSectionKey,
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        FloatingLabelInput(
          key: _titleKey,
          label: 'Lead Title (Optional)',
          hint: 'e.g. Website Inquiry, Q4 Demo',
          controller: _titleController,
          prefixIcon: LucideIcons.tag,
          maxLength: 200,
          textInputAction: TextInputAction.next,
        ),
        const SizedBox(height: 16),
        _PickerField(
          label: 'Salutation',
          value: _salutation ?? '—',
          onTap: _isLoading ? null : _showSalutationPicker,
        ),
        const SizedBox(height: 16),
        FloatingLabelInput(
          key: _linkedinKey,
          label: 'LinkedIn (Optional)',
          hint: 'https://linkedin.com/in/...',
          controller: _linkedinController,
          prefixIcon: LucideIcons.link,
          keyboardType: TextInputType.url,
          maxLength: 255,
          textInputAction: TextInputAction.next,
          validator: _urlValidator,
        ),
        const SizedBox(height: 16),
        FloatingLabelInput(
          label: 'Job Title (Optional)',
          hint: 'e.g. Marketing Manager',
          controller: _jobTitleController,
          prefixIcon: LucideIcons.briefcase,
          maxLength: 100,
          textInputAction: TextInputAction.next,
        ),
        const SizedBox(height: 16),
        FloatingLabelInput(
          key: _websiteKey,
          label: 'Website (Optional)',
          hint: 'https://acme.com',
          controller: _websiteController,
          prefixIcon: LucideIcons.globe,
          keyboardType: TextInputType.url,
          maxLength: 255,
          textInputAction: TextInputAction.next,
          validator: _urlValidator,
        ),
        const SizedBox(height: 16),
        // Industry picker, backed by backend's INDCHOICES so values match
        // across web + mobile and aren't fragmented by free-text drift.
        Padding(
          key: _industryKey,
          padding: EdgeInsets.zero,
          child: _PickerField(
            label: 'Industry (Optional)',
            value: _industryController.text.isEmpty
                ? 'Select industry'
                : _industryController.text,
            leading: Icon(
              LucideIcons.factory,
              size: 20,
              color: AppColors.textSecondary,
            ),
            onTap: _isLoading ? null : _showIndustryPicker,
          ),
        ),
      ],
    );
  }

  Widget _buildAddressSection() {
    return Column(
      key: _addressSectionKey,
      children: [
        FloatingLabelInput(
          label: 'Street (Optional)',
          hint: '123 Market St',
          controller: _addressLineController,
          prefixIcon: LucideIcons.mapPin,
          maxLength: 255,
          textInputAction: TextInputAction.next,
        ),
        const SizedBox(height: 16),
        Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Expanded(
              child: FloatingLabelInput(
                label: 'City',
                hint: 'San Francisco',
                controller: _cityController,
                prefixIcon: LucideIcons.building,
                maxLength: 100,
                textCapitalization: TextCapitalization.words,
                textInputAction: TextInputAction.next,
              ),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: FloatingLabelInput(
                label: 'State',
                hint: 'CA',
                controller: _stateController,
                maxLength: 100,
                textCapitalization: TextCapitalization.words,
                textInputAction: TextInputAction.next,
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
                label: 'Postcode',
                hint: '94105',
                controller: _postcodeController,
                maxLength: 20,
                textInputAction: TextInputAction.next,
              ),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: _PickerField(
                label: 'Country',
                value: _countryLabel(_countryController.text) ?? 'Select',
                leading: Icon(
                  LucideIcons.globe2,
                  size: 20,
                  color: AppColors.textSecondary,
                ),
                onTap: _isLoading ? null : _showCountryPicker,
              ),
            ),
          ],
        ),
      ],
    );
  }
}
