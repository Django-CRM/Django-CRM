import 'package:flutter/foundation.dart' show setEquals;
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:intl/intl.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';
import '../../widgets/common/marketing_consent_field.dart';
import '../../core/theme/theme.dart';
import '../../data/models/industries.dart';
import '../../data/models/models.dart';
import '../../providers/auth_provider.dart';
import '../../providers/duplicates_provider.dart';
import '../../providers/lead_sources_provider.dart';
import '../../providers/leads_provider.dart';
import '../../providers/lookup_provider.dart';
import '../../services/org_date.dart';
import '../../widgets/common/common.dart';
import '../../widgets/duplicates/duplicate_notice.dart';
import '../../widgets/forms/more_details_button.dart';
import '../../widgets/forms/unsaved_changes.dart';

part 'lead_form/custom_fields.dart';
part 'lead_form/details.dart';
part 'lead_form/picker_sheets.dart';
part 'lead_form/pickers.dart';
part 'lead_form/pipeline.dart';
part 'lead_form/submit.dart';

// Salutation choices match the web form's hard-coded list and the backend's
// LEAD_SALUTATION column (free-text, but the UI restricts to these values).
const List<String> _kSalutations = ['Mr.', 'Mrs.', 'Ms.', 'Dr.', 'Prof.'];

// Currencies match the frontend's CURRENCY_CODES constant; backend column is
// a 3-letter ISO code with the same `choices`.
const List<({String code, String label})> _kCurrencies = [
  (code: 'USD', label: 'USD - Dollar'),
  (code: 'EUR', label: 'EUR - Euro'),
  (code: 'GBP', label: 'GBP - Pound'),
  (code: 'INR', label: 'INR - Rupee'),
  (code: 'CAD', label: 'CAD - Dollar'),
  (code: 'AUD', label: 'AUD - Dollar'),
  (code: 'JPY', label: 'JPY - Yen'),
  (code: 'CNY', label: 'CNY - Yuan'),
  (code: 'CHF', label: 'CHF - Franc'),
  (code: 'SGD', label: 'SGD - Dollar'),
  (code: 'AED', label: 'AED - Dirham'),
  (code: 'BRL', label: 'BRL - Real'),
  (code: 'MXN', label: 'MXN - Peso'),
  (code: 'ZAR', label: 'ZAR - Rand'),
  (code: 'QAR', label: 'QAR - Riyal'),
];

String? _countryLabel(String? code) {
  if (code == null || code.isEmpty) return null;
  for (final c in kCountries) {
    if (c.code == code) return c.label;
  }
  return code;
}

// Status → default probability % that gets pre-filled when the user picks a
// status and hasn't typed one yet. Matches the web's auto-suggest behavior.
int _suggestedProbabilityForStatus(LeadStatus status) {
  switch (status) {
    case LeadStatus.assigned:
      return 10;
    case LeadStatus.inProcess:
      return 50;
    case LeadStatus.converted:
      return 100;
    case LeadStatus.recycled:
      return 25;
    case LeadStatus.closed:
      return 0;
  }
}

// Status icons, match the source picker affordance so every classification
// row has a consistent visual leading element.
IconData _statusIcon(LeadStatus s) {
  switch (s) {
    case LeadStatus.assigned:
      return LucideIcons.userCheck;
    case LeadStatus.inProcess:
      return LucideIcons.activity;
    case LeadStatus.converted:
      return LucideIcons.checkCircle;
    case LeadStatus.recycled:
      return LucideIcons.refreshCw;
    case LeadStatus.closed:
      return LucideIcons.xCircle;
  }
}

final _emailRegex = RegExp(r'^[\w.+-]+@[\w-]+(\.[\w-]+)+$');
final _phoneAllowed = RegExp(r'[0-9+\-\s().]');

/// Lead Form Screen - Reusable for both Create and Edit
class LeadFormScreen extends ConsumerStatefulWidget {
  final String? leadId;
  final Lead? initialLead;

  const LeadFormScreen({super.key, this.leadId, this.initialLead});

  bool get isEditMode => leadId != null;

  @override
  ConsumerState<LeadFormScreen> createState() => _LeadFormScreenState();
}

// ---------------------------------------------------------------------
// Reusable inline widgets
// ---------------------------------------------------------------------

abstract class _LeadFormBase extends ConsumerState<LeadFormScreen> {
  final _formKey = GlobalKey<FormState>();
  final _scrollController = ScrollController();

  // --- Identity ---
  String? _salutation;
  final _firstNameController = TextEditingController();
  final _firstNameKey = GlobalKey();
  final _lastNameController = TextEditingController();
  final _lastNameKey = GlobalKey();
  final _titleController = TextEditingController();
  final _titleKey = GlobalKey();

  // --- Contact ---
  final _emailController = TextEditingController();
  final _emailKey = GlobalKey();
  final _phoneController = TextEditingController();
  final _phoneKey = GlobalKey();
  final _linkedinController = TextEditingController();
  final _linkedinKey = GlobalKey();

  // --- Company ---
  final _companyController = TextEditingController();
  final _companyKey = GlobalKey();
  final _jobTitleController = TextEditingController();
  final _websiteController = TextEditingController();
  final _websiteKey = GlobalKey();
  final _industryController = TextEditingController();
  final _industryKey = GlobalKey();

  // --- Classification & Deal ---
  LeadStatus _status = LeadStatus.assigned;
  // A source key, empty for none. Each of the three goes on an edit only
  // when it changed, so a source this build does not know is never
  // overwritten: the server guards older builds that cannot promise that.
  String _source = '';
  final _sourceDetailController = TextEditingController();
  final _sourceRefController = TextEditingController();
  String _consent = '';
  // Nullable to mirror the backend (rating column is blank=True). Form starts
  // unset; user explicitly picks Cold/Warm/Hot or leaves it.
  LeadRating? _rating;
  final _opportunityAmountController = TextEditingController();
  final _opportunityAmountKey = GlobalKey();
  String? _currency;
  final _probabilityController = TextEditingController();
  final _probabilityKey = GlobalKey();
  DateTime? _closeDate;

  // --- Address ---
  final _addressLineController = TextEditingController();
  final _cityController = TextEditingController();
  final _stateController = TextEditingController();
  final _postcodeController = TextEditingController();
  final _countryController = TextEditingController();

  // --- Activity ---
  DateTime? _lastContacted;
  DateTime? _nextFollowUp;

  // --- Notes ---
  final _notesController = TextEditingController();

  // --- Relationships ---
  List<String> _assignedToIds = [];
  List<String> _tagIds = [];

  // --- Custom Fields ---
  List<CustomFieldDefinition> _customFieldDefs = const [];
  Map<String, dynamic> _customFieldValues = {};
  // Reused controllers for text/number/textarea custom fields, keyed by
  // definition key. We keep them on state so typing doesn't lose focus
  // between rebuilds.
  final Map<String, TextEditingController> _customFieldControllers = {};

  /// A new lead opens with the main fields only; an edit shows them all.
  late bool _more = widget.isEditMode;

  bool _isLoading = false;
  bool _isFetchingLead = false;
  String? _fetchError;
  Lead? _existingLead;

  // Sticky-section quick-jump targets. Populated when each section is built.
  final _personSectionKey = GlobalKey();
  final _detailsSectionKey = GlobalKey();
  final _pipelineSectionKey = GlobalKey();
  final _addressSectionKey = GlobalKey();
  final _activitySectionKey = GlobalKey();
  final _relationshipsSectionKey = GlobalKey();
  final _customFieldsSectionKey = GlobalKey();
  final _notesSectionKey = GlobalKey();

  // "Save & Add Another", when true, on successful submit we reset the form
  // instead of popping back to the previous screen.
  bool _saveAndAddAnother = false;

  @override
  void initState() {
    super.initState();

    if (widget.isEditMode) {
      // Always re-fetch the full detail in edit mode. `initialLead` (when
      // present from the list-row stub) is missing address/deal/custom-field
      // data, so trusting it would let the user silently blank those fields.
      if (widget.initialLead != null) {
        _populateFromLead(widget.initialLead!);
        // A baseline from the stub, so a fetch that fails still leaves the
        // form comparable against something the user can see.
        _baseline = _snapshot();
      }
      _fetchLead();
    } else {
      _applyCreateModeDefaults();
      _baseline = _snapshot();
      // Custom fields aren't part of the create form's payload by default;
      // load them lazily after first frame so the schema picker can render.
      WidgetsBinding.instance.addPostFrameCallback((_) {
        _loadCustomFieldDefsForCreate();
      });
    }
  }

  /// Populate sensible defaults for a brand-new lead so the user doesn't have
  /// to pick currency, close date, and assignee manually for every lead.
  void _applyCreateModeDefaults() {
    final org = ref.read(selectedOrgProvider);
    _currency = org?.defaultCurrency;
    // 30-day close date is a common heuristic for fresh leads; user can
    // override (or clear). Counted from the org's day, as on the web.
    _closeDate = addDays(orgToday(), 30);

    // Self-assign: find the current user's profile in the users lookup and
    // pre-select it. Falls back to empty if the lookup hasn't loaded yet.
    final me = ref.read(currentUserProvider);
    if (me != null) {
      final users = ref.read(usersProvider);
      final myEmail = me.email.toLowerCase();
      for (final u in users) {
        if (u.email.toLowerCase() == myEmail) {
          _assignedToIds = [u.id];
          break;
        }
      }
    }
  }

  Future<void> _loadCustomFieldDefsForCreate() async {
    try {
      final defs = await ref.read(
        customFieldDefinitionsProvider('Lead').future,
      );
      if (!mounted) return;
      setState(() {
        _customFieldDefs = defs.typed;
        _seedCustomFieldControllers();
      });
    } catch (_) {
      // Soft-fail: custom fields are optional and not required to create a
      // lead. The submit will simply omit them.
    }
  }

  @override
  void dispose() {
    _firstNameController.dispose();
    _lastNameController.dispose();
    _titleController.dispose();
    _emailController.dispose();
    _phoneController.dispose();
    _linkedinController.dispose();
    _companyController.dispose();
    _jobTitleController.dispose();
    _websiteController.dispose();
    _industryController.dispose();
    _opportunityAmountController.dispose();
    _probabilityController.dispose();
    _addressLineController.dispose();
    _cityController.dispose();
    _stateController.dispose();
    _postcodeController.dispose();
    _countryController.dispose();
    _notesController.dispose();
    _sourceDetailController.dispose();
    _sourceRefController.dispose();
    for (final c in _customFieldControllers.values) {
      c.dispose();
    }
    _scrollController.dispose();
    super.dispose();
  }

  Future<void> _fetchLead() async {
    setState(() {
      _isFetchingLead = true;
      _fetchError = null;
    });

    final detail = await ref
        .read(leadsProvider.notifier)
        .getLeadDetail(widget.leadId!);

    if (!mounted) return;
    setState(() {
      _isFetchingLead = false;
      if (detail != null) {
        _existingLead = detail.lead;
        _customFieldDefs = detail.customFieldDefinitions.typed;
        _populateFromLead(detail.lead);
        _seedCustomFieldControllers();
        _baseline = _snapshot();
      } else {
        _fetchError = 'Failed to load lead';
      }
    });
  }

  void _populateFromLead(Lead lead) {
    _existingLead = lead;
    _salutation = lead.salutation;
    _firstNameController.text = lead.firstName;
    _lastNameController.text = lead.lastName;
    _titleController.text = lead.title ?? '';
    _emailController.text = lead.email;
    _phoneController.text = lead.phone ?? '';
    _linkedinController.text = lead.linkedinUrl ?? '';
    _companyController.text = lead.companyName;
    _jobTitleController.text = lead.jobTitle ?? '';
    _websiteController.text = lead.website ?? '';
    _industryController.text = lead.industry ?? '';
    _status = lead.status;
    _source = lead.source;
    _sourceDetailController.text = lead.sourceDetail;
    _sourceRefController.text = lead.sourceRef;
    _consent = lead.consent?.value ?? '';
    _rating = lead.rating;
    _opportunityAmountController.text = lead.opportunityAmount != null
        ? _formatAmount(lead.opportunityAmount!)
        : '';
    _currency = lead.currency ?? ref.read(selectedOrgProvider)?.defaultCurrency;
    _probabilityController.text = lead.probability != null
        ? lead.probability.toString()
        : '';
    _closeDate = lead.closeDate;
    _addressLineController.text = lead.addressLine ?? '';
    _cityController.text = lead.city ?? '';
    _stateController.text = lead.state ?? '';
    _postcodeController.text = lead.postcode ?? '';
    _countryController.text = lead.country ?? '';
    _lastContacted = lead.lastContacted;
    _nextFollowUp = lead.nextFollowUp;
    _notesController.text = lead.description ?? '';
    _assignedToIds = List.from(lead.assignedToIds);
    _tagIds = List.from(lead.tagIds);
    _customFieldValues = Map<String, dynamic>.from(lead.customFieldValues);
  }

  void _seedCustomFieldControllers() {
    for (final def in _customFieldDefs) {
      if (def.fieldType == CustomFieldType.text ||
          def.fieldType == CustomFieldType.textarea ||
          def.fieldType == CustomFieldType.number) {
        final existing = _customFieldControllers[def.key];
        final raw = _customFieldValues[def.key];
        final text = raw == null ? '' : raw.toString();
        if (existing == null) {
          _customFieldControllers[def.key] = TextEditingController(text: text);
        } else if (existing.text != text) {
          existing.text = text;
        }
      }
    }
  }

  String _formatAmount(double v) {
    // Drop trailing zeros / decimal point for whole numbers so the input
    // shows "5000" instead of "5000.0".
    if (v == v.truncateToDouble()) return v.toStringAsFixed(0);
    return v.toString();
  }

  /// The form as it looked when it finished loading, against the payload it
  /// would submit now.
  ///
  /// The hand-listed comparison this replaces checked ten of the create
  /// form's fields, so typing only into one of the other thirteen left
  /// without a prompt. Comparing the payload means a field cannot be
  /// forgotten: if it is submitted, it counts.
  String? _baseline;

  /// `toString` rather than `jsonEncode`, which throws on the DateTime and
  /// enum values these payloads carry. Key order is stable because the same
  /// builder produces every snapshot.
  String _snapshot() => _buildPayload().toString();

  bool get _hasUnsavedChanges => _baseline != null && _snapshot() != _baseline;

  Map<String, dynamic> _buildPayload() {
    final payload = <String, dynamic>{};

    // On an edit, status goes only when it changed. `LeadCreateSerializer
    // .validate_status` refuses ANY status on a converted lead, the same value
    // included (re-sending "converted" would convert it a second time), so
    // always sending it made every other field of a converted lead uneditable
    // from the phone. The web omits it when unchanged too.
    if (!widget.isEditMode || _status != _existingLead?.status) {
      payload['status'] = _status.value;
    }

    // Rating is nullable on the backend. Send the chosen value, or explicitly
    // null on edit when the user cleared it (so the column gets cleared too).
    if (_rating != null) {
      payload['rating'] = _rating!.value;
    } else if (widget.isEditMode) {
      payload['rating'] = null;
    }

    final loaded = _existingLead;
    if (widget.isEditMode && loaded != null) {
      // Cleared, the source travels as null: the column refuses ''.
      if (_source != loaded.source) {
        payload['source'] = _source.isEmpty ? null : _source;
      }
      final detail = _sourceDetailController.text.trim();
      if (detail != loaded.sourceDetail) payload['source_detail'] = detail;
      final reference = _sourceRefController.text.trim();
      if (reference != loaded.sourceRef) payload['source_ref'] = reference;
      if (_consent != (loaded.consent?.value ?? '')) {
        payload['marketing_consent'] = _consent;
      }
    } else if (!widget.isEditMode) {
      if (_source.isNotEmpty) payload['source'] = _source;
      final detail = _sourceDetailController.text.trim();
      if (detail.isNotEmpty) payload['source_detail'] = detail;
      final reference = _sourceRefController.text.trim();
      if (reference.isNotEmpty) payload['source_ref'] = reference;
      if (_consent.isNotEmpty) payload['marketing_consent'] = _consent;
    }

    void putOptionalString(String key, String value) {
      final trimmed = value.trim();
      if (trimmed.isNotEmpty || widget.isEditMode) {
        payload[key] = trimmed.isEmpty ? null : trimmed;
      }
    }

    // A blank name goes as null: the API refuses an empty string for one.
    putOptionalString('first_name', _firstNameController.text);
    putOptionalString('last_name', _lastNameController.text);
    putOptionalString('email', _emailController.text);
    putOptionalString('company_name', _companyController.text);
    putOptionalString('title', _titleController.text);
    putOptionalString('salutation', _salutation ?? '');
    putOptionalString('job_title', _jobTitleController.text);
    putOptionalString('website', _websiteController.text);
    putOptionalString('linkedin_url', _linkedinController.text);
    putOptionalString('industry', _industryController.text);
    putOptionalString('description', _notesController.text);
    putOptionalString('address_line', _addressLineController.text);
    putOptionalString('city', _cityController.text);
    putOptionalString('state', _stateController.text);
    putOptionalString('postcode', _postcodeController.text);
    putOptionalString('country', _countryController.text);

    // Phone: backend validator rejects the empty string, so only include it
    // when non-empty even in edit mode (server treats missing key as
    // "leave unchanged").
    final phone = _phoneController.text.trim();
    if (phone.isNotEmpty) {
      payload['phone'] = phone;
    } else if (widget.isEditMode && (_existingLead?.phone ?? '').isNotEmpty) {
      // User cleared the phone in edit mode, null clears the column.
      payload['phone'] = null;
    }

    // Numbers & currency
    final amountText = _opportunityAmountController.text.trim();
    if (amountText.isNotEmpty) {
      final parsed = double.tryParse(amountText);
      if (parsed != null) payload['opportunity_amount'] = parsed;
    } else if (widget.isEditMode) {
      payload['opportunity_amount'] = null;
    }
    if (_currency != null && _currency!.isNotEmpty) {
      payload['currency'] = _currency;
    } else if (widget.isEditMode) {
      payload['currency'] = null;
    }
    final probText = _probabilityController.text.trim();
    if (probText.isNotEmpty) {
      final parsed = int.tryParse(probText);
      if (parsed != null) payload['probability'] = parsed;
    } else if (widget.isEditMode) {
      payload['probability'] = null;
    }

    // Dates
    payload['close_date'] = _formatDate(_closeDate);
    payload['last_contacted'] = _formatDate(_lastContacted);
    payload['next_follow_up'] = _formatDate(_nextFollowUp);

    // On an edit, each list goes only when its selection changed. Lead PATCH
    // leaves an absent list alone but replaces a present one with the ACTIVE
    // ids in it, and the pickers offer active people and tags only, so sending
    // both on every save dropped each archived tag and deactivated assignee
    // whatever the save was for. Sent, an empty list clears the M2M.
    if (!widget.isEditMode ||
        !setEquals(
          _assignedToIds.toSet(),
          _existingLead?.assignedToIds.toSet(),
        )) {
      payload['assigned_to'] = _assignedToIds;
    }
    if (!widget.isEditMode ||
        !setEquals(_tagIds.toSet(), _existingLead?.tagIds.toSet())) {
      payload['tags'] = _tagIds;
    }

    // Custom fields, only send when the org has defined any, to avoid
    // overwriting unrelated keys.
    if (_customFieldDefs.isNotEmpty) {
      payload['custom_fields'] = _customFieldValues;
    }

    return payload;
  }

  String? _formatDate(DateTime? d) {
    if (d == null) return null;
    return DateFormat('yyyy-MM-dd').format(d);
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

  // ---------------------------------------------------------------------
  // Section: Person
  // ---------------------------------------------------------------------

  // ---------------------------------------------------------------------
  // Section: Details
  // ---------------------------------------------------------------------

  // ---------------------------------------------------------------------
  // Section: Pipeline & Deal
  // ---------------------------------------------------------------------

  // ---------------------------------------------------------------------
  // Section: Address
  // ---------------------------------------------------------------------

  // ---------------------------------------------------------------------
  // Section: Activity Dates
  // ---------------------------------------------------------------------

  // ---------------------------------------------------------------------
  // Section: Relationships
  // ---------------------------------------------------------------------

  // ---------------------------------------------------------------------
  // Section: Custom Fields
  // ---------------------------------------------------------------------

  // ---------------------------------------------------------------------
  // Shared field widgets
  // ---------------------------------------------------------------------

  // ---------------------------------------------------------------------
  // Pickers
  // ---------------------------------------------------------------------
}

class _LeadFormScreenState extends _LeadFormBase
    with
        _LeadFormPickers,
        _LeadFormSubmit,
        _LeadFormDetails,
        _LeadFormPipeline,
        _LeadFormCustomFields {
  @override
  Widget build(BuildContext context) {
    return UnsavedChangesGuard(
      hasUnsavedChanges: () => _hasUnsavedChanges,
      isSaving: _isLoading,
      child: Scaffold(
        backgroundColor: AppColors.surface,
        appBar: AppBar(
          title: Text(widget.isEditMode ? 'Edit Lead' : 'New Lead'),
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
        bottomNavigationBar: _isFetchingLead || _fetchError != null
            ? null
            : _buildStickyBottomBar(),
      ),
    );
  }

  Widget _buildBody() {
    if (_isFetchingLead && _existingLead == null) {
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
            TextButton(onPressed: _fetchLead, child: const Text('Retry')),
          ],
        ),
      );
    }

    return Form(
      key: _formKey,
      child: Column(
        children: [
          if (_more) _buildSectionChipsBar(),
          Expanded(
            child: SingleChildScrollView(
              controller: _scrollController,
              padding: const EdgeInsets.fromLTRB(24, 24, 24, 32),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  _buildSectionTitle('Person'),
                  const SizedBox(height: 16),
                  _buildPersonSection(),
                  const SizedBox(height: 32),
                  KeyedSubtree(
                    key: _notesSectionKey,
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        _buildSectionTitle('Notes'),
                        const SizedBox(height: 16),
                        TextAreaField(
                          label: 'Description',
                          hint: 'Add any additional notes about this lead...',
                          controller: _notesController,
                          maxLines: 4,
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(height: 32),
                  if (!_more)
                    MoreDetailsButton(
                      onPressed: () => setState(() => _more = true),
                    )
                  else ...[
                    _buildSectionTitle('Details'),
                    const SizedBox(height: 16),
                    _buildDetailsSection(),
                    const SizedBox(height: 32),
                    _buildSectionTitle('Pipeline & Deal'),
                    const SizedBox(height: 16),
                    _buildPipelineSection(),
                    const SizedBox(height: 32),
                    _buildSectionTitle('Address'),
                    const SizedBox(height: 16),
                    _buildAddressSection(),
                    const SizedBox(height: 32),
                    _buildSectionTitle('Activity Dates'),
                    const SizedBox(height: 16),
                    _buildActivitySection(),
                    const SizedBox(height: 32),
                    _buildSectionTitle('Relationships'),
                    const SizedBox(height: 16),
                    _buildRelationshipsSection(),
                  ],
                  if (_customFieldDefs.isNotEmpty) ...[
                    const SizedBox(height: 32),
                    _buildSectionTitle('Custom fields'),
                    const SizedBox(height: 16),
                    _buildCustomFieldsSection(),
                  ],
                  const SizedBox(height: 16),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }

  /// Horizontal pill strip pinned above the scroll view, taps scroll the form
  /// to that section. Helps when the form gets long; sections like Notes,
  /// Custom Fields, and Relationships are otherwise a long scroll away.
  Widget _buildSectionChipsBar() {
    final chips = <({String label, GlobalKey key, IconData icon})>[
      (label: 'Person', key: _personSectionKey, icon: LucideIcons.user),
      (label: 'Notes', key: _notesSectionKey, icon: LucideIcons.fileText),
      (label: 'Details', key: _detailsSectionKey, icon: LucideIcons.building2),
      (label: 'Pipeline', key: _pipelineSectionKey, icon: LucideIcons.activity),
      (label: 'Address', key: _addressSectionKey, icon: LucideIcons.mapPin),
      (label: 'Activity', key: _activitySectionKey, icon: LucideIcons.calendar),
      (
        label: 'Relations',
        key: _relationshipsSectionKey,
        icon: LucideIcons.users,
      ),
      if (_customFieldDefs.isNotEmpty)
        (
          label: 'Custom',
          key: _customFieldsSectionKey,
          icon: LucideIcons.settings2,
        ),
    ];

    return Container(
      decoration: BoxDecoration(
        color: AppColors.surface,
        border: Border(bottom: BorderSide(color: AppColors.border)),
      ),
      child: SingleChildScrollView(
        scrollDirection: Axis.horizontal,
        padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
        child: Row(
          children: [
            for (final chip in chips)
              Padding(
                padding: const EdgeInsets.only(right: 8),
                child: ActionChip(
                  avatar: Icon(chip.icon, size: 14),
                  label: Text(chip.label),
                  visualDensity: VisualDensity.compact,
                  materialTapTargetSize: MaterialTapTargetSize.shrinkWrap,
                  side: BorderSide(color: AppColors.border),
                  backgroundColor: AppColors.gray50,
                  labelStyle: AppTypography.caption.copyWith(
                    color: AppColors.textPrimary,
                    fontWeight: FontWeight.w500,
                  ),
                  onPressed: () => _jumpToSection(chip.key),
                ),
              ),
          ],
        ),
      ),
    );
  }

  void _jumpToSection(GlobalKey key) {
    final ctx = key.currentContext;
    if (ctx == null) return;
    Scrollable.ensureVisible(
      ctx,
      alignment: 0.05,
      duration: const Duration(milliseconds: 300),
      curve: Curves.easeOut,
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
                label: widget.isEditMode ? 'Update Lead' : 'Create Lead',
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
}
