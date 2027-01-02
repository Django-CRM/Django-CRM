import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';
import 'package:url_launcher/url_launcher.dart';
import '../../core/theme/theme.dart';
import '../../data/api/schema.g.dart' as api;
import '../../data/models/interaction.dart';
import '../../data/models/models.dart';
import '../../data/models/lead_board.dart' show LeadStageRef;
import '../../data/models/scoring_rule.dart' show pointsText;
import '../../providers/auth_provider.dart';
import '../../providers/duplicates_provider.dart';
import '../../providers/email_templates_provider.dart';
import '../../providers/interactions_provider.dart';
import '../../providers/lead_sources_provider.dart';
import '../../providers/leads_provider.dart';
import '../../providers/lookup_provider.dart';
import '../../providers/org_modules_provider.dart';
import '../../config/api_config.dart';
import '../../services/after_tap.dart';
import '../../services/attachment_upload.dart';
import '../../services/org_date.dart';
import '../../services/campaign_text.dart';
import '../../services/money_format.dart';
import '../../utils/web_uri.dart';
import '../../widgets/email/choose_email.dart';
import '../../widgets/common/record_buttons.dart';
import '../../widgets/common/personal_data_export.dart';
import '../../widgets/common/record_history.dart';
import '../../widgets/common/common.dart';
import '../../widgets/duplicates/duplicates_panel.dart';
import '../../widgets/interactions/after_tap_logging.dart';
import '../../widgets/interactions/record_timeline.dart';
import '../../widgets/objects/related_objects_section.dart';

part 'lead_detail/actions.dart';
part 'lead_detail/details.dart';
part 'lead_detail/files.dart';
part 'lead_detail/notes.dart';
part 'lead_detail/overview.dart';
part 'lead_detail/widgets.dart';

/// Lead Detail Screen
/// Shows lead info with tabs: Overview, Timeline, Notes
class LeadDetailScreen extends ConsumerStatefulWidget {
  final String leadId;

  const LeadDetailScreen({super.key, required this.leadId});

  @override
  ConsumerState<LeadDetailScreen> createState() => _LeadDetailScreenState();
}

abstract class _LeadDetailBase extends ConsumerState<LeadDetailScreen>
    with SingleTickerProviderStateMixin, AfterTapLogging<LeadDetailScreen> {
  late TabController _tabController;
  final TextEditingController _noteController = TextEditingController();

  Lead? _lead;
  List<CustomFieldDefinition> _customFieldDefinitions = const [];
  List<AssignableUser> _assignableUsers = const [];
  LeadStageRef? _stage;
  List<({String name, int points})> _scoreRules = const [];
  bool _canDelete = false;
  bool _isLoading = true;
  bool _isAddingNote = false;
  bool _isUploadingAttachment = false;
  String? _error;

  /// True when the server answered 404, which it does for a lead that does
  /// not exist and for one this user may not open alike. Any other failure
  /// (offline, a 500) is "could not load", never "not found".
  bool _notFound = false;

  @override
  void initState() {
    super.initState();
    // 4 tabs: Overview, Timeline, Notes, Files. Files always renders so users
    // can recover from "where did that PDF go?" without leaving the app.
    _tabController = TabController(length: 4, vsync: this);
    _fetchLead();
  }

  @override
  void dispose() {
    _tabController.dispose();
    _noteController.dispose();
    super.dispose();
  }

  Future<void> _fetchLead() async {
    // Only show the full-page spinner on the first load. Subsequent refreshes
    // (after add/delete note, status change, pull-to-refresh, returning from
    // edit) update silently so the user keeps their scroll position and
    // selected tab instead of seeing the page blank out.
    final isInitialLoad = _lead == null;
    setState(() {
      if (isInitialLoad) _isLoading = true;
      _error = null;
    });

    ref.invalidate(
      recordDuplicatesProvider((DuplicateModule.leads, widget.leadId)),
    );
    ref.invalidate(recordInteractionsProvider(_target));
    var notFound = false;
    final detail = await ref
        .read(leadsProvider.notifier)
        .getLeadDetail(widget.leadId, onNotFound: () => notFound = true);

    if (mounted) {
      setState(() {
        _isLoading = false;
        if (detail != null) {
          _lead = detail.lead;
          _customFieldDefinitions = detail.customFieldDefinitions;
          _assignableUsers = detail.assignableUsers;
          _stage = detail.stage;
          _scoreRules = detail.scoreRules;
          _canDelete = detail.canDelete;
        } else if (isInitialLoad) {
          _notFound = notFound;
          _error = notFound
              ? 'It may have been deleted, or you may not have access to it'
              : 'Check your connection and try again';
        }
      });
    }
  }

  InteractionTarget get _target =>
      (home: InteractionHome.lead, id: widget.leadId);

  @override
  void onInteractionLogged() => _fetchLead();

  void _snackBar(String message) {
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(content: Text(message), behavior: SnackBarBehavior.floating),
    );
  }

  Widget _buildCard({
    required String title,
    required Widget child,
    Widget? action,
  }) {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: AppColors.surface,
        borderRadius: AppLayout.borderRadiusLg,
        border: Border.all(color: AppColors.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Text(
                title,
                style: AppTypography.overline.copyWith(
                  color: AppColors.textSecondary,
                ),
              ),
              ?action,
            ],
          ),
          const SizedBox(height: 12),
          child,
        ],
      ),
    );
  }

  // ----- New actions (batch E) -----

  Color _getStatusColor(LeadStatus status) {
    // Use the color defined in the enum
    return status.color;
  }

  String _formatDate(DateTime date) {
    final months = [
      'Jan',
      'Feb',
      'Mar',
      'Apr',
      'May',
      'Jun',
      'Jul',
      'Aug',
      'Sep',
      'Oct',
      'Nov',
      'Dec',
    ];
    return '${months[date.month - 1]} ${date.day}, ${date.year}';
  }

  bool get _hasPhone => _lead?.phone != null && _lead!.phone!.trim().isNotEmpty;
  bool get _hasEmail => (_lead?.email.trim().isNotEmpty ?? false);

  Future<void> _launch(Uri uri, {String? failureLabel}) async {
    // canLaunchUrl returns false on Android 11+ for tel:/mailto:/sms: unless
    // <queries> is declared, so we skip the gate and surface failures via
    // the snackbar, matches the pattern used in LeadCard.
    var ok = false;
    try {
      ok = await launchUrl(uri);
    } catch (_) {
      // No app takes it. Uncaught, the crash report would carry the address.
    }
    if (!ok) _sayNotOpened(failureLabel ?? 'Could not open ${uri.scheme}');
  }

  void _sayNotOpened(String message) {
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(content: Text(message), behavior: SnackBarBehavior.floating),
    );
  }

  /// "Maria" in "Log this call to Maria?".
  String get _personName {
    final lead = _lead;
    if (lead == null) return '';
    return lead.firstName.trim().isNotEmpty ? lead.firstName.trim() : lead.name;
  }

  Future<void> _launchPhone(String? phone) async {
    if (phone == null || phone.trim().isEmpty) return;
    await launchAndOfferLog(
      Uri(scheme: 'tel', path: phone),
      kind: InteractionKind.call,
      target: _target,
      personName: _personName,
    );
  }

  EmailPerson get _emailPerson => (kind: 'lead', id: widget.leadId);

  Future<void> _launchEmail(String email) async {
    if (email.trim().isEmpty) return;
    final uri = await chooseEmail(
      context,
      ref,
      person: _emailPerson,
      email: email,
    );
    if (uri == null || !mounted) return;
    await launchAndOfferLog(
      uri,
      kind: InteractionKind.email,
      target: _target,
      personName: _personName,
    );
  }

  Future<void> _launchSms(String? phone) async {
    if (phone == null || phone.trim().isEmpty) return;
    await launchAndOfferLog(
      Uri(scheme: 'sms', path: phone),
      kind: InteractionKind.sms,
      target: _target,
      personName: _personName,
    );
  }
}

class _LeadDetailScreenState extends _LeadDetailBase
    with _LeadDetails, _LeadFiles, _LeadNotes, _LeadActions, _LeadOverview {
  @override
  Widget build(BuildContext context) {
    // Asked for now, so Email does not wait when it is pressed.
    ref.listen(filledTemplatesProvider(_emailPerson), (_, _) {});
    // Loading state
    if (_isLoading) {
      return Scaffold(
        appBar: AppBar(
          leading: IconButton(
            icon: const Icon(LucideIcons.chevronLeft),
            tooltip: 'Back',
            onPressed: () => context.pop(),
          ),
        ),
        body: const Center(child: CircularProgressIndicator()),
      );
    }

    // Error or not found state
    if (_lead == null || _error != null) {
      return Scaffold(
        appBar: AppBar(
          leading: IconButton(
            icon: const Icon(LucideIcons.chevronLeft),
            tooltip: 'Back',
            onPressed: () => context.pop(),
          ),
        ),
        body: Center(
          child: Column(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              Icon(LucideIcons.userX, size: 48, color: AppColors.gray400),
              const SizedBox(height: 16),
              Text(
                _notFound ? 'Lead not found' : 'Could not load this lead',
                style: AppTypography.h3,
              ),
              const SizedBox(height: 8),
              Text(
                _error ?? 'Check your connection and try again',
                textAlign: TextAlign.center,
                style: AppTypography.body.copyWith(
                  color: AppColors.textSecondary,
                ),
              ),
              const SizedBox(height: 16),
              TextButton(onPressed: _fetchLead, child: const Text('Retry')),
            ],
          ),
        ),
      );
    }

    // Sized to the header's content plus the 48px tab bar, which is laid over
    // the bottom of it: without that share the tabs covered the Call row.
    // Measured at 390px for text scales 1 to 2, with and without the subject
    // and stage lines.
    final textScale = MediaQuery.textScalerOf(context).scale(1.0);
    final line = 16 * textScale;
    final expandedHeight =
        331 +
        70 * (textScale - 1.0).clamp(0.0, 1.0) +
        ((_lead!.title?.trim() ?? '').isEmpty ? 0 : 2 + line) +
        (_stage == null ? 0 : 8 + line);

    return Scaffold(
      backgroundColor: AppColors.surface,
      body: NestedScrollView(
        headerSliverBuilder: (context, innerBoxIsScrolled) => [
          // App Bar + Header
          SliverAppBar(
            expandedHeight: expandedHeight,
            pinned: true,
            backgroundColor: AppColors.primary50,
            leading: IconButton(
              icon: Container(
                padding: const EdgeInsets.all(8),
                decoration: BoxDecoration(
                  color: Colors.white.withValues(alpha: 0.9),
                  shape: BoxShape.circle,
                ),
                child: const Icon(
                  LucideIcons.chevronLeft,
                  size: 20,
                  color: AppColors.textPrimary,
                ),
              ),
              tooltip: 'Back',
              onPressed: () => context.pop(),
            ),
            actions: [
              IconButton(
                tooltip: 'Edit lead',
                icon: Container(
                  padding: const EdgeInsets.all(8),
                  decoration: BoxDecoration(
                    color: Colors.white.withValues(alpha: 0.9),
                    shape: BoxShape.circle,
                  ),
                  child: const Icon(
                    LucideIcons.pencil,
                    size: 18,
                    color: AppColors.textPrimary,
                  ),
                ),
                onPressed: () async {
                  final result = await context.push(
                    '/leads/${widget.leadId}/edit',
                  );
                  if (result == true && mounted) {
                    _fetchLead(); // Refresh after edit
                  }
                },
              ),
              IconButton(
                tooltip: 'More options',
                icon: Container(
                  padding: const EdgeInsets.all(8),
                  decoration: BoxDecoration(
                    color: Colors.white.withValues(alpha: 0.9),
                    shape: BoxShape.circle,
                  ),
                  child: const Icon(
                    LucideIcons.moreVertical,
                    size: 18,
                    color: AppColors.textPrimary,
                  ),
                ),
                onPressed: () => _showMoreOptions(),
              ),
            ],
            flexibleSpace: FlexibleSpaceBar(background: _buildHeader()),
            bottom: PreferredSize(
              preferredSize: const Size.fromHeight(48),
              child: Container(
                color: AppColors.surface,
                child: TabBar(
                  controller: _tabController,
                  labelColor: AppColors.primary600,
                  unselectedLabelColor: AppColors.textSecondary,
                  indicatorColor: AppColors.primary600,
                  indicatorWeight: 2,
                  labelStyle: AppTypography.label,
                  isScrollable: true,
                  tabAlignment: TabAlignment.start,
                  tabs: [
                    const Tab(text: 'Overview'),
                    const Tab(text: 'Timeline'),
                    const Tab(text: 'Notes'),
                    Tab(
                      text: _lead!.attachments.isEmpty
                          ? 'Files'
                          : 'Files (${_lead!.attachments.length})',
                    ),
                  ],
                ),
              ),
            ),
          ),
        ],
        body: TabBarView(
          controller: _tabController,
          children: [
            _buildOverviewTab(),
            _buildTimelineTab(),
            _buildNotesTab(),
            _buildFilesTab(),
          ],
        ),
      ),
    );
  }
}
