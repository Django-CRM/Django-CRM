import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';
import '../../core/theme/theme.dart';
import '../../data/models/models.dart';
import '../../providers/auth_provider.dart';
import '../../providers/deal_pipelines_provider.dart';
import '../../providers/deals_provider.dart';
import '../../providers/lead_sources_provider.dart';
import '../../providers/lookup_provider.dart';
import '../../services/org_date.dart';
import '../../widgets/common/common.dart';
import '../../widgets/forms/unsaved_changes.dart';
import '../../widgets/forms/custom_fields_form.dart';
import '../../widgets/forms/quick_add.dart';

part 'deal_form/fields.dart';
part 'deal_form/picker_sheets.dart';
part 'deal_form/pickers.dart';
part 'deal_form/sections.dart';
part 'deal_form/submit.dart';

/// Deal Form Screen - Reusable for both Create and Edit
class DealFormScreen extends ConsumerStatefulWidget {
  final String? dealId;
  final Deal? initialDeal;
  // Pre-fills the Account field when the user lands here from an Account's
  // "New Opportunity" action. Mirrors web's ?accountId= query param.
  final String? accountId;

  const DealFormScreen({
    super.key,
    this.dealId,
    this.initialDeal,
    this.accountId,
  });

  bool get isEditMode => dealId != null;

  @override
  ConsumerState<DealFormScreen> createState() => _DealFormScreenState();
}

abstract class _DealFormBase extends ConsumerState<DealFormScreen> {
  final _formKey = GlobalKey<FormState>();
  final _scrollController = ScrollController();
  final _nameController = TextEditingController();
  final _amountController = TextEditingController();
  final _probabilityController = TextEditingController();
  final _notesController = TextEditingController();

  // Field keys for scroll-to-first-error.
  final _nameKey = GlobalKey();
  final _amountKey = GlobalKey();
  final _probabilityKey = GlobalKey();

  // The deal's pipeline and stage code. A new deal starts with neither and
  // takes the default pipeline's first open stage once the pipelines load;
  // sent before then, the server makes the same choice.
  String? _pipelineId;
  String _stageCode = '';
  // Default to "Not Specified", matches web's empty placeholder. The backend
  // column is nullable; auto-stamping NEW_BUSINESS on every create silently
  // miscategorizes data.
  OpportunityType _opportunityType = OpportunityType.unspecified;
  // A source key, empty for none, sent only when the user picks another one
  // so a source this build does not know is never overwritten.
  String _leadSource = '';
  Currency _currency = Currency.usd;
  DateTime? _closeDate;
  bool _isLoading = false;
  bool _isFetchingDeal = false;
  String? _fetchError;
  Deal? _existingDeal;

  // Selector state
  String? _selectedAccountId;
  List<String> _selectedContactIds = [];
  List<String> _selectedAssignedToIds = [];
  List<String> _selectedTeamIds = [];
  List<String> _selectedTagIds = [];

  // Custom fields, schema-driven JSONField on Opportunity. Loaded lazily so
  // the form renders before the lookup resolves.
  List<CustomFieldDefinition> _customFieldDefs = const [];
  Map<String, dynamic> _customFieldValues = {};

  // Tracks whether the user manually edited the probability. Once true, the
  // stage picker stops overwriting it (otherwise switching stages clobbers a
  // typed value).
  bool _probabilityUserEdited = false;

  // Same idea for the close date, once the user picks one explicitly, stage
  // changes stop auto-suggesting. Clearing the date via the X button resets
  // this so the next stage change can suggest again.
  bool _closeDateUserEdited = false;

  // "Save & Add Another", when set, on a successful create we reset the form
  // instead of popping. Edit mode never shows the button.
  bool _saveAndAddAnother = false;

  // Server-side validation error attached to the Name field. Currently used
  // for the backend's "Opportunity already exists with this name" check; the
  // validator returns this when set, then we clear it on the next edit.
  String? _serverNameError;

  List<DealPipeline> get _pipelines =>
      ref.read(dealPipelinesProvider).value ?? const [];
  DealPipeline? get _pipeline => dealPipelineOf(_pipelines, _pipelineId);
  DealPipelineStage? get _stage => _pipeline?.stageByCode(_stageCode);

  /// What the chosen stage means. Before the pipelines load, the kind the
  /// deal arrived with; a new deal is open either way.
  String get _stageKind =>
      _stage?.kind ??
      (_stageCode == _existingDeal?.stage ? _existingDeal?.stageKind : null) ??
      dealStageOpen;

  String get _stageLabel =>
      _stage?.label ??
      (_stageCode == _existingDeal?.stage ? _existingDeal?.stageLabel : null) ??
      (_stageCode.isEmpty
          ? 'First open stage'
          : legacyDealStageLabel(_stageCode));

  Color get _stageColor {
    final stage = _stage;
    final pipeline = _pipeline;
    if (stage != null && pipeline != null) return pipeline.colorOf(stage);
    return dealStageColor(_stageKind, 0);
  }

  int get _defaultProbability => dealStageProbability(_stageCode, _stageKind);

  /// Point the form at [stage], carrying the probability and the suggested
  /// close date along unless the user has set them. Callers wrap it in
  /// `setState`.
  void _applyStage(DealPipelineStage? stage) {
    final previousDefault = _defaultProbability.toString();
    _stageCode = stage?.code ?? '';
    // Auto-update probability only when the user hasn't typed anything yet,
    // or when the current value is still the previous stage's default (so
    // an edit is never clobbered).
    final current = _probabilityController.text.trim();
    if (!_probabilityUserEdited || current == previousDefault) {
      _probabilityController.text = _defaultProbability.toString();
      _probabilityUserEdited = false;
    }
    // Re-suggest the close date from the new stage's expected days, but only
    // on a new deal, and only while the user hasn't picked one themselves.
    if (!widget.isEditMode && !_closeDateUserEdited) {
      _closeDate = _suggestedCloseDateFor(stage);
    }
  }

  /// A new deal lands in the default pipeline's first open stage, once the
  /// pipelines are known. Loading them is no edit, so a form nobody touched
  /// stays clean.
  void _adoptDefaultPipeline(List<DealPipeline> pipelines) {
    if (widget.isEditMode || _pipelineId != null || _stageCode.isNotEmpty) {
      return;
    }
    final pipeline = activeDealPipeline(pipelines, null);
    if (pipeline == null) return;
    final clean = !_hasUnsavedChanges;
    _pipelineId = pipeline.id;
    _applyStage(pipeline.firstOpenStage);
    if (clean && _baseline != null) _baseline = _snapshot();
  }

  @override
  void initState() {
    super.initState();
    _probabilityController.text = _defaultProbability.toString();
    ref.listenManual(dealPipelinesProvider, (_, next) {
      final pipelines = next.value;
      if (pipelines != null && mounted) {
        setState(() => _adoptDefaultPipeline(pipelines));
      }
    });

    if (widget.initialDeal != null) {
      _populateFromDeal(widget.initialDeal!);
      _baseline = _snapshot();
    } else if (widget.isEditMode) {
      _fetchDeal();
    } else {
      _applyCreateModeDefaults();
      _adoptDefaultPipeline(_pipelines);
      _baseline = _snapshot();
      WidgetsBinding.instance.addPostFrameCallback((_) {
        _loadCustomFieldDefsForCreate();
      });
    }
  }

  /// Sensible defaults for a brand-new deal: org's currency, a stage-aware
  /// suggested close date, and the account from the route if one was passed.
  void _applyCreateModeDefaults() {
    final org = ref.read(selectedOrgProvider);
    _currency = Currency.fromString(org?.defaultCurrency);
    _closeDate = _suggestedCloseDateFor(_stage);
    if (widget.accountId != null && widget.accountId!.isNotEmpty) {
      _selectedAccountId = widget.accountId;
    }
  }

  /// Pre-fills close date from the stage's expected days. Returns null for a
  /// stage that never ages, closed ones included: those dates are the user's.
  DateTime? _suggestedCloseDateFor(DealPipelineStage? stage) {
    final days = stage?.expectedDays;
    if (days == null) return null;
    return addDays(orgToday(), days);
  }

  Future<void> _loadCustomFieldDefsForCreate() async {
    try {
      final defs = await ref.read(
        customFieldDefinitionsProvider('Opportunity').future,
      );
      if (!mounted) return;
      setState(() => _customFieldDefs = defs.typed);
    } catch (_) {
      // Soft-fail: custom fields are optional.
    }
  }

  @override
  void dispose() {
    _scrollController.dispose();
    _nameController.dispose();
    _amountController.dispose();
    _probabilityController.dispose();
    _notesController.dispose();
    super.dispose();
  }

  Future<void> _fetchDeal() async {
    setState(() {
      _isFetchingDeal = true;
      _fetchError = null;
    });

    // Fetch the deal and the org's custom-field schema in parallel so edit
    // mode can render the CF editor without a second loading state.
    final results = await Future.wait([
      ref.read(dealsProvider.notifier).getDeal(widget.dealId!),
      ref
          .read(customFieldDefinitionsProvider('Opportunity').future)
          .catchError((_) => <CustomFieldDefinition>[]),
    ]);

    if (!mounted) return;
    setState(() {
      _isFetchingDeal = false;
      final deal = results[0] as Deal?;
      _customFieldDefs = (results[1] as List<CustomFieldDefinition>).typed;
      if (deal != null) {
        _existingDeal = deal;
        _populateFromDeal(deal);
        _baseline = _snapshot();
      } else {
        _fetchError = 'Failed to load deal';
      }
    });
  }

  void _populateFromDeal(Deal deal) {
    _existingDeal = deal;
    _nameController.text = deal.title;
    _amountController.text = deal.value > 0
        ? deal.value.toStringAsFixed(2)
        : '';
    _probabilityController.text = deal.probability.toString();
    // In edit mode the existing values are by definition the source of truth.
    // Treat them as user-edited so stage changes don't clobber them.
    _probabilityUserEdited = true;
    _closeDateUserEdited = deal.closeDate != null;
    _notesController.text = deal.notes ?? '';
    _pipelineId = deal.pipelineId;
    _stageCode = deal.stage;
    _opportunityType = deal.opportunityType;
    _leadSource = deal.leadSource;
    _currency = deal.currency;
    _closeDate = deal.closeDate;
    _selectedAccountId = deal.accountId;
    _selectedContactIds = List.from(deal.contactIds);
    _selectedAssignedToIds = List.from(deal.assignedToIds);
    _selectedTeamIds = List.from(deal.teamIds);
    _selectedTagIds = List.from(deal.tagIds);
    _customFieldValues = Map<String, dynamic>.from(deal.customFieldValues);
  }

  /// The form as it looked when it finished loading, against the payload it
  /// would submit now.
  ///
  /// The hand-listed comparison this replaces ignored stage, currency, close date,
  /// probability, type and source on a new deal, so choosing any of them and
  /// pressing back lost them with no prompt. Comparing the payload means a field cannot be
  /// forgotten: if it is submitted, it counts.
  String? _baseline;

  /// `toJson` is the submitted payload and excludes the fields `_buildDeal`
  /// derives from lookups, so a provider warming up cannot read as an edit. Key order is stable because the same
  /// builder produces every snapshot.
  String _snapshot() => _buildDeal().toJson(withLeadSource: true).toString();

  bool get _hasUnsavedChanges => _baseline != null && _snapshot() != _baseline;

  Deal _buildDeal() {
    final amount = double.tryParse(_amountController.text.trim()) ?? 0.0;
    final probability =
        int.tryParse(_probabilityController.text.trim()) ?? _defaultProbability;

    // Get account name from lookup
    final accounts = ref.read(accountOptionsProvider);
    final account = accounts
        .where((a) => a.id == _selectedAccountId)
        .firstOrNull;

    return Deal(
      id: widget.dealId ?? '',
      title: _nameController.text.trim(),
      value: amount,
      pipelineId: _pipelineId,
      stage: _stageCode,
      probability: probability,
      closeDate: _closeDate,
      companyName: account?.name ?? _existingDeal?.companyName ?? '',
      accountId: _selectedAccountId,
      assignedTo: _existingDeal?.assignedTo ?? '',
      assignedToIds: _selectedAssignedToIds,
      // Backend has no priority field; we preserve whatever the existing
      // deal had so the UI-only flag round-trips.
      priority: _existingDeal?.priority ?? Priority.medium,
      labels: _existingDeal?.labels ?? [],
      tagIds: _selectedTagIds,
      contactIds: _selectedContactIds,
      teamIds: _selectedTeamIds,
      notes: _notesController.text.trim().isEmpty
          ? null
          : _notesController.text.trim(),
      opportunityType: _opportunityType,
      leadSource: _leadSource,
      currency: _currency,
      createdAt: _existingDeal?.createdAt ?? DateTime.now(),
      updatedAt: DateTime.now(),
      customFieldValues: _customFieldValues,
    );
  }
}

class _DealFormScreenState extends _DealFormBase
    with _DealFormFields, _DealFormPickers, _DealFormSubmit, _DealFormSections {
  @override
  Widget build(BuildContext context) {
    return UnsavedChangesGuard(
      hasUnsavedChanges: () => _hasUnsavedChanges,
      isSaving: _isLoading,
      child: Scaffold(
        backgroundColor: AppColors.surface,
        appBar: AppBar(
          title: Text(widget.isEditMode ? 'Edit Deal' : 'New Deal'),
          backgroundColor: AppColors.surface,
          elevation: 0,
          scrolledUnderElevation: 1,
          leading: IconButton(
            icon: const Icon(LucideIcons.chevronLeft),
            tooltip: 'Back',
            onPressed: _isLoading
                ? null
                : () =>
                      leaveForm(context, hasUnsavedChanges: _hasUnsavedChanges),
          ),
        ),
        body: _buildBody(),
        bottomNavigationBar: _isFetchingDeal || _fetchError != null
            ? null
            : _buildStickyBottomBar(),
      ),
    );
  }

  Widget _buildStickyBottomBar() {
    return Container(
      decoration: BoxDecoration(
        color: AppColors.surface,
        border: Border(top: BorderSide(color: AppColors.border)),
      ),
      child: SafeArea(
        top: false,
        child: Padding(
          padding: const EdgeInsets.fromLTRB(16, 12, 16, 12),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              PrimaryButton(
                label: widget.isEditMode ? 'Update Deal' : 'Create Deal',
                onPressed: _isLoading
                    ? null
                    : () {
                        _saveAndAddAnother = false;
                        _handleSubmit();
                      },
                isLoading: _isLoading && !_saveAndAddAnother,
              ),
              if (!widget.isEditMode) ...[
                const SizedBox(height: 8),
                TextButton.icon(
                  onPressed: _isLoading
                      ? null
                      : () {
                          _saveAndAddAnother = true;
                          _handleSubmit();
                        },
                  icon: _isLoading && _saveAndAddAnother
                      ? const SizedBox(
                          width: 14,
                          height: 14,
                          child: CircularProgressIndicator(strokeWidth: 1.5),
                        )
                      : Icon(LucideIcons.plus, size: 16),
                  label: const Text('Save & Add Another'),
                  style: TextButton.styleFrom(
                    foregroundColor: AppColors.primary600,
                  ),
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }

  Widget _buildBody() {
    if (_isFetchingDeal) {
      return const Center(child: CircularProgressIndicator());
    }

    if (_fetchError != null) {
      return Center(
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Icon(LucideIcons.alertCircle, size: 48, color: AppColors.danger500),
            const SizedBox(height: 16),
            Text(
              _fetchError!,
              style: AppTypography.body.copyWith(
                color: AppColors.textSecondary,
              ),
            ),
            const SizedBox(height: 16),
            TextButton(onPressed: _fetchDeal, child: const Text('Retry')),
          ],
        ),
      );
    }

    return Form(
      key: _formKey,
      child: SingleChildScrollView(
        controller: _scrollController,
        padding: const EdgeInsets.fromLTRB(24, 24, 24, 32),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            // Basic Information Section
            _buildSectionTitle('Basic Information'),
            const SizedBox(height: 16),
            _buildBasicFields(),

            const SizedBox(height: 32),

            // Deal Details Section
            _buildSectionTitle('Deal Details'),
            const SizedBox(height: 16),
            _buildDealDetailsFields(),

            const SizedBox(height: 32),

            // Relationships Section
            _buildSectionTitle('Relationships'),
            const SizedBox(height: 16),
            _buildRelationshipFields(),

            const SizedBox(height: 32),

            // Classification Section
            _buildSectionTitle('Classification'),
            const SizedBox(height: 16),
            _buildClassificationFields(),

            if (_customFieldDefs.isNotEmpty) ...[
              const SizedBox(height: 32),
              _buildSectionTitle('Custom fields'),
              const SizedBox(height: 16),
              CustomFieldsForm(
                targetModel: 'Opportunity',
                values: _customFieldValues,
                onChanged: (next) => setState(() => _customFieldValues = next),
              ),
            ],

            const SizedBox(height: 32),

            // Notes Section
            _buildSectionTitle('Notes'),
            const SizedBox(height: 16),
            TextAreaField(
              label: 'Notes',
              hint: 'Add any additional notes about this deal...',
              controller: _notesController,
              maxLines: 4,
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildSectionTitle(String title) {
    return Text(
      title.toUpperCase(),
      style: AppTypography.overline.copyWith(
        color: AppColors.textSecondary,
        letterSpacing: 1.2,
      ),
    );
  }
}
