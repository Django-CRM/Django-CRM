part of '../deal_form_screen.dart';

mixin _DealFormSubmit on _DealFormBase {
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

    // A won stage needs an amount and any closed stage a close date, by kind,
    // as the serializer rules. Caught here for a useful message instead of a
    // generic 400.
    final closeProblem = dealCloseProblem(
      kind: _stageKind,
      stageLabel: _stageLabel,
      amount: double.tryParse(_amountController.text.trim()),
      closeDate: _closeDate,
    );
    if (closeProblem != null) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(closeProblem.message),
          behavior: SnackBarBehavior.floating,
          backgroundColor: AppColors.danger600,
        ),
      );
      if (closeProblem.field == 'amount') {
        Scrollable.ensureVisible(
          _amountKey.currentContext ?? context,
          alignment: 0.2,
          duration: const Duration(milliseconds: 300),
          curve: Curves.easeOut,
        );
      }
      return;
    }

    // Required custom fields. The form validator can't reach inside the CF
    // editor's bespoke inputs, so we check here before submit.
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

    final deal = _buildDeal();
    final notifier = ref.read(dealsProvider.notifier);

    final withLeadSource = _leadSource != (_existingDeal?.leadSource ?? '');
    final response = widget.isEditMode
        ? await notifier.updateDeal(
            widget.dealId!,
            deal,
            withLeadSource: withLeadSource,
          )
        : await notifier.createDeal(deal, withLeadSource: withLeadSource);

    if (!mounted) return;
    setState(() => _isLoading = false);

    if (response.success) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(
            widget.isEditMode
                ? 'Deal updated successfully'
                : 'Deal created successfully',
          ),
          behavior: SnackBarBehavior.floating,
        ),
      );
      if (_saveAndAddAnother && !widget.isEditMode) {
        _resetFormForNextDeal();
      } else {
        context.pop(true);
      }
    } else {
      final err = response.error ?? 'Failed to save deal';
      // Backend rejects duplicate names with this exact phrase. Attach it as
      // a Name-field error so the user sees it inline next to the offending
      // input; revalidate so the form picks it up.
      if (err.toLowerCase().contains('already exists')) {
        setState(() => _serverNameError = err);
        _formKey.currentState?.validate();
        _scrollToFirstError();
      }
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(err),
          behavior: SnackBarBehavior.floating,
          backgroundColor: AppColors.danger600,
        ),
      );
    }
  }

  void _resetFormForNextDeal() {
    _formKey.currentState?.reset();
    setState(() {
      _nameController.clear();
      _amountController.clear();
      _notesController.clear();
      _opportunityType = OpportunityType.unspecified;
      _leadSource = '';
      _probabilityUserEdited = false;
      _closeDateUserEdited = false;
      _closeDate = null;
      // The next deal goes into the same pipeline, at its start.
      _applyStage(_pipeline?.firstOpenStage);
      _selectedContactIds = [];
      _selectedAssignedToIds = [];
      _selectedTeamIds = [];
      _selectedTagIds = [];
      _customFieldValues = {};
      _serverNameError = null;
      _saveAndAddAnother = false;
      _existingDeal = null;
      _applyCreateModeDefaults();
    });
    _scrollController.animateTo(
      0,
      duration: const Duration(milliseconds: 300),
      curve: Curves.easeOut,
    );
  }

  void _scrollToFirstError() {
    // Visual order matters: scroll lands on the FIRST failing field.
    final orderedKeys = <GlobalKey>[_nameKey, _amountKey, _probabilityKey];
    for (final key in orderedKeys) {
      final ctx = key.currentContext;
      if (ctx == null) continue;
      bool foundError = false;
      void visit(Element element) {
        if (foundError) return;
        if (element.widget is TextFormField) {
          final state = (element as StatefulElement).state;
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
