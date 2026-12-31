part of '../lead_form_screen.dart';

mixin _LeadFormSubmit on _LeadFormBase {
  Future<void> _handleSubmit() async {
    if (!(_formKey.currentState?.validate() ?? false)) {
      _scrollToFirstError();
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: const Text('Please fix the errors in the form'),
          behavior: SnackBarBehavior.floating,
          backgroundColor: AppColors.danger600,
        ),
      );
      return;
    }

    // Custom-field required-check (the form validator can't easily reach
    // into the bespoke widgets we render for non-text types).
    for (final def in _customFieldDefs) {
      if (!def.isRequired) continue;
      final v = _customFieldValues[def.key];
      final missing = v == null || (v is String && v.trim().isEmpty);
      if (missing) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text('${def.label} is required'),
            behavior: SnackBarBehavior.floating,
            backgroundColor: AppColors.danger600,
          ),
        );
        return;
      }
    }

    setState(() => _isLoading = true);

    final payload = _buildPayload();
    final notifier = ref.read(leadsProvider.notifier);
    final response = widget.isEditMode
        ? await notifier.updateLead(widget.leadId!, payload)
        : await notifier.createLead(payload);

    if (!mounted) return;
    setState(() => _isLoading = false);

    if (response.success) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(
            widget.isEditMode
                ? 'Lead updated successfully'
                : 'Lead created successfully',
          ),
          behavior: SnackBarBehavior.floating,
        ),
      );
      if (_saveAndAddAnother && !widget.isEditMode) {
        _resetFormForNextLead();
      } else {
        context.pop(true);
      }
    } else {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(response.message ?? 'Failed to save lead'),
          behavior: SnackBarBehavior.floating,
          backgroundColor: AppColors.danger600,
        ),
      );
    }
  }

  /// Reset the form to a pristine state for "Save & Add Another". We clear
  /// every user-entered field but re-apply the create-mode defaults so the
  /// next lead inherits the same currency/close-date/assignee baseline.
  void _resetFormForNextLead() {
    _formKey.currentState?.reset();
    setState(() {
      _salutation = null;
      _firstNameController.clear();
      _lastNameController.clear();
      _titleController.clear();
      _emailController.clear();
      _phoneController.clear();
      _linkedinController.clear();
      _companyController.clear();
      _jobTitleController.clear();
      _websiteController.clear();
      _industryController.clear();
      _status = LeadStatus.assigned;
      _source = '';
      _sourceDetailController.clear();
      _sourceRefController.clear();
      _consent = '';
      _rating = null;
      _opportunityAmountController.clear();
      _probabilityController.clear();
      _addressLineController.clear();
      _cityController.clear();
      _stateController.clear();
      _postcodeController.clear();
      _countryController.clear();
      _lastContacted = null;
      _nextFollowUp = null;
      _notesController.clear();
      _assignedToIds = const [];
      _tagIds = const [];
      _customFieldValues = {};
      _saveAndAddAnother = false;
      _applyCreateModeDefaults();
      _seedCustomFieldControllers();
    });
    _scrollController.animateTo(
      0,
      duration: const Duration(milliseconds: 300),
      curve: Curves.easeOut,
    );
  }

  void _scrollToFirstError() {
    // Order must mirror the visual render order so the scroll lands on the
    // FIRST failing field, not whichever happens to come earlier in the list.
    final orderedKeys = <GlobalKey>[
      _firstNameKey,
      _emailKey,
      _phoneKey,
      _linkedinKey,
      _websiteKey,
      _opportunityAmountKey,
      _probabilityKey,
    ];
    for (final key in orderedKeys) {
      final ctx = key.currentContext;
      if (ctx == null) continue;
      // Find a TextFormField state under this key, if its errorText is
      // populated, this is the first failing field.
      bool foundError = false;
      void visit(Element element) {
        if (foundError) return;
        if (element.widget is TextFormField) {
          final state = (element as StatefulElement).state;
          // FormFieldState has hasError.
          if (state is FormFieldState && state.hasError) {
            foundError = true;
          }
        }
        element.visitChildren(visit);
      }

      (ctx as Element).visitChildren(visit);
      if (foundError) {
        Scrollable.ensureVisible(
          ctx,
          alignment: 0.2,
          duration: const Duration(milliseconds: 300),
          curve: Curves.easeOut,
        );
        return;
      }
    }
  }
}
