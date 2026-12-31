import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';
import '../../core/theme/theme.dart';
import '../../data/api/schema.g.dart' as api;
import '../../data/models/interaction.dart';
import '../../data/models/models.dart';
import '../../providers/auth_provider.dart';
import '../../providers/deal_pipelines_provider.dart';
import '../../providers/deals_provider.dart';
import '../../providers/interactions_provider.dart';
import '../../providers/lead_sources_provider.dart';
import '../../providers/invoices_provider.dart';
import '../invoices/invoice_format.dart' show money;
import '../../providers/org_modules_provider.dart';
import '../../routes/app_router.dart';
import '../../config/api_config.dart';
import '../../services/attachment_upload.dart';
import '../../services/campaign_text.dart';
import '../../widgets/common/record_buttons.dart';
import '../../widgets/common/record_history.dart';
import '../../widgets/cards/deal_aging_badge.dart';
import '../../widgets/common/common.dart';
import '../../widgets/interactions/after_tap_logging.dart';
import '../../widgets/interactions/record_timeline.dart';
import '../../widgets/misc/confirm_deal_close.dart';
import '../../widgets/misc/stage_stepper.dart';
import '../../widgets/objects/related_objects_section.dart';

/// Deal Detail Screen, mirrors the lead-detail tab structure (Overview /
/// Activity / Notes / Files) and surfaces the full payload returned by the
/// opportunities detail endpoint (comments, attachments, contacts, custom
/// fields, teams, aging metadata).
class DealDetailScreen extends ConsumerStatefulWidget {
  final String dealId;

  const DealDetailScreen({super.key, required this.dealId});

  @override
  ConsumerState<DealDetailScreen> createState() => _DealDetailScreenState();
}

class _DealDetailScreenState extends ConsumerState<DealDetailScreen>
    with SingleTickerProviderStateMixin {
  late TabController _tabController;
  final TextEditingController _noteController = TextEditingController();

  Deal? _deal;
  bool _canDelete = false;
  List<CustomFieldDefinition> _customFieldDefinitions = const [];
  bool _isLoading = true;
  bool _isUpdatingStage = false;
  List<DealStep> _steps = const [];
  bool _isSavingStep = false;
  bool _isAddingNote = false;
  bool _isUploadingAttachment = false;
  bool _isInvoicing = false;
  String? _error;

  /// True when the server answered 404, which it does for a deal that does
  /// not exist and for one this user may not open alike. Any other failure
  /// (offline, a 500) is "could not load", never "not found".
  bool _notFound = false;

  @override
  void initState() {
    super.initState();
    _tabController = TabController(length: 4, vsync: this);
    _fetchDeal();
  }

  @override
  void dispose() {
    _tabController.dispose();
    _noteController.dispose();
    super.dispose();
  }

  Future<void> _fetchDeal() async {
    // Only show the full-page spinner on the first load. Subsequent
    // refreshes (after add/delete comment, stage change, pull-to-refresh,
    // returning from edit) update silently so the user keeps their scroll
    // position and selected tab.
    final isInitialLoad = _deal == null;
    setState(() {
      if (isInitialLoad) _isLoading = true;
      _error = null;
    });

    ref.invalidate(recordInteractionsProvider(_target));
    var notFound = false;
    final detail = await ref
        .read(dealsProvider.notifier)
        .getDealDetail(widget.dealId, onNotFound: () => notFound = true);

    if (mounted) {
      setState(() {
        _isLoading = false;
        if (detail != null) {
          _deal = detail.deal;
          _canDelete = detail.canDelete;
          _steps = detail.steps;
          _customFieldDefinitions = detail.customFieldDefinitions;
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
      (home: InteractionHome.opportunity, id: widget.dealId);

  /// The deal's pipeline, once both have loaded. Null while loading, or
  /// when the list does not hold the deal's pipeline: then no stage control
  /// is offered rather than another pipeline's stages.
  DealPipeline? get _pipeline {
    final pipelines = ref.watch(dealPipelinesProvider).value;
    if (pipelines == null || _deal == null) return null;
    return dealPipelineOf(pipelines, _deal!.pipelineId);
  }

  /// The step after the deal's stage: the next open stage in board order,
  /// or the first won stage after the last open one. Lost is never "next".
  DealPipelineStage? _nextStage(DealPipeline? pipeline) {
    if (pipeline == null || _deal == null) return null;
    final steps = pipeline.stages.where((s) => !s.isLost).toList();
    final index = steps.indexWhere((s) => s.code == _deal!.stage);
    if (index < 0 || index >= steps.length - 1 || steps[index].isWon) {
      return null;
    }
    return steps[index + 1];
  }

  @override
  Widget build(BuildContext context) {
    if (_isLoading) {
      return Scaffold(
        backgroundColor: AppColors.surfaceDim,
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

    if (_error != null || _deal == null) {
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
              EmptyState(
                icon: LucideIcons.briefcase,
                title: _notFound
                    ? 'Deal not found'
                    : 'Could not load this deal',
                description: _error ?? 'Check your connection and try again',
              ),
              const SizedBox(height: 16),
              TextButton(onPressed: _fetchDeal, child: const Text('Retry')),
            ],
          ),
        ),
      );
    }

    final textScaler = MediaQuery.textScalerOf(context);
    final textScale = textScaler.scale(1.0);
    // Header content: title + account chip + amount + badge row. Slightly
    // shorter than lead detail because we don't render avatars or a quick-
    // action row (deals don't expose contact-level email/phone here).
    // The 48px tab bar is laid over the bottom of this height, so it is counted.
    // The title may take two lines, and a long one at a large text size
    // overflowed the fixed height, so its measured second line is added.
    final titleLines =
        (TextPainter(
              text: TextSpan(text: _deal!.title, style: AppTypography.h2),
              maxLines: 2,
              textScaler: textScaler,
              textDirection: TextDirection.ltr,
            )..layout(maxWidth: MediaQuery.sizeOf(context).width - 40))
            .computeLineMetrics();
    final secondTitleLine = titleLines.length > 1 ? titleLines[1].height : 0.0;
    final expandedHeight =
        280 + (130 * (textScale - 1.0).clamp(0.0, 1.0)) + secondTitleLine;

    return Scaffold(
      backgroundColor: AppColors.surface,
      body: NestedScrollView(
        headerSliverBuilder: (context, innerBoxIsScrolled) => [
          SliverAppBar(
            expandedHeight: expandedHeight,
            pinned: true,
            backgroundColor: AppColors.primary50,
            leading: IconButton(
              icon: _headerIconBackground(LucideIcons.chevronLeft),
              tooltip: 'Back',
              onPressed: () => context.pop(),
            ),
            actions: [
              IconButton(
                tooltip: 'Edit deal',
                icon: _headerIconBackground(LucideIcons.pencil),
                onPressed: _navigateToEdit,
              ),
              IconButton(
                tooltip: 'More options',
                icon: _headerIconBackground(LucideIcons.moreVertical),
                onPressed: _showMoreOptions,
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
                    const Tab(text: 'Activity'),
                    Tab(
                      text: _deal!.comments.isEmpty
                          ? 'Notes'
                          : 'Notes (${_deal!.comments.length})',
                    ),
                    Tab(
                      text: _deal!.attachments.isEmpty
                          ? 'Files'
                          : 'Files (${_deal!.attachments.length})',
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
            _buildActivityTab(),
            _buildNotesTab(),
            _buildFilesTab(),
          ],
        ),
      ),
      bottomNavigationBar: _buildStickyBottomBar(),
    );
  }

  Widget _headerIconBackground(IconData icon) {
    return Container(
      padding: const EdgeInsets.all(8),
      decoration: BoxDecoration(
        color: Colors.white.withValues(alpha: 0.9),
        shape: BoxShape.circle,
      ),
      child: Icon(icon, size: 18, color: AppColors.textPrimary),
    );
  }

  Widget _buildHeader() {
    final deal = _deal!;
    return Container(
      decoration: BoxDecoration(
        gradient: LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: [
            AppColors.primary50,
            AppColors.primary100.withValues(alpha: 0.5),
          ],
        ),
      ),
      child: SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(20, 56, 20, 60),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            mainAxisAlignment: MainAxisAlignment.end,
            mainAxisSize: MainAxisSize.min,
            children: [
              Text(
                deal.title,
                style: AppTypography.h2.copyWith(color: AppColors.textPrimary),
                maxLines: 2,
                overflow: TextOverflow.ellipsis,
              ),
              const SizedBox(height: 4),
              // Account name. The mobile app doesn't have an account
              // detail screen yet, so this is display-only. Don't make it
              // tappable until /accounts/<id> exists.
              Row(
                children: [
                  Icon(
                    LucideIcons.building2,
                    size: 14,
                    color: AppColors.textSecondary,
                  ),
                  const SizedBox(width: 6),
                  Flexible(
                    child: Text(
                      deal.companyName,
                      style: AppTypography.body.copyWith(
                        color: AppColors.textSecondary,
                      ),
                      overflow: TextOverflow.ellipsis,
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 8),
              Text(
                _formatDealAmount(deal),
                style: AppTypography.display.copyWith(
                  color: AppColors.primary600,
                  fontSize: 28,
                ),
              ),
              const SizedBox(height: 6),
              _buildHeaderBadges(deal),
            ],
          ),
        ),
      ),
    );
  }

  /// Badges row under the amount: stage + aging warning + closing-soon /
  /// overdue + tag preview with +N overflow.
  Widget _buildHeaderBadges(Deal deal) {
    final chips = <Widget>[];

    // Stage chip, coloured by the stage's place in its pipeline.
    final pipeline = _pipeline;
    final stage = pipeline?.stageByCode(deal.stage);
    final stageColor = stage != null
        ? pipeline!.colorOf(stage)
        : dealStageColor(deal.stageKind, 1);
    chips.add(
      _Chip(
        label: deal.stageLabel,
        bg: stageColor.withValues(alpha: 0.2),
        fg: stageColor,
      ),
    );

    // Past expected / stalled, as the server judged it for this stage.
    if (dealAgingLabel(deal) != null) chips.add(DealAgingBadge(deal: deal));

    // Closing-soon / overdue (only for open deals. Closed deals are by
    // definition past their close date).
    if (!deal.isClosed && deal.closeDate != null) {
      if (deal.isOverdue) {
        chips.add(
          _Chip(
            label: 'Overdue',
            bg: AppColors.danger100,
            fg: AppColors.danger600,
            icon: LucideIcons.alertTriangle,
          ),
        );
      } else if (deal.isClosingSoon) {
        chips.add(
          _Chip(
            label: 'Closes in ${deal.daysUntilClose}d',
            bg: AppColors.warning100,
            fg: AppColors.warning600,
            icon: LucideIcons.alarmClock,
          ),
        );
      }
    }

    // Tag preview: first 2 + "+N more". The +N chip is informational only
    //. Full tag list is in the Overview tab.
    final tags = deal.labels;
    for (final t in tags.take(2)) {
      chips.add(LabelPill(label: t));
    }
    if (tags.length > 2) {
      chips.add(
        _Chip(
          label: '+${tags.length - 2}',
          bg: AppColors.gray100,
          fg: AppColors.textSecondary,
        ),
      );
    }

    // One line that scrolls: a second row of chips has no height set aside.
    return SingleChildScrollView(
      scrollDirection: Axis.horizontal,
      child: Row(spacing: 6, children: chips),
    );
  }

  // ===========================================================================
  // OVERVIEW TAB
  // ===========================================================================

  Widget _buildOverviewTab() {
    return RefreshIndicator(
      onRefresh: _fetchDeal,
      child: _buildOverviewScroll(),
    );
  }

  Widget _buildOverviewScroll() {
    final deal = _deal!;
    final hasNotes = deal.notes != null && deal.notes!.trim().isNotEmpty;
    final hasProducts = deal.products.isNotEmpty;
    final hasContacts = deal.contactsList.isNotEmpty;
    final hasTeams = deal.teamNames.isNotEmpty;
    final hasTags = deal.labels.isNotEmpty;

    return SingleChildScrollView(
      physics: const AlwaysScrollableScrollPhysics(),
      padding: const EdgeInsets.all(16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          RecordButtons(
            object: 'deal',
            recordId: deal.id,
            record: deal,
            onDone: _fetchDeal,
          ),
          // Stage stepper. A lost deal gets a banner inside the widget.
          if (_pipeline != null)
            StageStepper(
              stages: _pipeline!.stages,
              currentCode: deal.stage,
              onStageChange: _isUpdatingStage ? null : _confirmStageChange,
            ),
          if (deal.daysInStageServer != null ||
              deal.daysInCurrentStage != null) ...[
            const SizedBox(height: 8),
            Text(
              _formatDaysInStage(deal),
              style: AppTypography.caption.copyWith(
                color: AppColors.textTertiary,
              ),
            ),
          ],
          const SizedBox(height: 16),

          if (_steps.isNotEmpty) ...[
            _buildCard(
              title: 'Steps in ${deal.stageLabel}',
              action: Text(
                '${_steps.where((s) => s.done).length} of ${_steps.length}',
                style: AppTypography.caption.copyWith(
                  color: AppColors.textSecondary,
                ),
              ),
              // The card's own color would hide the press ripple.
              child: Material(
                type: MaterialType.transparency,
                child: _buildSteps(),
              ),
            ),
            const SizedBox(height: 16),
          ],

          // Probability bar. Gives stage-aware copy below the percentage.
          _buildCard(
            title: 'Win Probability',
            child: _buildProbabilityContent(deal),
          ),
          const SizedBox(height: 16),

          // Deal information grid.
          _buildCard(
            title: 'Deal Information',
            child: _buildDealInfoContent(deal),
          ),
          const SizedBox(height: 16),

          // Notes (description), formerly "Description" on the old screen.
          if (hasNotes) ...[
            _buildCard(
              title: 'Notes',
              child: Text(
                deal.notes!,
                style: AppTypography.body.copyWith(
                  color: AppColors.textSecondary,
                  height: 1.5,
                ),
              ),
            ),
            const SizedBox(height: 16),
          ],

          // Line items / Products with backend total when available.
          if (hasProducts) ...[
            _buildCard(
              title: 'Products',
              action: _Chip(
                label: '${deal.products.length}',
                bg: AppColors.gray100,
                fg: AppColors.textSecondary,
              ),
              child: _buildProductsContent(deal),
            ),
            const SizedBox(height: 16),
          ],

          // Contacts list. Backend returns full records.
          if (hasContacts) ...[
            _buildCard(
              title: 'Contacts',
              action: _Chip(
                label: '${deal.contactsList.length}',
                bg: AppColors.gray100,
                fg: AppColors.textSecondary,
              ),
              child: _buildContactsContent(deal),
            ),
            const SizedBox(height: 16),
          ],

          if (CustomFieldsDisplay.shows(_customFieldDefinitions)) ...[
            _buildCard(
              title: 'Custom fields',
              child: CustomFieldsDisplay(
                definitions: _customFieldDefinitions,
                values: deal.customFieldValues,
              ),
            ),
            const SizedBox(height: 16),
          ],

          // Assigned to: every assignee, not just the first.
          _buildCard(title: 'Assigned To', child: _buildAssigneesContent(deal)),
          const SizedBox(height: 16),

          // Teams, backend exposes teams on Opportunity; render names only.
          if (hasTeams) ...[
            _buildCard(
              title: 'Teams',
              child: Wrap(
                spacing: 8,
                runSpacing: 8,
                children: [
                  for (final t in deal.teamNames)
                    _Chip(
                      label: t,
                      bg: AppColors.primary50,
                      fg: AppColors.primary600,
                    ),
                ],
              ),
            ),
            const SizedBox(height: 16),
          ],

          // Tags
          if (hasTags) ...[
            _buildCard(
              title: 'Tags',
              child: Wrap(
                spacing: 8,
                runSpacing: 8,
                children: [for (final t in deal.labels) LabelPill(label: t)],
              ),
            ),
            const SizedBox(height: 16),
          ],

          // Metadata footer: created by / closed by.
          _buildCard(title: 'Metadata', child: _buildMetadataContent(deal)),
          const SizedBox(height: 16),
          RelatedObjectsSection(to: 'deal', recordId: deal.id),
          const SizedBox(height: 16),
          RecordHistory(object: 'deal', recordId: deal.id, record: deal),
          const SizedBox(height: 8),
        ],
      ),
    );
  }

  Widget _buildProbabilityContent(Deal deal) {
    final clamped = deal.probability.clamp(0, 100);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          mainAxisAlignment: MainAxisAlignment.spaceBetween,
          children: [
            Text(
              '$clamped%',
              style: AppTypography.h3.copyWith(color: _probabilityColor(deal)),
            ),
            const SizedBox(width: 12),
            Flexible(
              child: Text(
                _probabilityHint(deal),
                textAlign: TextAlign.end,
                style: AppTypography.caption.copyWith(
                  color: AppColors.textTertiary,
                ),
              ),
            ),
          ],
        ),
        const SizedBox(height: 8),
        ClipRRect(
          borderRadius: BorderRadius.circular(4),
          child: LinearProgressIndicator(
            value: clamped / 100,
            minHeight: 8,
            backgroundColor: AppColors.gray200,
            valueColor: AlwaysStoppedAnimation(_probabilityColor(deal)),
          ),
        ),
      ],
    );
  }

  Widget _buildDealInfoContent(Deal deal) {
    final rows = <Widget>[
      _InfoRow(
        icon: LucideIcons.wallet,
        label: 'AMOUNT',
        value: _formatDealAmount(deal),
      ),
      _InfoRow(
        icon: LucideIcons.calendar,
        label: 'EXPECTED CLOSE',
        value: deal.closeDate != null
            ? _formatDate(deal.closeDate!)
            : 'Not set',
      ),
      _InfoRow(
        icon: LucideIcons.tag,
        label: 'TYPE',
        value: deal.opportunityType.label,
      ),
      _InfoRow(
        icon: LucideIcons.compass,
        label: 'SOURCE',
        value: deal.leadSource.isEmpty
            ? 'None'
            : shownLeadSources(
                    ref.watch(leadSourcesProvider),
                  )?.dealLabelFor(deal.leadSource) ??
                  leadSourceLabel(deal.leadSource),
      ),
      _InfoRow(
        icon: LucideIcons.coins,
        label: 'CURRENCY',
        value: '${deal.currency.label} (${deal.currency.symbol})',
      ),
    ];
    final out = <Widget>[];
    for (var i = 0; i < rows.length; i++) {
      if (i > 0) out.add(const Divider(height: 24));
      out.add(rows[i]);
    }
    return Column(children: out);
  }

  Widget _buildProductsContent(Deal deal) {
    final localTotal = deal.products.fold<double>(
      0,
      (sum, p) => sum + p.netTotal,
    );
    // Backend pre-computes the line-items total. When present, trust it.
    // It accounts for line-item-level rounding the mobile model doesn't.
    final total = deal.lineItemsTotal ?? localTotal;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        for (final product in deal.products)
          Padding(
            padding: const EdgeInsets.only(bottom: 12),
            child: Row(
              children: [
                Container(
                  width: 36,
                  height: 36,
                  decoration: BoxDecoration(
                    color: AppColors.primary100,
                    borderRadius: BorderRadius.circular(8),
                  ),
                  child: Icon(
                    LucideIcons.package,
                    size: 18,
                    color: AppColors.primary600,
                  ),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(product.name, style: AppTypography.label),
                      Text(
                        'Qty: ${product.quantityLabel}',
                        style: AppTypography.caption.copyWith(
                          color: AppColors.textSecondary,
                        ),
                      ),
                    ],
                  ),
                ),
                Text(
                  money(product.netTotal, deal.currency.symbol),
                  style: AppTypography.label.copyWith(
                    fontWeight: FontWeight.w600,
                  ),
                ),
              ],
            ),
          ),
        const Divider(height: 24),
        Row(
          mainAxisAlignment: MainAxisAlignment.spaceBetween,
          children: [
            Text(
              'TOTAL',
              style: AppTypography.overline.copyWith(
                color: AppColors.textTertiary,
              ),
            ),
            Text(
              money(total, deal.currency.symbol),
              style: AppTypography.label.copyWith(fontWeight: FontWeight.w600),
            ),
          ],
        ),
      ],
    );
  }

  Widget _buildContactsContent(Deal deal) {
    return Column(
      children: [
        for (var i = 0; i < deal.contactsList.length; i++) ...[
          Row(
            children: [
              UserAvatar(
                name: deal.contactsList[i].fullName.isEmpty
                    ? (deal.contactsList[i].email ?? '?')
                    : deal.contactsList[i].fullName,
                size: AvatarSize.sm,
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      deal.contactsList[i].fullName.isEmpty
                          ? (deal.contactsList[i].email ?? 'Contact')
                          : deal.contactsList[i].fullName,
                      style: AppTypography.label,
                    ),
                    if (deal.contactsList[i].email != null &&
                        deal.contactsList[i].email!.isNotEmpty)
                      Text(
                        deal.contactsList[i].email!,
                        style: AppTypography.caption.copyWith(
                          color: AppColors.textSecondary,
                        ),
                        overflow: TextOverflow.ellipsis,
                      ),
                  ],
                ),
              ),
            ],
          ),
          if (i < deal.contactsList.length - 1) const Divider(height: 24),
        ],
      ],
    );
  }

  Widget _buildAssigneesContent(Deal deal) {
    if (deal.assignedToRaw.isEmpty) {
      return Row(
        children: [
          Icon(LucideIcons.userX, size: 20, color: AppColors.gray400),
          const SizedBox(width: 12),
          Flexible(
            child: Text(
              'Unassigned',
              style: AppTypography.body.copyWith(
                color: AppColors.textSecondary,
              ),
            ),
          ),
        ],
      );
    }
    return Column(
      children: [
        for (var i = 0; i < deal.assignedToRaw.length; i++) ...[
          AssigneeRow(profile: deal.assignedToRaw[i]),
          if (i < deal.assignedToRaw.length - 1) const SizedBox(height: 12),
        ],
      ],
    );
  }

  Widget _buildMetadataContent(Deal deal) {
    final rows = <Widget>[
      _InfoRow(
        icon: LucideIcons.userPlus,
        label: 'CREATED BY',
        value: deal.createdByName ?? deal.createdByEmail ?? '—',
      ),
      _InfoRow(
        icon: LucideIcons.clock,
        label: 'CREATED ON',
        value: _formatDate(deal.createdAt),
      ),
      for (final (label, value) in campaignRows(deal.campaignTags))
        _InfoRow(
          icon: LucideIcons.megaphone,
          label: label.toUpperCase(),
          value: value,
        ),
    ];
    if (deal.isClosed) {
      rows.add(
        _InfoRow(
          icon: deal.isWon ? LucideIcons.trophy : LucideIcons.xCircle,
          label: deal.isWon ? 'WON BY' : 'CLOSED BY',
          value: deal.closedByName ?? deal.closedByEmail ?? '—',
        ),
      );
      if (deal.closeDate != null) {
        rows.add(
          _InfoRow(
            icon: LucideIcons.calendar,
            label: 'CLOSED ON',
            value: _formatDate(deal.closeDate!),
          ),
        );
      }
    }
    final out = <Widget>[];
    for (var i = 0; i < rows.length; i++) {
      if (i > 0) out.add(const Divider(height: 24));
      out.add(rows[i]);
    }
    return Column(children: out);
  }

  // ===========================================================================
  // ACTIVITY TAB, comments + attachments + created event, newest first.
  // ===========================================================================

  Widget _buildActivityTab() {
    final interactions = ref.watch(recordInteractionsProvider(_target)).value;
    final events = _buildTimelineEvents(interactions);
    return RefreshIndicator(
      onRefresh: _fetchDeal,
      child: ListView.builder(
        physics: const AlwaysScrollableScrollPhysics(),
        padding: const EdgeInsets.fromLTRB(16, 16, 16, 32),
        itemCount: events.length + 1,
        itemBuilder: (context, index) {
          if (index == 0) {
            return InteractionsBar(
              answer: interactions,
              onLog: () => logActivity(context, ref, _target),
            );
          }
          return TimelineEventRow(
            event: events[index - 1],
            isLast: index == events.length,
          );
        },
      ),
    );
  }

  List<TimelineEvent> _buildTimelineEvents(RecordInteractions? interactions) {
    final deal = _deal!;
    final events = <TimelineEvent>[
      for (final c in deal.comments)
        TimelineEvent(
          icon: LucideIcons.messageSquare,
          tint: AppColors.primary600,
          ts: c.commentedOn,
          actor: c.authorName,
          summary: 'commented',
          body: c.comment,
        ),
      for (final a in deal.attachments)
        TimelineEvent(
          icon: LucideIcons.paperclip,
          tint: AppColors.warning600,
          ts: a.createdAt ?? deal.createdAt,
          actor: a.createdBy ?? 'Someone',
          summary: 'uploaded ${a.fileName}',
        ),
      for (final i in interactions?.items ?? const <Interaction>[])
        TimelineEvent.interaction(i),
      TimelineEvent(
        icon: LucideIcons.sparkles,
        tint: AppColors.success600,
        ts: deal.createdAt,
        actor: deal.createdByName ?? deal.createdByEmail ?? '',
        summary: deal.createdByName != null || deal.createdByEmail != null
            ? 'created the deal'
            : 'Deal created',
      ),
    ];
    events.sort((a, b) => b.ts.compareTo(a.ts));
    return events;
  }

  // ===========================================================================
  // NOTES TAB, comment CRUD.
  // ===========================================================================

  Widget _buildNotesTab() {
    final comments = _deal!.comments;
    return Column(
      children: [
        Expanded(
          child: comments.isEmpty
              ? const EmptyState(
                  icon: LucideIcons.fileText,
                  title: 'No notes yet',
                  description: 'Add a note to keep track of important details',
                )
              : ListView.builder(
                  padding: const EdgeInsets.all(16),
                  itemCount: comments.length,
                  itemBuilder: (context, index) {
                    final comment = comments[index];
                    // Same permissions rule as leads: only the comment's
                    // author or an org admin may edit/delete.
                    final currentEmail = ref
                        .watch(currentUserProvider)
                        ?.email
                        .toLowerCase();
                    final isAdmin = ref.watch(isOrgAdminProvider);
                    final isAuthor =
                        currentEmail != null &&
                        comment.commentedByEmail?.toLowerCase() == currentEmail;
                    final canModify = isAuthor || isAdmin;
                    return NoteCard(
                      text: comment.comment,
                      author: comment.authorName,
                      timestamp: comment.commentedOn,
                      onEdit: canModify
                          ? () => _editComment(comment.id, comment.comment)
                          : null,
                      onDelete: canModify
                          ? () => _deleteComment(comment.id)
                          : null,
                    );
                  },
                ),
        ),
        Container(
          padding: const EdgeInsets.all(16),
          decoration: BoxDecoration(
            color: AppColors.surface,
            border: Border(top: BorderSide(color: AppColors.border)),
          ),
          child: SafeArea(
            child: Row(
              children: [
                Expanded(
                  child: TextField(
                    controller: _noteController,
                    enabled: !_isAddingNote,
                    decoration: InputDecoration(
                      hintText: 'Add a note...',
                      hintStyle: AppTypography.body.copyWith(
                        color: AppColors.textTertiary,
                      ),
                      filled: true,
                      fillColor: AppColors.gray100,
                      contentPadding: const EdgeInsets.symmetric(
                        horizontal: 16,
                        vertical: 12,
                      ),
                      border: OutlineInputBorder(
                        borderRadius: BorderRadius.circular(24),
                        borderSide: BorderSide.none,
                      ),
                    ),
                    maxLines: null,
                  ),
                ),
                const SizedBox(width: 12),
                Container(
                  decoration: BoxDecoration(
                    color: _isAddingNote
                        ? AppColors.gray400
                        : AppColors.primary600,
                    shape: BoxShape.circle,
                  ),
                  child: IconButton(
                    tooltip: 'Send note',
                    icon: _isAddingNote
                        ? const SizedBox(
                            width: 20,
                            height: 20,
                            child: CircularProgressIndicator(
                              strokeWidth: 2,
                              color: Colors.white,
                            ),
                          )
                        : const Icon(
                            LucideIcons.send,
                            color: Colors.white,
                            size: 20,
                          ),
                    onPressed: _isAddingNote ? null : _addComment,
                  ),
                ),
              ],
            ),
          ),
        ),
      ],
    );
  }

  Future<void> _addComment() async {
    final text = _noteController.text.trim();
    if (text.isEmpty) return;
    setState(() => _isAddingNote = true);
    final result = await ref
        .read(dealsProvider.notifier)
        .addComment(widget.dealId, text);
    if (!mounted) return;
    setState(() => _isAddingNote = false);
    if (result.success) {
      _noteController.clear();
      await _fetchDeal();
      if (mounted) _snack('Note added');
    } else {
      _snack(result.error ?? 'Failed to add note', danger: true);
    }
  }

  Future<void> _editComment(String commentId, String currentText) async {
    final newText = await showDialog<String>(
      context: context,
      builder: (context) => EditNoteDialog(initialText: currentText),
    );
    if (newText == null || newText.isEmpty || newText == currentText.trim()) {
      return;
    }
    final result = await ref
        .read(dealsProvider.notifier)
        .updateComment(commentId, newText);
    if (!mounted) return;
    if (result.success) {
      await _fetchDeal();
      if (mounted) _snack('Note updated');
    } else {
      _snack(result.error ?? 'Failed to update note', danger: true);
    }
  }

  Future<void> _deleteComment(String commentId) async {
    final result = await ref
        .read(dealsProvider.notifier)
        .deleteComment(commentId);
    if (!mounted) return;
    if (result.success) {
      await _fetchDeal();
      if (mounted) _snack('Note deleted');
    } else {
      _snack(result.error ?? 'Failed to delete note', danger: true);
    }
  }

  // ===========================================================================
  // FILES TAB
  // ===========================================================================

  Widget _buildFilesTab() {
    final attachments = _deal!.attachments;
    if (attachments.isEmpty) {
      return RefreshIndicator(
        onRefresh: _fetchDeal,
        child: ListView(
          physics: const AlwaysScrollableScrollPhysics(),
          children: [
            const SizedBox(height: 120),
            Center(
              child: Column(
                mainAxisAlignment: MainAxisAlignment.center,
                children: [
                  Icon(
                    LucideIcons.paperclip,
                    size: 48,
                    color: AppColors.gray400,
                  ),
                  const SizedBox(height: 16),
                  Text('No files attached', style: AppTypography.h3),
                  const SizedBox(height: 8),
                  // This used to read "Attachments uploaded from the web appear
                  // here", which was true and was the whole problem.
                  Text(
                    'Attach a contract, a quote, or a photo.',
                    style: AppTypography.body.copyWith(
                      color: AppColors.textSecondary,
                    ),
                  ),
                  const SizedBox(height: 12),
                  AttachFileButton(
                    isUploading: _isUploadingAttachment,
                    onPressed: _pickAndUploadAttachment,
                  ),
                ],
              ),
            ),
          ],
        ),
      );
    }
    return RefreshIndicator(
      onRefresh: _fetchDeal,
      child: ListView.separated(
        physics: const AlwaysScrollableScrollPhysics(),
        padding: const EdgeInsets.fromLTRB(16, 16, 16, 32),
        itemCount: attachments.length + 1,
        separatorBuilder: (_, _) => const SizedBox(height: 8),
        itemBuilder: (context, index) => index == attachments.length
            ? Align(
                alignment: Alignment.centerLeft,
                child: AttachFileButton(
                  isUploading: _isUploadingAttachment,
                  onPressed: _pickAndUploadAttachment,
                ),
              )
            : AttachmentTile(attachment: attachments[index], onOpen: _openFile),
      ),
    );
  }

  /// Attach a file to this deal.
  ///
  /// The opportunity detail POST answers with the refreshed `attachments`
  /// array, so the tab updates without a refetch.
  Future<void> _pickAndUploadAttachment() async {
    if (_isUploadingAttachment || _deal == null) return;
    setState(() => _isUploadingAttachment = true);

    final result = await pickAndUploadAttachment(
      target: AttachmentTarget.deal,
      recordId: widget.dealId,
    );

    if (!mounted) return;
    setState(() => _isUploadingAttachment = false);

    if (result.cancelled) return;
    if (!result.succeeded) {
      _snack(result.error!);
      return;
    }

    final body = result.data;
    final attachments = body == null
        ? null
        : api.OpportunityCommentAttachmentResponse.fromJson(body).attachments;
    if (attachments != null && _deal != null) {
      setState(() {
        _deal = _deal!.copyWith(
          attachments: [
            for (final a in attachments) Attachment.fromJson(a.json),
          ],
        );
      });
    } else {
      await _fetchDeal();
    }
  }

  /// Download an attachment through the API, with the token attached.
  ///
  /// It used to hand the file's `/media/` path to the external browser, which
  /// carries no token and so could not fetch it, on a path that has no
  /// per-file authorization anyway.
  Future<void> _openFile(Attachment a) async {
    if (!a.hasFile) {
      _snack('That attachment has no file.');
      return;
    }
    final result = await downloadAttachment(
      url: ApiConfig.attachmentDownload(a.id),
      fileName: a.fileName,
    );
    if (!mounted || result.success) return;
    _snack(result.error ?? 'Could not download that file.');
  }

  // ===========================================================================
  // STICKY BOTTOM BAR
  // ===========================================================================

  Widget? _buildStickyBottomBar() {
    final deal = _deal!;
    final isWon = deal.isWon;
    final isClosed = deal.isClosed;
    final pipeline = _pipeline;
    final next = _nextStage(pipeline);
    final lost = pipeline?.firstLostStage;

    // Closed deals show a status banner, and the stepper handles reopening
    // (any non-current tap moves the deal). A won deal is also what gets
    // billed, so it carries the one action left: raising its invoice. The
    // server copies the lines into a Draft and refuses a deal with none,
    // saying so, which is shown as written.
    if (isClosed) {
      final bg = isWon ? AppColors.success100 : AppColors.danger100;
      final fg = isWon ? AppColors.success600 : AppColors.danger600;
      final icon = isWon ? LucideIcons.trophy : LucideIcons.xCircle;
      final label = isWon ? 'Deal Won!' : 'Deal Lost';
      return Container(
        decoration: BoxDecoration(
          color: AppColors.surface,
          border: Border(top: BorderSide(color: AppColors.border)),
        ),
        child: SafeArea(
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Container(
                  width: double.infinity,
                  padding: const EdgeInsets.symmetric(vertical: 14),
                  decoration: BoxDecoration(
                    color: bg,
                    borderRadius: BorderRadius.circular(12),
                  ),
                  child: Row(
                    mainAxisAlignment: MainAxisAlignment.center,
                    children: [
                      Icon(icon, color: fg, size: 20),
                      const SizedBox(width: 8),
                      Text(
                        label,
                        style: AppTypography.label.copyWith(
                          color: fg,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                    ],
                  ),
                ),
                if (isWon && ref.watch(moduleOnProvider('invoices'))) ...[
                  const SizedBox(height: 12),
                  PrimaryButton(
                    label: 'Create invoice',
                    icon: LucideIcons.fileText,
                    isLoading: _isInvoicing,
                    onPressed: _isInvoicing ? null : _createInvoice,
                  ),
                ],
                if (isWon && ref.watch(moduleOnProvider('projects'))) ...[
                  const SizedBox(height: 12),
                  SizedBox(
                    width: double.infinity,
                    height: 44,
                    child: OutlinedButton.icon(
                      onPressed: _startProject,
                      icon: const Icon(LucideIcons.folderKanban, size: 18),
                      label: const Text('Start a project'),
                    ),
                  ),
                ],
              ],
            ),
          ),
        ),
      );
    }

    return Container(
      decoration: BoxDecoration(
        color: AppColors.surface,
        border: Border(top: BorderSide(color: AppColors.border)),
      ),
      child: SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              if (next != null)
                PrimaryButton(
                  label: _isUpdatingStage
                      ? 'Updating...'
                      : 'Move to ${next.label}',
                  icon: LucideIcons.arrowRight,
                  iconRight: true,
                  onPressed: _isUpdatingStage
                      ? null
                      : () => _confirmStageChange(next),
                ),
              if (next != null && lost != null) const SizedBox(height: 12),
              if (lost != null)
                GhostButton(
                  label: 'Mark as Lost',
                  icon: LucideIcons.xCircle,
                  color: AppColors.danger600,
                  onPressed: _isUpdatingStage
                      ? null
                      : () => _confirmStageChange(lost),
                ),
            ],
          ),
        ),
      ),
    );
  }

  // ===========================================================================
  // ACTIONS
  // ===========================================================================

  /// Raises a Draft invoice from this won deal and opens it.
  Future<void> _createInvoice() async {
    setState(() => _isInvoicing = true);
    final result = await ref
        .read(invoicesProvider.notifier)
        .createFromDeal(widget.dealId);
    if (!mounted) return;
    setState(() => _isInvoicing = false);
    if (result.error != null) {
      _snack(result.error!, danger: true);
      return;
    }
    _snack('Draft invoice created');
    final id = result.invoiceId;
    if (id != null && id.isNotEmpty) {
      context.push('${AppRoutes.invoices}/$id');
    }
  }

  /// Opens the new-project form filled from this deal. Nothing is created
  /// until the form is saved.
  void _startProject() =>
      context.push(AppRoutes.projectFromDeal(widget.dealId));

  /// Opens the estimate form prefilled from this deal, at any stage.
  void _createEstimate() {
    if (_deal == null) return;
    context.push(AppRoutes.estimateNew, extra: _deal);
  }

  Widget _buildSteps() {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        for (final step in _steps)
          CheckboxListTile(
            value: step.done,
            onChanged: _isSavingStep ? null : (_) => _toggleStep(step),
            controlAffinity: ListTileControlAffinity.leading,
            contentPadding: EdgeInsets.zero,
            title: Text(step.label, style: AppTypography.body),
            subtitle: step.doneAt == null
                ? null
                : Text(
                    [
                      if (step.doneBy.isNotEmpty) step.doneBy,
                      _formatDate(step.doneAt!),
                    ].join(', '),
                    style: AppTypography.caption.copyWith(
                      color: AppColors.textSecondary,
                    ),
                  ),
          ),
        if (_steps.any((s) => !s.done))
          Text(
            'Finish these before the deal moves on.',
            style: AppTypography.caption.copyWith(
              color: AppColors.textSecondary,
            ),
          ),
      ],
    );
  }

  Future<void> _toggleStep(DealStep step) async {
    setState(() => _isSavingStep = true);
    final result = await ref
        .read(dealsProvider.notifier)
        .setStep(widget.dealId, step.id, done: !step.done);
    if (!mounted) return;
    setState(() {
      _isSavingStep = false;
      _steps = result.steps ?? _steps;
    });
    if (result.error case final error?) {
      _snack(error, danger: true);
      await _fetchDeal();
    }
  }

  void _navigateToEdit() async {
    final result = await context.push('/deals/${widget.dealId}/edit');
    if (result == true && mounted) {
      _fetchDeal();
    }
  }

  Future<void> _confirmStageChange(DealPipelineStage newStage) async {
    if (_deal == null) return;
    if (newStage.code == _deal!.stage) return;
    if (newStage.isClosed) {
      final closedOn = await confirmDealClose(context, _deal!, newStage);
      if (closedOn == null || !mounted) return;
      await _changeStage(newStage, closedOn: closedOn);
      return;
    }
    final isReopen = _deal!.isLost && newStage.isOpen;
    final dialogTitle = isReopen
        ? 'Reopen as ${newStage.label}?'
        : 'Move to ${newStage.label}?';
    final dialogBody = isReopen
        ? 'This deal is lost. Reopening will move it back into the pipeline.'
        : 'This will update the deal stage.';

    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(dialogTitle),
        content: Text(dialogBody),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: const Text('Cancel'),
          ),
          TextButton(
            onPressed: () => Navigator.pop(context, true),
            child: Text(isReopen ? 'Reopen' : 'Move'),
          ),
        ],
      ),
    );
    if (confirmed != true) return;
    await _changeStage(newStage);
  }

  Future<void> _changeStage(
    DealPipelineStage newStage, {
    DateTime? closedOn,
  }) async {
    if (_isUpdatingStage) return;
    setState(() => _isUpdatingStage = true);
    final result = await ref
        .read(dealsProvider.notifier)
        .updateDealStage(widget.dealId, newStage, closedOn: closedOn);
    if (!mounted) return;
    setState(() => _isUpdatingStage = false);
    if (result.success) {
      _snack('Deal moved to ${newStage.label}');
      await _fetchDeal();
    } else {
      _snack(result.error ?? 'Failed to update stage', danger: true);
    }
  }

  void _showMoreOptions() {
    // The server's delete rule (`can_delete`): admins and the deal's creator.
    // Read and edit are wider (assignees too), which is why Edit stays
    // unconditional and Delete does not.
    final canDelete = _canDelete;
    final invoicesOn = ref.read(moduleOnProvider('invoices'));
    final projectsOn = ref.read(moduleOnProvider('projects'));
    showModalBottomSheet(
      context: context,
      backgroundColor: AppColors.surface,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (context) => SafeArea(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Container(
              margin: const EdgeInsets.only(top: 12),
              width: 40,
              height: 4,
              decoration: BoxDecoration(
                color: AppColors.gray300,
                borderRadius: BorderRadius.circular(2),
              ),
            ),
            ListTile(
              leading: Icon(LucideIcons.pencil, color: AppColors.primary600),
              title: const Text('Edit Deal'),
              onTap: () {
                Navigator.pop(context);
                _navigateToEdit();
              },
            ),
            if (invoicesOn)
              ListTile(
                leading: Icon(
                  LucideIcons.fileText,
                  color: AppColors.primary600,
                ),
                title: const Text('Create estimate'),
                onTap: () {
                  Navigator.pop(context);
                  _createEstimate();
                },
              ),
            if (invoicesOn && (_deal?.isWon ?? false))
              ListTile(
                leading: Icon(LucideIcons.receipt, color: AppColors.primary600),
                title: const Text('Create invoice'),
                onTap: () {
                  Navigator.pop(context);
                  _createInvoice();
                },
              ),
            if (projectsOn && (_deal?.isWon ?? false))
              ListTile(
                leading: Icon(
                  LucideIcons.folderKanban,
                  color: AppColors.primary600,
                ),
                title: const Text('Start a project'),
                onTap: () {
                  Navigator.pop(context);
                  _startProject();
                },
              ),
            if (canDelete)
              ListTile(
                leading: Icon(LucideIcons.trash2, color: AppColors.danger600),
                title: Text(
                  'Delete Deal',
                  style: TextStyle(color: AppColors.danger600),
                ),
                onTap: () {
                  Navigator.pop(context);
                  _confirmDelete();
                },
              ),
            const SizedBox(height: 16),
          ],
        ),
      ),
    );
  }

  Future<void> _confirmDelete() async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Delete Deal?'),
        content: const Text(
          'You can restore it from the recycle bin within 30 days.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: const Text('Cancel'),
          ),
          TextButton(
            onPressed: () => Navigator.pop(context, true),
            child: Text('Delete', style: TextStyle(color: AppColors.danger600)),
          ),
        ],
      ),
    );
    if (confirmed != true) return;
    final result = await ref
        .read(dealsProvider.notifier)
        .deleteDeal(widget.dealId);
    if (!mounted) return;
    if (result.success) {
      _snack('Deal deleted');
      context.pop();
    } else {
      _snack(result.error ?? 'Failed to delete deal', danger: true);
    }
  }

  // ===========================================================================
  // HELPERS
  // ===========================================================================

  void _snack(String message, {bool danger = false}) {
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(message),
        behavior: SnackBarBehavior.floating,
        backgroundColor: danger ? AppColors.danger600 : null,
      ),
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
              Flexible(
                child: Text(
                  title.toUpperCase(),
                  style: AppTypography.overline.copyWith(
                    color: AppColors.textSecondary,
                  ),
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

  Color _probabilityColor(Deal deal) {
    // For closed deals the probability is meaningless, color by outcome.
    if (deal.isWon) return AppColors.success600;
    if (deal.isLost) return AppColors.danger600;
    final p = deal.probability;
    if (p >= 75) return AppColors.success600;
    if (p >= 50) return AppColors.primary600;
    if (p >= 25) return AppColors.warning600;
    return AppColors.gray500;
  }

  /// Stage-aware copy. Avoids the old screen's bug where a brand-new
  /// Prospecting deal at probability=10 read "Low probability, consider
  /// next steps". The default IS 10, that's not a warning.
  String _probabilityHint(Deal deal) {
    if (deal.isWon) return 'Deal won';
    if (deal.isLost) return 'Deal lost';
    final p = deal.probability;
    // If the value still equals the default for the current stage, treat
    // it as "as expected" rather than rating it on the absolute scale.
    if (p > 0 && p == dealStageProbability(deal.stage, deal.stageKind)) {
      return 'Default for ${deal.stageLabel}';
    }
    if (p >= 75) return 'High chance of winning';
    if (p >= 50) return 'Good progress, keep pushing';
    if (p >= 25) return 'Still early stage';
    return 'Low probability';
  }

  /// Format the deal's main amount using the deal's own currency (not the
  /// org default). Opportunities can be in any currency.
  String _formatDealAmount(Deal deal) =>
      money(deal.value, deal.currency.symbol);

  String _formatDate(DateTime date) {
    const months = [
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

  String _formatDaysInStage(Deal deal) {
    final days = deal.daysInStageServer ?? deal.daysInCurrentStage;
    if (days == null) return '';
    if (days == 0) return 'Moved into this stage today';
    if (days == 1) return '1 day in this stage';
    return '$days days in this stage';
  }
}

// =============================================================================
// PRIVATE WIDGETS
// =============================================================================

class _Chip extends StatelessWidget {
  final String label;
  final Color bg;
  final Color fg;
  final IconData? icon;
  const _Chip({
    required this.label,
    required this.bg,
    required this.fg,
    this.icon,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
      decoration: BoxDecoration(
        color: bg,
        borderRadius: BorderRadius.circular(12),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          if (icon != null) ...[
            Icon(icon, size: 12, color: fg),
            const SizedBox(width: 4),
          ],
          Text(
            label,
            style: AppTypography.caption.copyWith(
              color: fg,
              fontWeight: FontWeight.w600,
            ),
          ),
        ],
      ),
    );
  }
}

class _InfoRow extends StatelessWidget {
  final IconData icon;
  final String label;
  final String value;

  const _InfoRow({
    required this.icon,
    required this.label,
    required this.value,
  });

  @override
  Widget build(BuildContext context) {
    return Row(
      children: [
        Icon(icon, size: 20, color: AppColors.gray400),
        const SizedBox(width: 12),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                label,
                style: AppTypography.overline.copyWith(
                  color: AppColors.textTertiary,
                  fontSize: 10,
                ),
              ),
              const SizedBox(height: 2),
              Text(value, style: AppTypography.body),
            ],
          ),
        ),
      ],
    );
  }
}
