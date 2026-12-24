import '../../services/marketing_consent.dart';
import '../../services/org_date.dart';
import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';
import '../../config/api_config.dart';
import '../../core/theme/theme.dart';
import '../../data/models/interaction.dart';
import '../../data/models/models.dart';
import '../../providers/csv_import_provider.dart';
import '../../providers/lead_sources_provider.dart';
import '../../providers/leads_provider.dart';
import '../../providers/lookup_provider.dart';
import '../../providers/profile_provider.dart';
import '../../providers/saved_views_provider.dart';
import '../../routes/app_router.dart';
import '../../widgets/cards/lead_card.dart';
import '../../widgets/common/bulk_select.dart';
import '../../widgets/common/common.dart';
import '../../widgets/common/export_csv_button.dart';
import '../../widgets/common/saved_views_button.dart';
import '../../widgets/forms/csv_import_sheet.dart';
import '../../widgets/interactions/after_tap_logging.dart';

/// Leads list screen: searchable, filterable, paginated against the server.
class LeadsListScreen extends ConsumerStatefulWidget {
  const LeadsListScreen({super.key, this.initialView});

  /// One of `AppRoutes.viewFollowUps` / `AppRoutes.viewHot`, when the user
  /// arrived by tapping the matching dashboard badge. Anything else, including
  /// null, opens the list unfiltered.
  final String? initialView;

  @override
  ConsumerState<LeadsListScreen> createState() => _LeadsListScreenState();
}

class _LeadsListScreenState extends ConsumerState<LeadsListScreen>
    with AfterTapLogging<LeadsListScreen>, BulkSelect<LeadsListScreen> {
  final TextEditingController _searchController = TextEditingController();
  final ScrollController _scrollController = ScrollController();

  LeadFilters _filters = const LeadFilters();
  Timer? _searchDebounce;

  @override
  String get bulkEndpoint => ApiConfig.leads;
  @override
  String get bulkNoun => 'lead';
  @override
  Iterable<String> get bulkLoadedIds =>
      (ref.read(leadsProvider).value?.leads ?? const []).map((r) => r.id);
  @override
  BulkMove get bulkMove => (
    field: 'status',
    label: 'Set status',
    choices: [
      // A lead is converted from its own page.
      for (final status in LeadStatus.values)
        if (status != LeadStatus.converted)
          (value: status.value, label: status.label, asksDate: false),
    ],
  );
  @override
  int get bulkTotal => ref.read(leadsProvider).value?.totalCount ?? 0;
  @override
  Map<String, Object> bulkQuery() =>
      ref.read(leadsProvider.notifier).filterQuery;
  @override
  Object get bulkFilters => bulkQuery().toString();
  @override
  Future<void> bulkRefresh() => ref.read(leadsProvider.notifier).refresh();
  // The dashboard badge this list was opened from, while its filter is still
  // the one in force. Cleared the moment the user changes anything.
  String? _activeView;

  // Kept once seen, so the chip does not blink out while a page reloads.
  bool _offersUnanswered = false;
  bool _offersScore = false;

  static const _searchDebounceMs = 350;

  @override
  void initState() {
    super.initState();
    _scrollController.addListener(_onScroll);
    _applyInitialView();
  }

  /// Open already narrowed to what a dashboard badge counted.
  ///
  /// The notifier outlives this screen, so its filters have to be pushed at it
  /// rather than passed in; the post-frame hop is because the first build is
  /// still running when initState does. The definitions live on `LeadFilters`
  /// so they can be tested against the server's, which is the only thing that
  /// keeps the badge and the list showing the same number.
  void _applyInitialView() {
    final LeadFilters? initial = switch (widget.initialView) {
      // The org's today: `ApiHomeView` counts the badge on the org's day.
      AppRoutes.viewFollowUps => LeadFilters.followUpsOn(orgToday()),
      AppRoutes.viewHot => LeadFilters.hot(),
      AppRoutes.viewUnanswered => LeadFilters.unansweredOnly(),
      _ => null,
    };
    if (initial == null) return;
    _filters = initial;
    // The Unanswered chip itself shows that view as on.
    _activeView = initial.unanswered ? null : widget.initialView;
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) ref.read(leadsProvider.notifier).setFilters(initial);
    });
  }

  void _onScroll() {
    if (_scrollController.position.pixels >=
        _scrollController.position.maxScrollExtent - 200) {
      ref.read(leadsProvider.notifier).loadMore();
    }
  }

  @override
  void onInteractionLogged() => ref.read(leadsProvider.notifier).refresh();

  @override
  void dispose() {
    _searchDebounce?.cancel();
    _searchController.dispose();
    _scrollController.dispose();
    super.dispose();
  }

  void _applyFilters(LeadFilters next) {
    setState(() {
      _filters = next;
      _activeView = null;
    });
    ref.read(leadsProvider.notifier).setFilters(next);
  }

  void _onSearchChanged(String value) {
    setState(() {}); // refresh clear-button visibility
    _searchDebounce?.cancel();
    _searchDebounce = Timer(
      const Duration(milliseconds: _searchDebounceMs),
      () => _applyFilters(_filters.withSearch(value.trim())),
    );
  }

  void _clearAll() {
    _searchController.clear();
    _applyFilters(const LeadFilters());
  }

  /// What [LeadsNotifier.filterQuery] sends, and so what a saved view holds.
  static const _savedViewKeys = {
    'search',
    'status',
    'source',
    'campaign',
    'marketing_consent',
    'rating',
    'assigned_to',
    'tags',
    'next_follow_up',
    'unanswered',
    'sort',
  };

  /// Put a saved view's filters on the list, labels and search box included.
  Future<void> _applySavedView(Map<String, List<String>> filters) async {
    final me = ref.read(profileProvider).value?.id;
    final assignee = filters['assigned_to']?.first;
    final tagId = filters['tags']?.first;
    String? tagName;
    if (tagId != null) {
      final tags = await ref
          .read(tagsLookupProvider.future)
          .catchError((_) => const <TagLookup>[]);
      tagName = tags.where((t) => t.id == tagId).firstOrNull?.name;
    }
    if (!mounted) return;
    final next = LeadFilters.fromQuery(
      filters,
      assignedToLabel: assignee != null && assignee == me ? 'Me' : null,
      tagLabel: tagName ?? 'selected',
    );
    _searchDebounce?.cancel();
    _searchController.text = next.search ?? '';
    _applyFilters(next);
  }

  @override
  Widget build(BuildContext context) {
    final leadsAsync = ref.watch(leadsProvider);
    // Eagerly subscribe so the profile is fetched before the user opens the
    // Owner filter sheet. Otherwise the "My leads" option wouldn't render
    // until the profile call completes.
    ref.watch(profileProvider);
    final data = leadsAsync.value;
    final leads = data?.leads ?? const <Lead>[];
    _offersUnanswered = _offersUnanswered || (data?.offersUnanswered ?? false);
    // Kept while a page loads, so the chip does not blink.
    _offersScore = data?.scoring ?? _offersScore;

    return Scaffold(
      backgroundColor: AppColors.surfaceDim,
      appBar: AppBar(
        title: const Text('Leads'),
        backgroundColor: AppColors.surface,
        elevation: 0,
        scrolledUnderElevation: 1,
        actions: bulkSelecting
            ? [bulkCancelButton()]
            : [
                bulkSelectButton(),
                // The pipeline board groups these same leads by stage, so it is a
                // place to go, like the tasks board, rather than a list mode.
                IconButton(
                  tooltip: 'Pipeline board',
                  icon: const Icon(LucideIcons.squareKanban),
                  onPressed: () => context.push(AppRoutes.leadBoard),
                ),
                // Offered to every member, as on the web; the import views answer
                // 403 for anyone without admin or sales access.
                IconButton(
                  tooltip: 'Import from a spreadsheet',
                  icon: const Icon(LucideIcons.upload),
                  onPressed: _import,
                ),
                SavedViewsButton(
                  list: SavedViewList.leads,
                  keys: _savedViewKeys,
                  multi: const {'status'},
                  currentQuery: () async =>
                      ref.read(leadsProvider.notifier).filterQuery,
                  onApply: _applySavedView,
                ),
                ExportCsvButton(
                  endpoint: ApiConfig.leadsExport,
                  filePrefix: 'leads',
                  query: () async =>
                      ref.read(leadsProvider.notifier).filterQuery,
                ),
                IconButton(
                  icon: const Icon(LucideIcons.plus),
                  tooltip: 'New lead',
                  onPressed: () => context.push(AppRoutes.leadCreate),
                ),
              ],
      ),
      body: Column(
        children: [
          _buildSearchBar(),
          _buildFilterBar(),
          _buildResultsCount(leadsAsync, leads.length, data?.totalCount ?? 0),
          Expanded(child: _buildLeadsList(leadsAsync, leads)),
        ],
      ),
      bottomNavigationBar: bulkBar(),
    );
  }

  Widget _buildLeadsList(AsyncValue<LeadsListData> async, List<Lead> leads) {
    final data = async.value;

    if (async.isLoading && (data == null || data.leads.isEmpty)) {
      return const Center(child: CircularProgressIndicator());
    }

    if (async.hasError && (data == null || data.leads.isEmpty)) {
      return Center(
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Icon(LucideIcons.alertCircle, size: 48, color: Colors.grey[400]),
            const SizedBox(height: 16),
            Text(
              'Failed to load leads',
              style: AppTypography.label.copyWith(color: Colors.grey[600]),
            ),
            const SizedBox(height: 8),
            Text(
              async.error.toString(),
              style: AppTypography.caption,
              textAlign: TextAlign.center,
            ),
            const SizedBox(height: 16),
            TextButton(
              onPressed: () => ref.read(leadsProvider.notifier).refresh(),
              child: const Text('Retry'),
            ),
          ],
        ),
      );
    }

    if (leads.isEmpty) return _buildEmptyState();

    final hasMore = data?.hasMore ?? false;
    // Read here, in build: the item builder runs later, during layout.
    final sources =
        shownLeadSources(ref.watch(leadSourcesProvider))?.sources ?? const [];
    final now = DateTime.now();

    return RefreshIndicator(
      onRefresh: () => ref.read(leadsProvider.notifier).refresh(),
      child: ListView.builder(
        controller: _scrollController,
        padding: const EdgeInsets.fromLTRB(12, 0, 12, 80),
        itemCount: leads.length + (hasMore ? 1 : 0),
        itemBuilder: (context, index) {
          if (index == leads.length) {
            return const Padding(
              padding: EdgeInsets.all(12),
              child: Center(child: CircularProgressIndicator()),
            );
          }
          final lead = leads[index];
          final waiting = lead.waitingSince;
          final target = (home: InteractionHome.lead, id: lead.id);
          final person = lead.firstName.trim().isNotEmpty
              ? lead.firstName.trim()
              : lead.name;
          return bulkRow(
            lead.id,
            LeadCard(
              lead: lead,
              sourceLabel: leadSourceLabel(lead.source, sources),
              waitingLabel: _filters.unanswered && waiting != null
                  ? 'waiting ${shortElapsed(now.difference(waiting))}'
                  : null,
              onCall: () => launchAndOfferLog(
                Uri(scheme: 'tel', path: lead.phone),
                kind: InteractionKind.call,
                target: target,
                personName: person,
              ),
              onEmail: () => launchAndOfferLog(
                Uri(scheme: 'mailto', path: lead.email),
                kind: InteractionKind.email,
                target: target,
                personName: person,
              ),
              onTap: () async {
                await context.push('/leads/${lead.id}');
                // A call logged on the detail screen answers the lead.
                if (mounted && _filters.unanswered) {
                  ref.read(leadsProvider.notifier).refresh();
                }
              },
              onTagTap: (tagId, tagLabel) =>
                  _applyFilters(_filters.withTag(id: tagId, label: tagLabel)),
            ),
          );
        },
      ),
    );
  }

  Widget _buildSearchBar() {
    final hasQuery = _searchController.text.isNotEmpty;
    return Container(
      color: AppColors.surfaceDim,
      padding: const EdgeInsets.fromLTRB(12, 6, 12, 6),
      child: TextField(
        controller: _searchController,
        onChanged: _onSearchChanged,
        style: AppTypography.body,
        textInputAction: TextInputAction.search,
        decoration: InputDecoration(
          hintText: 'Search name, company, or email',
          hintStyle: AppTypography.body.copyWith(color: AppColors.textTertiary),
          prefixIcon: Icon(
            LucideIcons.search,
            color: AppColors.textTertiary,
            size: 18,
          ),
          suffixIcon: hasQuery
              ? IconButton(
                  icon: Icon(
                    LucideIcons.x,
                    color: AppColors.textTertiary,
                    size: 16,
                  ),
                  tooltip: 'Clear search',
                  onPressed: () {
                    _searchController.clear();
                    _searchDebounce?.cancel();
                    _applyFilters(_filters.withSearch(null));
                  },
                )
              : null,
          filled: true,
          fillColor: AppColors.gray100,
          contentPadding: const EdgeInsets.symmetric(
            horizontal: 12,
            vertical: 10,
          ),
          border: OutlineInputBorder(
            borderRadius: BorderRadius.circular(8),
            borderSide: BorderSide.none,
          ),
          enabledBorder: OutlineInputBorder(
            borderRadius: BorderRadius.circular(8),
            borderSide: BorderSide.none,
          ),
          focusedBorder: OutlineInputBorder(
            borderRadius: BorderRadius.circular(8),
            borderSide: BorderSide(color: AppColors.primary500, width: 1),
          ),
        ),
      ),
    );
  }

  Widget _buildFilterBar() {
    return Container(
      color: AppColors.surface,
      child: SingleChildScrollView(
        scrollDirection: Axis.horizontal,
        padding: const EdgeInsets.fromLTRB(12, 6, 12, 8),
        child: Row(
          children: [
            if (_filters.unanswered || _offersUnanswered) ...[
              _FilterChip(
                label: 'Unanswered',
                isActive: _filters.unanswered,
                icon: LucideIcons.hourglass,
                toggle: true,
                onTap: () => _applyFilters(
                  _filters.withUnanswered(!_filters.unanswered),
                ),
              ),
              const SizedBox(width: 6),
            ],
            if (_filters.byScore || _offersScore) ...[
              _FilterChip(
                label: 'Best score',
                isActive: _filters.byScore,
                icon: LucideIcons.trendingUp,
                toggle: true,
                onTap: () =>
                    _applyFilters(_filters.withByScore(!_filters.byScore)),
              ),
              const SizedBox(width: 6),
            ],
            if (_activeView != null) ...[
              _FilterChip(
                label: _activeView == AppRoutes.viewHot
                    ? 'Hot leads'
                    : 'Follow-ups today',
                isActive: true,
                icon: _activeView == AppRoutes.viewHot
                    ? LucideIcons.flame
                    : LucideIcons.calendarClock,
                onTap: _clearAll,
              ),
              const SizedBox(width: 6),
            ],
            _FilterChip(
              label: _filters.assignedToLabel ?? 'Owner',
              isActive: _filters.assignedToId != null,
              icon: LucideIcons.user,
              onTap: _showAssigneeFilter,
            ),
            const SizedBox(width: 6),
            _FilterChip(
              // With more than one status selected there is no single label to
              // show, and printing one of them would name a filter narrower
              // than the list actually is.
              label: switch (_filters.statuses.length) {
                0 => 'Status',
                1 => _filters.statuses.first.displayName,
                final n => '$n statuses',
              },
              isActive: _filters.statuses.isNotEmpty,
              onTap: _showStatusFilter,
            ),
            const SizedBox(width: 6),
            _FilterChip(
              label: _filters.rating?.displayName ?? 'Rating',
              isActive: _filters.rating != null,
              icon: _filters.rating == LeadRating.hot
                  ? LucideIcons.flame
                  : null,
              onTap: _showRatingFilter,
            ),
            const SizedBox(width: 6),
            _FilterChip(
              label: _filters.source == null
                  ? 'Source'
                  : _sourceLabel(_filters.source!),
              isActive: _filters.source != null,
              onTap: _showSourceFilter,
            ),
            if (_filters.campaign != null) ...[
              const SizedBox(width: 6),
              _FilterChip(
                label: 'Campaign: ${_filters.campaign}',
                isActive: true,
                icon: LucideIcons.megaphone,
                onClear: () => _applyFilters(_filters.cleared(campaign: true)),
                onTap: () => _applyFilters(_filters.cleared(campaign: true)),
              ),
            ],
            if (_filters.consent case final consent?) ...[
              const SizedBox(width: 6),
              _FilterChip(
                label: 'Marketing: ${MarketingConsent.filterLabel(consent)}',
                isActive: true,
                onClear: () => _applyFilters(_filters.cleared(consent: true)),
                onTap: () => _applyFilters(_filters.cleared(consent: true)),
              ),
            ],
            if (_filters.tagId != null) ...[
              const SizedBox(width: 6),
              _FilterChip(
                label: 'Tag: ${_filters.tagLabel ?? ''}',
                isActive: true,
                icon: LucideIcons.tag,
                onClear: () => _applyFilters(_filters.cleared(tag: true)),
                onTap: () => _applyFilters(_filters.cleared(tag: true)),
              ),
            ],
            if (_filters.isActive) ...[
              const SizedBox(width: 6),
              GestureDetector(
                onTap: _clearAll,
                child: Container(
                  padding: const EdgeInsets.symmetric(
                    horizontal: 8,
                    vertical: 5,
                  ),
                  decoration: BoxDecoration(
                    color: AppColors.danger100,
                    borderRadius: BorderRadius.circular(4),
                  ),
                  child: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Icon(LucideIcons.x, size: 12, color: AppColors.danger600),
                      const SizedBox(width: 3),
                      Text(
                        'Clear',
                        style: AppTypography.caption.copyWith(
                          color: AppColors.danger600,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }

  Widget _buildResultsCount(
    AsyncValue<LeadsListData> async,
    int loadedCount,
    int totalCount,
  ) {
    // Until the first page lands there is no count to state. Printing
    // "0 leads" over a spinner reads as an empty org, which is what made a
    // failed load take a minute to tell apart from an empty list.
    if (async.value == null) {
      return _countStrip(async.hasError ? '' : 'Loading');
    }
    final isFiltered = _filters.isActive;
    final label = isFiltered
        ? '$loadedCount of $totalCount lead${totalCount == 1 ? '' : 's'} (filtered)'
        : '$totalCount lead${totalCount == 1 ? '' : 's'}';
    return _countStrip(label);
  }

  Widget _countStrip(String label) {
    return Container(
      width: double.infinity,
      color: AppColors.surfaceDim,
      padding: const EdgeInsets.fromLTRB(12, 6, 12, 8),
      child: Text(
        label,
        style: AppTypography.caption.copyWith(color: AppColors.textSecondary),
      ),
    );
  }

  void _import() => showCsvImportSheet(
    context,
    CsvImportTarget.leads,
    onImported: () => ref.read(leadsProvider.notifier).refresh(),
  );

  Widget _buildEmptyState() {
    final isFiltered = _filters.isActive;
    if (_filters.unanswered) {
      return EmptyState(
        icon: LucideIcons.checkCircle,
        title: 'Nobody is waiting',
        description: 'Every lead in this view has had a reply.',
        actionLabel: 'Clear filters',
        onAction: _clearAll,
      );
    }
    return EmptyState(
      icon: isFiltered ? LucideIcons.search : LucideIcons.users,
      title: isFiltered ? 'No leads match' : 'No leads yet',
      description: isFiltered
          ? 'Try adjusting your search or filters'
          : 'Start by adding your first lead',
      actionLabel: isFiltered ? 'Clear filters' : 'Add Lead',
      onAction: isFiltered
          ? _clearAll
          : () => context.push(AppRoutes.leadCreate),
      // As on the web's empty leads list. Not for a filter that matched
      // nothing: importing is not the answer to that.
      secondaryActionLabel: isFiltered ? null : 'Import',
      onSecondaryAction: isFiltered ? null : _import,
    );
  }

  // ─── Filter sheets ────────────────────────────────────────────────────────

  void _showAssigneeFilter() {
    final profileId = ref.read(profileProvider).value?.id;
    showModalBottomSheet(
      context: context,
      backgroundColor: AppColors.surface,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (context) => _FilterBottomSheet(
        title: 'Filter by Owner',
        options: [
          _FilterOption(
            label: 'Anyone',
            isSelected: _filters.assignedToId == null,
            onTap: () {
              _applyFilters(_filters.cleared(assignedTo: true));
              Navigator.pop(context);
            },
          ),
          if (profileId != null && profileId.isNotEmpty)
            _FilterOption(
              label: 'My leads',
              icon: LucideIcons.user,
              iconColor: AppColors.primary600,
              isSelected: _filters.assignedToId == profileId,
              onTap: () {
                _applyFilters(
                  _filters.withAssignee(id: profileId, label: 'Me'),
                );
                Navigator.pop(context);
              },
            ),
        ],
      ),
    );
  }

  void _showStatusFilter() {
    showModalBottomSheet(
      context: context,
      backgroundColor: AppColors.surface,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (context) => _FilterBottomSheet(
        title: 'Filter by Status',
        options: [
          _FilterOption(
            label: 'All statuses',
            isSelected: _filters.status == null,
            onTap: () {
              _applyFilters(_filters.cleared(status: true));
              Navigator.pop(context);
            },
          ),
          ...LeadStatus.values.map(
            (status) => _FilterOption(
              label: status.displayName,
              isSelected: _filters.status == status,
              color: status.color,
              onTap: () {
                _applyFilters(_filters.withStatus(status));
                Navigator.pop(context);
              },
            ),
          ),
        ],
      ),
    );
  }

  void _showRatingFilter() {
    showModalBottomSheet(
      context: context,
      backgroundColor: AppColors.surface,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (context) => _FilterBottomSheet(
        title: 'Filter by Rating',
        options: [
          _FilterOption(
            label: 'Any rating',
            isSelected: _filters.rating == null,
            onTap: () {
              _applyFilters(_filters.cleared(rating: true));
              Navigator.pop(context);
            },
          ),
          ...LeadRating.values.map(
            (rating) => _FilterOption(
              label: rating.displayName,
              icon: rating == LeadRating.hot ? LucideIcons.flame : null,
              iconColor: rating.color,
              color: rating == LeadRating.hot ? null : rating.color,
              isSelected: _filters.rating == rating,
              onTap: () {
                _applyFilters(_filters.withRating(rating));
                Navigator.pop(context);
              },
            ),
          ),
        ],
      ),
    );
  }

  String _sourceLabel(String key) => leadSourceLabel(
    key,
    shownLeadSources(ref.watch(leadSourcesProvider))?.sources ?? const [],
  );

  Future<void> _showSourceFilter() async {
    // Retired sources stay on their leads, so they stay filterable.
    final sources = (await leadSourcesForPicker(ref))?.sources ?? const [];
    if (!mounted) return;
    showModalBottomSheet(
      context: context,
      backgroundColor: AppColors.surface,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (context) => _FilterBottomSheet(
        title: 'Filter by Source',
        options: [
          _FilterOption(
            label: 'All sources',
            isSelected: _filters.source == null,
            onTap: () {
              _applyFilters(_filters.cleared(source: true));
              Navigator.pop(context);
            },
          ),
          for (final source in sources)
            _FilterOption(
              label: source.pickerLabel,
              isSelected: _filters.source == source.key,
              onTap: () {
                _applyFilters(_filters.withSource(source.key));
                Navigator.pop(context);
              },
            ),
        ],
      ),
    );
  }
}

/// Filter chip widget. If [onClear] is provided, the chevron is replaced with
/// an X and tapping clears the filter; otherwise tapping opens the picker.
class _FilterChip extends StatelessWidget {
  final String label;
  final bool isActive;
  final IconData? icon;
  final VoidCallback onTap;
  final VoidCallback? onClear;

  /// On or off with a tap, with no sheet behind it.
  final bool toggle;

  const _FilterChip({
    required this.label,
    required this.isActive,
    this.icon,
    required this.onTap,
    this.onClear,
    this.toggle = false,
  });

  @override
  Widget build(BuildContext context) {
    return GestureDetector(
      onTap: onTap,
      child: AnimatedContainer(
        duration: AppDurations.fast,
        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 5),
        decoration: BoxDecoration(
          color: isActive ? AppColors.primary100 : AppColors.gray100,
          borderRadius: BorderRadius.circular(4),
          border: isActive
              ? Border.all(color: AppColors.primary300, width: 1)
              : null,
        ),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            if (icon != null) ...[
              Icon(
                icon,
                size: 12,
                color: isActive ? AppColors.primary700 : AppColors.gray600,
              ),
              const SizedBox(width: 3),
            ],
            Text(
              label,
              style: AppTypography.caption.copyWith(
                color: isActive ? AppColors.primary700 : AppColors.gray700,
                fontWeight: isActive ? FontWeight.w600 : FontWeight.w500,
              ),
            ),
            if (!toggle || isActive) ...[
              const SizedBox(width: 3),
              Icon(
                onClear != null || toggle
                    ? LucideIcons.x
                    : LucideIcons.chevronDown,
                size: 12,
                color: isActive ? AppColors.primary700 : AppColors.gray600,
              ),
            ],
          ],
        ),
      ),
    );
  }
}

class _FilterBottomSheet extends StatelessWidget {
  final String title;
  final List<_FilterOption> options;

  const _FilterBottomSheet({required this.title, required this.options});

  @override
  Widget build(BuildContext context) {
    return SafeArea(
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Container(
            margin: const EdgeInsets.only(top: 8),
            width: 32,
            height: 4,
            decoration: BoxDecoration(
              color: AppColors.gray300,
              borderRadius: BorderRadius.circular(2),
            ),
          ),
          Padding(
            padding: const EdgeInsets.all(12),
            child: Text(title, style: AppTypography.label),
          ),
          ...options,
          const SizedBox(height: 12),
        ],
      ),
    );
  }
}

class _FilterOption extends StatelessWidget {
  final String label;
  final bool isSelected;
  final Color? color;
  final IconData? icon;
  final Color? iconColor;
  final VoidCallback onTap;

  const _FilterOption({
    required this.label,
    required this.isSelected,
    this.color,
    this.icon,
    this.iconColor,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    return InkWell(
      onTap: onTap,
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
        child: Row(
          children: [
            if (color != null) ...[
              Container(
                width: 10,
                height: 10,
                decoration: BoxDecoration(color: color, shape: BoxShape.circle),
              ),
              const SizedBox(width: 10),
            ],
            if (icon != null) ...[
              Icon(icon, size: 16, color: iconColor ?? AppColors.textSecondary),
              const SizedBox(width: 10),
            ],
            Expanded(
              child: Text(
                label,
                style: AppTypography.body.copyWith(
                  fontWeight: isSelected ? FontWeight.w600 : FontWeight.normal,
                  color: isSelected
                      ? AppColors.primary600
                      : AppColors.textPrimary,
                ),
              ),
            ),
            if (isSelected)
              Icon(LucideIcons.check, size: 18, color: AppColors.primary600),
          ],
        ),
      ),
    );
  }
}
