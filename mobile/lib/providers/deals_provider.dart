import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../config/api_config.dart';
import '../data/api/schema.g.dart' as api;
import '../data/models/attachment.dart';
import '../data/models/comment.dart';
import '../data/models/custom_field_definition.dart';
import '../data/models/deal.dart';
import '../data/models/deal_board.dart';
import '../data/models/deal_pipeline.dart';
import '../services/api_service.dart';
import 'deal_pipelines_provider.dart';
import 'leads_provider.dart' show AssignableUser;

/// How the list view sorts deals within a stage. Backend doesn't expose a
/// sort param so we apply this client-side over the loaded page.
enum DealSort { closeDateAsc, valueDesc, stageAgeDesc, updatedDesc }

extension DealSortX on DealSort {
  String get label {
    switch (this) {
      case DealSort.closeDateAsc:
        return 'Closest close date';
      case DealSort.valueDesc:
        return 'Largest value';
      case DealSort.stageAgeDesc:
        return 'Stalest first';
      case DealSort.updatedDesc:
        return 'Recently updated';
    }
  }
}

/// Filter state for the deals list. Each field maps to a backend query param.
class DealFilters {
  final String? search;

  /// A stage `code` of the pipeline the list is showing.
  final String? stage;
  final List<String> assignedToIds;
  final List<String> tagIds;
  final DateTime? createdFrom;
  final DateTime? createdTo;
  final DateTime? closingFrom;
  final DateTime? closingTo;
  final double? amountMin;
  final double? amountMax;
  final bool rottenOnly;

  const DealFilters({
    this.search,
    this.stage,
    this.assignedToIds = const [],
    this.tagIds = const [],
    this.createdFrom,
    this.createdTo,
    this.closingFrom,
    this.closingTo,
    this.amountMin,
    this.amountMax,
    this.rottenOnly = false,
  });

  bool get isEmpty =>
      (search == null || search!.isEmpty) &&
      stage == null &&
      assignedToIds.isEmpty &&
      tagIds.isEmpty &&
      createdFrom == null &&
      createdTo == null &&
      closingFrom == null &&
      closingTo == null &&
      amountMin == null &&
      amountMax == null &&
      !rottenOnly;

  /// A saved view's filters (`{param: [value, ...]}`) as this list's state:
  /// the parameters `filterQuery` sends, read back. The web searches deals
  /// with `search` and this screen with `name`; on this list both match the
  /// deal name, so either fills the search box. Unparseable values are
  /// dropped.
  factory DealFilters.fromQuery(Map<String, List<String>> query) {
    String? one(String key) {
      final values = query[key];
      return values == null || values.isEmpty ? null : values.first;
    }

    DateTime? day(String key) => DateTime.tryParse(one(key) ?? '');
    double? number(String key) => double.tryParse(one(key) ?? '');
    return DealFilters(
      search: one('search') ?? one('name'),
      stage: one('stage'),
      assignedToIds: query['assigned_to'] ?? const [],
      tagIds: query['tags'] ?? const [],
      createdFrom: day('created_at__gte'),
      createdTo: day('created_at__lte'),
      closingFrom: day('closed_on__gte'),
      closingTo: day('closed_on__lte'),
      amountMin: number('amount__gte'),
      amountMax: number('amount__lte'),
      rottenOnly: one('rotten') == 'true',
    );
  }

  /// How many "active" filter facets to show on the filter button badge.
  /// Search is excluded (it has its own UI affordance).
  int get badgeCount {
    var n = 0;
    if (stage != null) n++;
    if (assignedToIds.isNotEmpty) n++;
    if (tagIds.isNotEmpty) n++;
    if (createdFrom != null || createdTo != null) n++;
    if (closingFrom != null || closingTo != null) n++;
    if (amountMin != null || amountMax != null) n++;
    if (rottenOnly) n++;
    return n;
  }

  DealFilters copyWith({
    Object? search = _sentinel,
    Object? stage = _sentinel,
    List<String>? assignedToIds,
    List<String>? tagIds,
    Object? createdFrom = _sentinel,
    Object? createdTo = _sentinel,
    Object? closingFrom = _sentinel,
    Object? closingTo = _sentinel,
    Object? amountMin = _sentinel,
    Object? amountMax = _sentinel,
    bool? rottenOnly,
  }) {
    return DealFilters(
      search: identical(search, _sentinel) ? this.search : search as String?,
      stage: identical(stage, _sentinel) ? this.stage : stage as String?,
      assignedToIds: assignedToIds ?? this.assignedToIds,
      tagIds: tagIds ?? this.tagIds,
      createdFrom: identical(createdFrom, _sentinel)
          ? this.createdFrom
          : createdFrom as DateTime?,
      createdTo: identical(createdTo, _sentinel)
          ? this.createdTo
          : createdTo as DateTime?,
      closingFrom: identical(closingFrom, _sentinel)
          ? this.closingFrom
          : closingFrom as DateTime?,
      closingTo: identical(closingTo, _sentinel)
          ? this.closingTo
          : closingTo as DateTime?,
      amountMin: identical(amountMin, _sentinel)
          ? this.amountMin
          : amountMin as double?,
      amountMax: identical(amountMax, _sentinel)
          ? this.amountMax
          : amountMax as double?,
      rottenOnly: rottenOnly ?? this.rottenOnly,
    );
  }

  static const _sentinel = Object();
}

/// Bundle returned by [DealsNotifier.getDealDetail]. The detail endpoint
/// returns the opportunity alongside lookups (custom-field schema,
/// assignable users) that the detail screen needs to render and act on.
/// One step of the stage a deal is in, and who finished it when.
typedef DealStep = ({
  String id,
  String label,
  bool done,
  String doneBy,
  DateTime? doneAt,
});

List<DealStep> _stepsFrom(List<api.DealStep>? steps) => [
  for (final s in steps ?? const <api.DealStep>[])
    (
      id: s.id ?? '',
      label: s.label ?? '',
      done: s.done ?? false,
      doneBy: s.doneBy ?? '',
      doneAt: DateTime.tryParse(s.doneAt ?? '')?.toLocal(),
    ),
];

class DealDetail {
  final Deal deal;
  final List<CustomFieldDefinition> customFieldDefinitions;
  final List<AssignableUser> assignableUsers;
  final bool commentPermission;

  /// The server's delete rule for the signed-in user (`can_delete`): an
  /// admin, or whoever created the deal. False when it was not sent.
  final bool canDelete;

  /// What has to be done before the deal leaves its stage.
  final List<DealStep> steps;

  const DealDetail({
    required this.deal,
    this.customFieldDefinitions = const [],
    this.assignableUsers = const [],
    this.commentPermission = false,
    this.canDelete = false,
    this.steps = const [],
  });
}

/// Paginated deals snapshot, wrapped by AsyncValue for loading/error.
class DealsListData {
  final List<Deal> deals;
  final int totalCount;
  final bool hasMore;
  final int currentOffset;

  const DealsListData({
    this.deals = const [],
    this.totalCount = 0,
    this.hasMore = true,
    this.currentOffset = 0,
  });

  DealsListData copyWith({
    List<Deal>? deals,
    int? totalCount,
    bool? hasMore,
    int? currentOffset,
  }) {
    return DealsListData(
      deals: deals ?? this.deals,
      totalCount: totalCount ?? this.totalCount,
      hasMore: hasMore ?? this.hasMore,
      currentOffset: currentOffset ?? this.currentOffset,
    );
  }
}

/// AsyncNotifier driving the deals list + CRUD. The list page is the only
/// place that watches this; detail/form screens use the notifier directly
/// for one-shot fetches and mutations.
class DealsNotifier extends AsyncNotifier<DealsListData> {
  final ApiService _apiService = ApiService();
  static const int _pageSize = 20;

  DealFilters _filters = const DealFilters();
  DealFilters get filters => _filters;

  /// The pipeline the list shows, as last resolved against the org's
  /// pipelines. Null until the first page loads. See [activeDealPipeline].
  String? _pipelineId;
  String? get pipelineId => _pipelineId;

  @override
  Future<DealsListData> build() => _fetchPage(offset: 0);

  /// Replace filters and refetch from offset 0. Used by the search box, the
  /// filter sheet, and the "Assigned to me" quick chip.
  Future<void> setFilters(DealFilters filters) async {
    _filters = filters;
    await refresh();
  }

  /// A saved view: its pipeline, when it names one, and its filters, in one
  /// fetch. A pipeline deleted since falls back to the default, as it does
  /// for any stale id.
  Future<void> applyView({String? pipelineId, required DealFilters filters}) {
    if (pipelineId != null) _pipelineId = pipelineId;
    _filters = filters;
    return refresh();
  }

  /// Show another pipeline. The stage filter goes with the old one, since a
  /// stage code belongs to a pipeline.
  Future<void> setPipeline(String id) async {
    _pipelineId = id;
    _filters = _filters.copyWith(stage: null);
    await refresh();
  }

  /// Reload the first page (pull-to-refresh / after CRUD). The board reads
  /// the same filters and pipeline, so it is reloaded too, the next time it
  /// is on screen.
  Future<void> refresh() async {
    ref.invalidate(dealBoardProvider);
    state = const AsyncValue.loading();
    state = await AsyncValue.guard(() => _fetchPage(offset: 0));
  }

  /// Append the next page if there's more and we're not already loading.
  Future<void> loadMore() async {
    final current = state.value;
    if (current == null || !current.hasMore) return;
    if (state.isLoading) return;

    state = await AsyncValue.guard(() async {
      final next = await _fetchPage(offset: current.currentOffset);
      return current.copyWith(
        deals: [...current.deals, ...next.deals],
        totalCount: next.totalCount,
        hasMore: next.hasMore,
        currentOffset: next.currentOffset,
      );
    });
  }

  /// The list's pipeline and filters as the API reads them, without paging.
  /// The list asks with these and so does its CSV export, so the file holds
  /// what the screen shows. A `List` value is a repeated parameter.
  Future<Map<String, Object>> filterQuery() async {
    // Every page asks for one pipeline: two pipelines may use the same code
    // for different stages, and the board groups by code. Resolved each time
    // so a pipeline deleted since falls back to the default instead of to
    // nothing.
    final pipeline = activeDealPipeline(
      await ref.read(dealPipelinesProvider.future),
      _pipelineId,
    );
    _pipelineId = pipeline?.id;
    final f = _filters;
    return {
      if (pipeline != null && pipeline.id.isNotEmpty) 'pipeline': pipeline.id,
      if (f.search != null && f.search!.isNotEmpty) 'name': f.search!,
      if (f.stage != null) 'stage': f.stage!,
      if (f.assignedToIds.isNotEmpty) 'assigned_to': f.assignedToIds,
      if (f.tagIds.isNotEmpty) 'tags': f.tagIds,
      if (f.createdFrom != null) 'created_at__gte': _formatDate(f.createdFrom!),
      if (f.createdTo != null) 'created_at__lte': _formatDate(f.createdTo!),
      if (f.closingFrom != null) 'closed_on__gte': _formatDate(f.closingFrom!),
      if (f.closingTo != null) 'closed_on__lte': _formatDate(f.closingTo!),
      if (f.amountMin != null) 'amount__gte': f.amountMin!.toString(),
      if (f.amountMax != null) 'amount__lte': f.amountMax!.toString(),
      if (f.rottenOnly) 'rotten': 'true',
    };
  }

  Future<DealsListData> _fetchPage({required int offset}) async {
    final url = _withQuery(ApiConfig.opportunities, {
      'limit': _pageSize.toString(),
      'offset': offset.toString(),
      ...await filterQuery(),
    });
    final response = await _apiService.get(url);

    if (!response.success || response.data == null) {
      throw Exception(response.message ?? 'Failed to load deals');
    }

    final data = api.OpportunityListResponse.fromJson(response.data!);
    final rows = data.opportunities ?? const <api.OpportunityList>[];
    final newDeals = [for (final row in rows) Deal.fromJson(row.json)];

    return DealsListData(
      deals: newDeals,
      totalCount: data.opportunitiesCount ?? rows.length,
      hasMore: newDeals.length >= _pageSize,
      currentOffset: offset + newDeals.length,
    );
  }

  String _formatDate(DateTime d) {
    return '${d.year}-${d.month.toString().padLeft(2, '0')}-${d.day.toString().padLeft(2, '0')}';
  }

  /// Fetch a single deal from the API. Returns just the [Deal]; screens
  /// that need the surrounding lookups (custom-field schema, assignable
  /// users, comments, attachments, contacts) should call [getDealDetail].
  Future<Deal?> getDeal(String id) async {
    final detail = await getDealDetail(id);
    return detail?.deal;
  }

  /// Fetch a deal together with everything the detail screen needs to
  /// render and act on it: comments, attachments, custom-field
  /// definitions, contacts and the assignable user list. Keeps the lookups
  /// in one place rather than scattering parallel calls across the screen.
  ///
  /// [onNotFound] runs when the server answered 404, which it does both for a
  /// record that does not exist and for one this user may not open. Any other
  /// failure (offline, a 500) returns null without it, so a screen can say
  /// "not found" only when that is what the server said.
  Future<DealDetail?> getDealDetail(
    String id, {
    void Function()? onNotFound,
  }) async {
    try {
      final url = '${ApiConfig.opportunities}$id/';
      final response = await _apiService.get(url);

      if (!response.success || response.data == null) {
        debugPrint(
          '[deals_provider] getDealDetail($id) HTTP failed: '
          'status=${response.statusCode} message=${response.message}',
        );
        if (response.statusCode == 404) onNotFound?.call();
        return null;
      }

      final data = api.OpportunityDetailResponse.fromJson(response.data!);
      final dealObj = data.opportunityObj;
      if (dealObj == null) {
        debugPrint(
          '[deals_provider] getDealDetail($id): missing opportunity_obj',
        );
        return null;
      }

      // Comments and attachments come beside the deal, freshly queried.
      var deal = Deal.fromJson(dealObj.json);
      if (data.comments case final comments?) {
        deal = deal.copyWith(
          comments: [for (final c in comments) Comment.fromJson(c.json)],
        );
      }
      if (data.attachments case final attachments?) {
        deal = deal.copyWith(
          attachments: [
            for (final a in attachments) Attachment.fromJson(a.json),
          ],
        );
      }

      return DealDetail(
        deal: deal,
        customFieldDefinitions: customFieldDefinitionsIn(response.data!),
        assignableUsers: [
          for (final u in data.users ?? const <api.Profile>[])
            AssignableUser.fromJson(u.json),
        ],
        commentPermission: data.commentPermission ?? false,
        canDelete: data.canDelete ?? false,
        steps: _stepsFrom(data.steps),
      );
    } catch (e, st) {
      debugPrint('[deals_provider] getDealDetail($id) threw: $e\n$st');
      return null;
    }
  }

  /// Add a comment to a deal via the POST `/<id>/` endpoint (the same
  /// endpoint that handles attachment uploads).
  Future<({bool success, String? error})> addComment(
    String dealId,
    String comment,
  ) async {
    try {
      final url = '${ApiConfig.opportunities}$dealId/';
      final response = await _apiService.post(url, {'comment': comment});
      if (response.success) return (success: true, error: null);
      return (
        success: false,
        error: response.message ?? 'Failed to add comment',
      );
    } catch (e) {
      return (success: false, error: 'Failed to add comment: ${e.toString()}');
    }
  }

  Future<({bool success, String? error})> updateComment(
    String commentId,
    String comment,
  ) async {
    try {
      final url = ApiConfig.opportunityComment(commentId);
      final response = await _apiService.patch(url, {'comment': comment});
      if (response.success) return (success: true, error: null);
      return (
        success: false,
        error: response.message ?? 'Failed to update comment',
      );
    } catch (e) {
      return (
        success: false,
        error: 'Failed to update comment: ${e.toString()}',
      );
    }
  }

  Future<({bool success, String? error})> deleteComment(
    String commentId,
  ) async {
    try {
      final url = ApiConfig.opportunityComment(commentId);
      final response = await _apiService.delete(url);
      if (response.success) return (success: true, error: null);
      return (
        success: false,
        error: response.message ?? 'Failed to delete comment',
      );
    } catch (e) {
      return (
        success: false,
        error: 'Failed to delete comment: ${e.toString()}',
      );
    }
  }

  /// Create a new deal, list refreshes on success.
  Future<({bool success, String? error, Deal? deal})> createDeal(
    Deal deal, {
    bool withLeadSource = false,
  }) async {
    try {
      final response = await _apiService.post(
        ApiConfig.opportunities,
        deal.toJson(withLeadSource: withLeadSource),
      );

      if (response.success && response.data != null) {
        final isError =
            api.OpportunityCreateResponse.fromJson(response.data!).error ??
            true;
        if (!isError) {
          await refresh();
          return (success: true, error: null, deal: null);
        }
      }

      // `ApiService` has already read the server's error body into
      // `message`, whether `errors` is a field map or a plain string.
      return (
        success: false,
        error: response.message ?? 'Failed to create deal',
        deal: null,
      );
    } catch (e) {
      return (
        success: false,
        error: 'Failed to create deal: ${e.toString()}',
        deal: null,
      );
    }
  }

  /// Update an existing deal, list refreshes on success.
  Future<({bool success, String? error, Deal? deal})> updateDeal(
    String id,
    Deal deal, {
    bool withLeadSource = false,
  }) async {
    try {
      final url = '${ApiConfig.opportunities}$id/';
      final response = await _apiService.put(
        url,
        deal.toJson(withLeadSource: withLeadSource),
      );

      if (response.success && response.data != null) {
        final isError =
            api.OpportunityUpdateResponse.fromJson(response.data!).error ??
            true;
        if (!isError) {
          await refresh();
          return (success: true, error: null, deal: null);
        }
      }

      // `ApiService` has already read the server's error body into
      // `message`, whether `errors` is a field map or a plain string.
      return (
        success: false,
        error: response.message ?? 'Failed to update deal',
        deal: null,
      );
    } catch (e) {
      return (
        success: false,
        error: 'Failed to update deal: ${e.toString()}',
        deal: null,
      );
    }
  }

  /// Quick stage change, optimistic local update for snappy UX.
  ///
  /// Goes through the board's move endpoint rather than the deal's own
  /// `PATCH`, which is what dragging a card means and what the web board
  /// sends. Three things follow from that, none of which the deal edit path
  /// could do:
  ///
  /// * Dropping into a won or lost stage stamps `closed_by`, and saves
  ///   [closedOn] as the day it closed. The server refuses [closedOn] with an
  ///   open stage.
  /// * A won deal still has to record an amount. The server answers 400 naming
  ///   the field, which the caller shows; there is no amount to collect
  ///   mid-drag, so the deal has to be opened.
  /// * `probability` is set server-side from the destination stage, so it is
  ///   no longer sent from here. `Opportunity.save()` only fills a 0/None one,
  ///   which is why the move endpoint sets it explicitly.
  ///
  /// Sending no neighbours appends to the destination column, which is where a
  /// stage change with no position in mind belongs. The server only accepts a
  /// stage of the deal's own pipeline.
  ///
  /// `steps` is the moved card's progress through the steps of its new stage,
  /// from the move's answer.
  Future<({bool success, String? error, DealCardSteps? steps})> updateDealStage(
    String id,
    DealPipelineStage stage, {
    DateTime? closedOn,
  }) async {
    try {
      final response = await _apiService.patch(ApiConfig.opportunityMove(id), {
        'column_id': stage.code,
        if (closedOn != null) 'closed_on': _formatDate(closedOn),
      });

      if (response.success && response.data != null) {
        final moved = api.OpportunityMoveResponse.fromJson(response.data!);
        if (!(moved.error ?? true)) {
          final current = state.value;
          if (current != null) {
            final updatedDeals = current.deals
                .map(
                  (d) =>
                      d.id == id ? movedDeal(d, stage, closedOn: closedOn) : d,
                )
                .toList();
            state = AsyncValue.data(current.copyWith(deals: updatedDeals));
          }
          return (
            success: true,
            error: null,
            steps: DealCardSteps.of(moved.opportunity),
          );
        }
      }

      return (
        success: false,
        error: response.message ?? 'Failed to update stage',
        steps: null,
      );
    } catch (e) {
      return (
        success: false,
        error: 'Failed to update stage: ${e.toString()}',
        steps: null,
      );
    }
  }

  /// Tick a step of the deal's stage or take the tick back. Answers every step
  /// of the stage, or why it was refused.
  Future<({List<DealStep>? steps, String? error})> setStep(
    String id,
    String step, {
    required bool done,
  }) async {
    final response = await _apiService.put(
      ApiConfig.opportunityStep(id, step),
      {'done': done},
    );
    final data = response.data;
    if (response.success && data != null) {
      return (
        steps: _stepsFrom(api.DealStepsResponse.fromJson(data).steps),
        error: null,
      );
    }
    return (
      steps: null,
      error: response.statusCode == 404
          ? 'That step is gone, or the deal has moved.'
          : response.message ?? 'Could not save that step',
    );
  }

  /// Set only the close date, null to clear it. Undoing a close puts the
  /// expected date back this way, since the move endpoint keeps the date.
  Future<({bool success, String? error})> setCloseDate(
    String id,
    DateTime? date,
  ) async {
    final response = await _apiService.patch('${ApiConfig.opportunities}$id/', {
      'closed_on': date == null ? null : _formatDate(date),
    });
    return (
      success: response.success,
      error: response.success
          ? null
          : response.message ?? 'Failed to update the close date',
    );
  }

  /// Delete a deal, local state mutation (no full refresh).
  Future<({bool success, String? error})> deleteDeal(String id) async {
    try {
      final url = '${ApiConfig.opportunities}$id/';
      final response = await _apiService.delete(url);

      if (response.success) {
        ref.invalidate(dealBoardProvider);
        final current = state.value;
        if (current != null) {
          state = AsyncValue.data(
            current.copyWith(
              deals: current.deals.where((d) => d.id != id).toList(),
              totalCount: current.totalCount - 1,
            ),
          );
        }
        return (success: true, error: null);
      }

      return (
        success: false,
        error: response.message ?? 'Failed to delete deal',
      );
    } catch (e) {
      return (success: false, error: 'Failed to delete deal: ${e.toString()}');
    }
  }
}

final dealsProvider = AsyncNotifierProvider<DealsNotifier, DealsListData>(
  DealsNotifier.new,
);

/// [url] with [query] as its query string. A `List` value is a repeated
/// parameter.
String _withQuery(String url, Map<String, Object> query) => Uri.parse(url)
    .replace(
      queryParameters: query.map(
        (k, v) => MapEntry(k, v is List ? v : v.toString()),
      ),
    )
    .toString();

/// [deal] as it is right after a move into [stage]. A move restarts the stage
/// clock, so the aging badge goes, and the server sets the stage's odds.
Deal movedDeal(Deal deal, DealPipelineStage stage, {DateTime? closedOn}) =>
    deal.copyWith(
      closeDate: closedOn,
      stage: stage.code,
      stageLabel: stage.label,
      stageKind: stage.kind,
      probability: dealStageProbability(stage.code, stage.kind),
      daysInStageServer: 0,
      agingStatus: 'green',
      updatedAt: DateTime.now(),
    );

/// The deal board, read from `GET /opportunities/kanban/` with the list's
/// pipeline and filters (`DealsNotifier.filterQuery`), as the web board reads
/// it. Every column arrives whole up to the server's cap of 100 cards, with
/// its true count beside it, instead of being assembled from every page of
/// the list.
///
/// A list reload ([DealsNotifier.refresh], which every filter, pipeline and
/// saved-view change goes through) invalidates this, so the two never
/// disagree about what is being shown.
class DealBoardNotifier extends AsyncNotifier<DealBoard> {
  final ApiService _apiService = ApiService();

  @override
  Future<DealBoard> build() => fetch();

  /// Read the board. Separate from [build] so a test can stand one in.
  Future<DealBoard> fetch() async {
    final query = await ref.read(dealsProvider.notifier).filterQuery();
    final response = await _apiService.get(
      _withQuery(ApiConfig.opportunitiesKanban, query),
    );
    if (!response.success || response.data == null) {
      throw Exception(response.message ?? 'Failed to load the board');
    }
    return DealBoard.fromJson(response.data!);
  }

  Future<void> refresh() async {
    state = const AsyncValue.loading();
    state = await AsyncValue.guard(fetch);
  }

  /// Move [deal] into [stage] through the move endpoint
  /// ([DealsNotifier.updateDealStage]). On success the card changes column
  /// here at once; on failure the board is left as it was.
  Future<({bool success, String? error})> moveDeal(
    Deal deal,
    DealPipelineStage stage, {
    DateTime? closedOn,
  }) async {
    final result = await ref
        .read(dealsProvider.notifier)
        .updateDealStage(deal.id, stage, closedOn: closedOn);
    final board = state.value;
    if (result.success && board != null) {
      state = AsyncValue.data(
        board.withMove(
          movedDeal(deal, stage, closedOn: closedOn),
          steps: result.steps,
        ),
      );
    }
    return (success: result.success, error: result.error);
  }
}

final dealBoardProvider = AsyncNotifierProvider<DealBoardNotifier, DealBoard>(
  DealBoardNotifier.new,
);

/// Convenience providers. Read from the AsyncValue so screen code stays the
/// same shape as before the riverpod 3 migration.
final dealsListProvider = Provider<List<Deal>>((ref) {
  return ref.watch(dealsProvider).value?.deals ?? const [];
});

final dealsLoadingProvider = Provider<bool>((ref) {
  return ref.watch(dealsProvider).isLoading;
});

final dealsErrorProvider = Provider<String?>((ref) {
  return ref.watch(dealsProvider).error?.toString();
});

/// Authoritative active count. Derived from server `opportunities_count`
/// minus locally-known closed deals. Best-effort when the API doesn't
/// distinguish open/closed in its count.
final activeDealsTotalCountProvider = Provider<int>((ref) {
  final data = ref.watch(dealsProvider).value;
  if (data == null) return 0;
  // Backend `opportunities_count` is the total matching the current filters,
  // not just the loaded page. If the filter set already pins to non-closed
  // stages (rotten=true, or stage != closed_*), prefer that; otherwise fall
  // back to scanning the loaded subset.
  final loadedClosed = data.deals.where((d) => d.isClosed).length;
  return (data.totalCount - loadedClosed).clamp(0, data.totalCount);
});

/// Snapshot of per-currency totals for the currently-loaded active deals.
/// The list view summarizes pipeline by currency so mixed-currency orgs
/// don't see nonsense like USD + EUR summed.
class PipelineBucket {
  final Currency currency;
  final double totalValue;
  final double weightedValue;
  final int count;
  const PipelineBucket({
    required this.currency,
    required this.totalValue,
    required this.weightedValue,
    required this.count,
  });
}

class PipelineSummary {
  final List<PipelineBucket> buckets;
  final bool loadedSubset;
  const PipelineSummary({required this.buckets, required this.loadedSubset});

  /// Currency with the largest active total, used as the "primary" chip
  /// when there are multiple currencies in play.
  PipelineBucket? get primary {
    if (buckets.isEmpty) return null;
    final sorted = [...buckets]
      ..sort((a, b) => b.totalValue.compareTo(a.totalValue));
    return sorted.first;
  }

  bool get isMixed => buckets.length > 1;
}

final pipelineSummaryProvider = Provider<PipelineSummary>((ref) {
  final data = ref.watch(dealsProvider).value;
  if (data == null) {
    return const PipelineSummary(buckets: [], loadedSubset: true);
  }
  // We can only mark "complete" when we've loaded every page; that lets the
  // UI add a tilde to the chip when the totals are an undercount.
  return _summarise(data.deals, loadedSubset: data.hasMore);
});

/// The same summary for the board. Its open columns are whole unless one is
/// past the server's cap, and their `item_count` is the exact active count.
final dealBoardSummaryProvider =
    Provider<({PipelineSummary summary, int active})>((ref) {
      final board = ref.watch(dealBoardProvider).value;
      final open = (board?.columns ?? const <DealBoardColumn>[]).where(
        (c) => !c.isClosed,
      );
      return (
        summary: _summarise([
          for (final c in open) ...c.cards.map((card) => card.deal),
        ], loadedSubset: board == null || open.any((c) => c.isTruncated)),
        active: open.fold(0, (sum, c) => sum + c.itemCount),
      );
    });

PipelineSummary _summarise(Iterable<Deal> deals, {required bool loadedSubset}) {
  final Map<Currency, _BucketAccum> acc = {};
  for (final d in deals) {
    if (d.isClosed) continue;
    final a = acc.putIfAbsent(d.currency, _BucketAccum.new);
    a.total += d.value;
    a.weighted += d.value * (d.probability / 100.0);
    a.count += 1;
  }
  final buckets =
      acc.entries
          .map(
            (e) => PipelineBucket(
              currency: e.key,
              totalValue: e.value.total,
              weightedValue: e.value.weighted,
              count: e.value.count,
            ),
          )
          .toList()
        ..sort((a, b) => b.totalValue.compareTo(a.totalValue));
  return PipelineSummary(buckets: buckets, loadedSubset: loadedSubset);
}

class _BucketAccum {
  double total = 0;
  double weighted = 0;
  int count = 0;
}
