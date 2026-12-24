import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../config/api_config.dart';
import '../data/api/schema.g.dart' as api;
import '../data/models/attachment.dart';
import '../data/models/custom_field_definition.dart';
import '../data/models/lead.dart';
import '../data/models/lead_board.dart' show LeadStageRef;
import '../data/models/comment.dart';
import '../services/api_service.dart';

/// Bundle returned by [LeadsNotifier.getLeadDetail]. The detail endpoint
/// returns the lead alongside lookups (custom-field schema, attachments,
/// assignable users) that the detail screen needs to render and act on.
class LeadDetail {
  final Lead lead;
  final List<CustomFieldDefinition> customFieldDefinitions;
  final List<AssignableUser> assignableUsers;

  /// The pipeline stage the lead is in, or null when it is in none.
  final LeadStageRef? stage;

  /// The server's delete rule for the signed-in user (`can_delete`), false
  /// when it was not sent.
  final bool canDelete;

  /// The scoring rules that hold for the lead, by name and points.
  final List<({String name, int points})> scoreRules;

  const LeadDetail({
    required this.lead,
    this.customFieldDefinitions = const [],
    this.assignableUsers = const [],
    this.stage,
    this.canDelete = false,
    this.scoreRules = const [],
  });
}

/// Minimal profile shape used by the assignee picker. Mirrors what the
/// backend `users` array returns under the lead detail endpoint.
class AssignableUser {
  final String id;
  final String label;
  final String? profilePic;
  const AssignableUser({
    required this.id,
    required this.label,
    this.profilePic,
  });

  /// Reads a `Profile`, as the lead detail's `users` lists them.
  factory AssignableUser.fromJson(Map<String, dynamic> json) {
    final w = api.Profile.fromJson(json);
    final name = w.userDetails?.name?.trim() ?? '';
    final label = name.isNotEmpty ? name : (w.userDetails?.email ?? '');
    return AssignableUser(
      id: w.id ?? '',
      label: label.isEmpty ? 'Unknown' : label,
      profilePic: w.userDetails?.profilePic,
    );
  }
}

/// Server-side filter state for the leads list. Each non-null field becomes
/// a query param on `/api/leads/`.
class LeadFilters {
  final String? search;
  // A set rather than one value, because the dashboard's Hot Leads badge means
  // "assigned or in process", which is narrower than the open-leads list's own
  // "not converted, not closed". The filter sheet is still single-select and
  // stores its choice as a one-element set.
  final Set<LeadStatus> statuses;
  // A source key. The org edits its list, so any key is taken as given.
  final String? source;
  // `utm_campaign`, which only a saved view from the web sets.
  final String? campaign;
  // `given`, `withdrawn` or `none`, likewise.
  final String? consent;
  final LeadRating? rating;
  // Assignee profile id. null = anyone (no filter).
  final String? assignedToId;
  // Display label for the active assignee filter (e.g. "Me"). Not sent to
  // backend; used by the UI to render the chip without a profile lookup.
  final String? assignedToLabel;
  final String? tagId;
  final String? tagLabel;
  // ISO date (yyyy-MM-dd). Follow-ups due on exactly this day.
  final String? nextFollowUp;

  /// Leads waiting for a first reply, oldest wait first (server-side).
  final bool unanswered;

  /// Highest score first (server-side).
  final bool byScore;

  const LeadFilters({
    this.search,
    this.statuses = const {},
    this.source,
    this.campaign,
    this.consent,
    this.rating,
    this.assignedToId,
    this.assignedToLabel,
    this.tagId,
    this.tagLabel,
    this.nextFollowUp,
    this.unanswered = false,
    this.byScore = false,
  });

  /// The single selected status, or null when none or several are selected.
  /// The filter sheet is single-select, so this is what it reads and shows.
  LeadStatus? get status => statuses.length == 1 ? statuses.first : null;

  /// The dashboard's "Hot Leads" badge: rated hot, and still being worked.
  /// `ApiHomeView` scopes that count to these two statuses, which is narrower
  /// than the open-leads list's own "not converted, not closed", so leaving
  /// them off would show a bigger number than the badge that opened the list.
  factory LeadFilters.hot() => const LeadFilters(
    rating: LeadRating.hot,
    statuses: {LeadStatus.assigned, LeadStatus.inProcess},
  );

  /// The dashboard's "Follow-ups" badge: a follow-up falling on the given day.
  factory LeadFilters.followUpsOn(DateTime day) => LeadFilters(
    nextFollowUp:
        '${day.year.toString().padLeft(4, '0')}-'
        '${day.month.toString().padLeft(2, '0')}-'
        '${day.day.toString().padLeft(2, '0')}',
  );

  /// The home screen's "Unanswered" badge.
  factory LeadFilters.unansweredOnly() => const LeadFilters(unanswered: true);

  /// A saved view's filters (`{param: [value, ...]}`) as this list's state:
  /// the parameters [filterQuery] sends, read back. A value this list does not
  /// offer is dropped rather than guessed at. The labels are the screen's to
  /// look up.
  factory LeadFilters.fromQuery(
    Map<String, List<String>> query, {
    String? assignedToLabel,
    String? tagLabel,
  }) {
    String? one(String key) {
      final values = query[key];
      return values == null || values.isEmpty ? null : values.first;
    }

    T? match<T>(List<T> all, String? raw, String Function(T) value) {
      for (final option in all) {
        if (raw != null && value(option) == raw) return option;
      }
      return null;
    }

    final assignee = one('assigned_to');
    final tag = one('tags');
    final source = one('source');
    return LeadFilters(
      search: one('search'),
      statuses: {
        for (final raw in query['status'] ?? const <String>[])
          ?match(LeadStatus.values, raw, (s) => s.value),
      },
      source: source == null || source.isEmpty ? null : source,
      campaign: one('campaign'),
      consent: one('marketing_consent'),
      rating: match(LeadRating.values, one('rating'), (r) => r.value),
      assignedToId: assignee,
      assignedToLabel: assignee == null ? null : assignedToLabel,
      tagId: tag,
      tagLabel: tag == null ? null : tagLabel,
      nextFollowUp: one('next_follow_up'),
      unanswered: one('unanswered') == 'true',
      byScore: one('sort') == 'score',
    );
  }

  bool get isEmpty =>
      (search == null || search!.isEmpty) &&
      statuses.isEmpty &&
      source == null &&
      campaign == null &&
      consent == null &&
      rating == null &&
      (assignedToId == null || assignedToId!.isEmpty) &&
      tagId == null &&
      nextFollowUp == null &&
      !unanswered &&
      !byScore;

  bool get isActive => !isEmpty;

  /// Like copyWith but lets callers explicitly clear individual fields by
  /// passing the sentinel below. Dart copyWith can't distinguish "no change"
  /// from "set to null", so we use named clear flags.
  LeadFilters cleared({
    bool search = false,
    bool status = false,
    bool source = false,
    bool campaign = false,
    bool consent = false,
    bool rating = false,
    bool assignedTo = false,
    bool tag = false,
    bool nextFollowUp = false,
    bool unanswered = false,
  }) {
    return LeadFilters(
      search: search ? null : this.search,
      statuses: status ? const {} : statuses,
      source: source ? null : this.source,
      campaign: campaign ? null : this.campaign,
      consent: consent ? null : this.consent,
      rating: rating ? null : this.rating,
      assignedToId: assignedTo ? null : assignedToId,
      assignedToLabel: assignedTo ? null : assignedToLabel,
      tagId: tag ? null : tagId,
      tagLabel: tag ? null : tagLabel,
      nextFollowUp: nextFollowUp ? null : this.nextFollowUp,
      unanswered: unanswered ? false : this.unanswered,
      byScore: byScore,
    );
  }

  LeadFilters withSearch(String? value) => LeadFilters(
    search: (value == null || value.isEmpty) ? null : value,
    statuses: statuses,
    source: source,
    campaign: campaign,
    consent: consent,
    rating: rating,
    assignedToId: assignedToId,
    assignedToLabel: assignedToLabel,
    tagId: tagId,
    tagLabel: tagLabel,
    nextFollowUp: nextFollowUp,
    unanswered: unanswered,
    byScore: byScore,
  );

  LeadFilters withStatus(LeadStatus? value) =>
      withStatuses(value == null ? const {} : {value});

  LeadFilters withStatuses(Set<LeadStatus> value) => LeadFilters(
    search: search,
    statuses: value,
    source: source,
    campaign: campaign,
    consent: consent,
    rating: rating,
    assignedToId: assignedToId,
    assignedToLabel: assignedToLabel,
    tagId: tagId,
    tagLabel: tagLabel,
    nextFollowUp: nextFollowUp,
    unanswered: unanswered,
    byScore: byScore,
  );

  LeadFilters withSource(String? value) => LeadFilters(
    search: search,
    statuses: statuses,
    source: value,
    campaign: campaign,
    consent: consent,
    rating: rating,
    assignedToId: assignedToId,
    assignedToLabel: assignedToLabel,
    tagId: tagId,
    tagLabel: tagLabel,
    nextFollowUp: nextFollowUp,
    unanswered: unanswered,
    byScore: byScore,
  );

  LeadFilters withRating(LeadRating? value) => LeadFilters(
    search: search,
    statuses: statuses,
    source: source,
    campaign: campaign,
    consent: consent,
    rating: value,
    assignedToId: assignedToId,
    assignedToLabel: assignedToLabel,
    tagId: tagId,
    tagLabel: tagLabel,
    nextFollowUp: nextFollowUp,
    unanswered: unanswered,
    byScore: byScore,
  );

  LeadFilters withAssignee({String? id, String? label}) => LeadFilters(
    search: search,
    statuses: statuses,
    source: source,
    campaign: campaign,
    consent: consent,
    rating: rating,
    assignedToId: id,
    assignedToLabel: label,
    tagId: tagId,
    tagLabel: tagLabel,
    nextFollowUp: nextFollowUp,
    unanswered: unanswered,
    byScore: byScore,
  );

  LeadFilters withTag({String? id, String? label}) => LeadFilters(
    search: search,
    statuses: statuses,
    source: source,
    campaign: campaign,
    consent: consent,
    rating: rating,
    assignedToId: assignedToId,
    assignedToLabel: assignedToLabel,
    tagId: id,
    tagLabel: label,
    nextFollowUp: nextFollowUp,
    unanswered: unanswered,
    byScore: byScore,
  );

  LeadFilters withUnanswered(bool value) => LeadFilters(
    search: search,
    statuses: statuses,
    source: source,
    campaign: campaign,
    consent: consent,
    rating: rating,
    assignedToId: assignedToId,
    assignedToLabel: assignedToLabel,
    tagId: tagId,
    tagLabel: tagLabel,
    nextFollowUp: nextFollowUp,
    unanswered: value,
    byScore: byScore,
  );

  LeadFilters withByScore(bool value) => LeadFilters(
    search: search,
    statuses: statuses,
    source: source,
    campaign: campaign,
    consent: consent,
    rating: rating,
    assignedToId: assignedToId,
    assignedToLabel: assignedToLabel,
    tagId: tagId,
    tagLabel: tagLabel,
    nextFollowUp: nextFollowUp,
    unanswered: unanswered,
    byScore: value,
  );

  LeadFilters withNextFollowUp(String? value) => LeadFilters(
    search: search,
    statuses: statuses,
    source: source,
    campaign: campaign,
    consent: consent,
    rating: rating,
    assignedToId: assignedToId,
    assignedToLabel: assignedToLabel,
    tagId: tagId,
    tagLabel: tagLabel,
    nextFollowUp: value,
    unanswered: unanswered,
    byScore: byScore,
  );
}

/// Paginated leads snapshot, wrapped by AsyncValue.
class LeadsListData {
  final List<Lead> leads;
  final int totalCount;
  final bool hasMore;
  final int currentOffset;

  /// Whether any scoring rule counts, so the list can be put in that order.
  final bool scoring;

  const LeadsListData({
    this.leads = const [],
    this.totalCount = 0,
    this.hasMore = true,
    this.currentOffset = 0,
    this.scoring = false,
  });

  /// The API marks each lead answered or not, so it can list unanswered ones.
  /// An older API sends no `is_unanswered` and ignores the filter.
  bool get offersUnanswered => leads.any((l) => l.isUnanswered != null);

  LeadsListData copyWith({
    List<Lead>? leads,
    int? totalCount,
    bool? hasMore,
    int? currentOffset,
  }) {
    return LeadsListData(
      leads: leads ?? this.leads,
      totalCount: totalCount ?? this.totalCount,
      hasMore: hasMore ?? this.hasMore,
      currentOffset: currentOffset ?? this.currentOffset,
      scoring: scoring,
    );
  }
}

class LeadsNotifier extends AsyncNotifier<LeadsListData> {
  final ApiService _apiService = ApiService();
  static const int _pageSize = 20;

  LeadFilters _filters = const LeadFilters();
  LeadFilters get filters => _filters;

  @override
  Future<LeadsListData> build() => _fetchPage(offset: 0);

  /// Replace filters and refetch from offset 0.
  Future<void> setFilters(LeadFilters filters) async {
    _filters = filters;
    await refresh();
  }

  Future<void> refresh() async {
    state = const AsyncValue.loading();
    state = await AsyncValue.guard(() => _fetchPage(offset: 0));
  }

  Future<void> loadMore() async {
    final current = state.value;
    if (current == null || !current.hasMore) return;
    if (state.isLoading) return;

    state = await AsyncValue.guard(() async {
      final next = await _fetchPage(offset: current.currentOffset);
      return current.copyWith(
        leads: [...current.leads, ...next.leads],
        totalCount: next.totalCount,
        hasMore: next.hasMore,
        currentOffset: next.currentOffset,
      );
    });
  }

  /// The list's filters as the API reads them, without paging. The list
  /// asks with these and so does its CSV export, so the file holds what the
  /// screen shows. A `List` value is a repeated parameter, which is how the
  /// API takes more than one status.
  Map<String, Object> get filterQuery {
    final f = _filters;
    return {
      if (f.search != null && f.search!.isNotEmpty) 'search': f.search!,
      if (f.statuses.isNotEmpty)
        'status': f.statuses.map((s) => s.value).toList(),
      if (f.source != null) 'source': f.source!,
      if (f.campaign != null) 'campaign': f.campaign!,
      if (f.consent != null) 'marketing_consent': f.consent!,
      if (f.rating != null) 'rating': f.rating!.value,
      if (f.assignedToId != null && f.assignedToId!.isNotEmpty)
        'assigned_to': f.assignedToId!,
      if (f.tagId != null && f.tagId!.isNotEmpty) 'tags': f.tagId!,
      if (f.nextFollowUp != null && f.nextFollowUp!.isNotEmpty)
        'next_follow_up': f.nextFollowUp!,
      if (f.unanswered) 'unanswered': 'true',
      if (f.byScore) 'sort': 'score',
    };
  }

  Future<LeadsListData> _fetchPage({required int offset}) async {
    // `dynamic` so a value can be a List: `Uri.replace` turns one into a
    // repeated parameter.
    final queryParams = <String, dynamic>{
      'limit': _pageSize.toString(),
      'offset': offset.toString(),
      ...filterQuery,
    };

    final url = Uri.parse(
      ApiConfig.leads,
    ).replace(queryParameters: queryParams).toString();
    final response = await _apiService.get(url);

    if (!response.success || response.data == null) {
      throw Exception(response.message ?? 'Failed to load leads');
    }

    final data = api.LeadListResponse.fromJson(response.data!);
    final open = data.openLeads;
    final closed = data.closeLeads;
    final newLeads = [
      for (final row in [...?open?.openLeads, ...?closed?.closeLeads])
        Lead.fromJson(row.json),
    ];
    final totalCount = (open?.leadsCount ?? 0) + (closed?.leadsCount ?? 0);

    return LeadsListData(
      leads: newLeads,
      totalCount: totalCount,
      hasMore: newLeads.length >= _pageSize,
      currentOffset: offset + newLeads.length,
      scoring: data.scoring == true,
    );
  }

  /// Fetch a single lead from the API (with comments + attachments). Returns
  /// just the lead. Callers that also need custom-field schema or the list of
  /// assignable users should use [getLeadDetail] instead.
  Future<Lead?> getLeadById(String id) async {
    final detail = await getLeadDetail(id);
    return detail?.lead;
  }

  /// Fetch a lead together with everything the detail screen needs to render
  /// and act on it: top-level comments and attachments, custom-field
  /// definitions, and the assignable user list. Keeps lookups in one place
  /// rather than scattering parallel calls across the screen.
  ///
  /// [onNotFound] runs when the server answered 404, which it does both for a
  /// record that does not exist and for one this user may not open. Any other
  /// failure (offline, a 500) returns null without it, so a screen can say
  /// "not found" only when that is what the server said.
  Future<LeadDetail?> getLeadDetail(
    String id, {
    void Function()? onNotFound,
  }) async {
    try {
      final url = '${ApiConfig.leads}$id/';
      final response = await _apiService.get(url);

      if (!response.success || response.data == null) {
        debugPrint(
          '[leads_provider] getLeadDetail($id) HTTP failed: '
          'status=${response.statusCode} message=${response.message}',
        );
        if (response.statusCode == 404) onNotFound?.call();
        return null;
      }

      final data = api.LeadDetailResponse.fromJson(response.data!);
      final leadObj = data.leadObj;
      if (leadObj == null) {
        debugPrint('[leads_provider] getLeadDetail($id): missing lead_obj');
        return null;
      }

      // Comments and attachments come beside the lead, freshly queried.
      var lead = Lead.fromJson(leadObj.json);
      final comments = data.comments ?? const <api.LeadComment>[];
      if (comments.isNotEmpty) {
        lead = lead.copyWith(
          comments: [for (final c in comments) Comment.fromJson(c.json)],
        );
      }
      final attachments = data.attachments ?? const <api.Attachments>[];
      if (attachments.isNotEmpty) {
        lead = lead.copyWith(
          attachments: [
            for (final a in attachments) Attachment.fromJson(a.json),
          ],
        );
      }

      return LeadDetail(
        lead: lead,
        customFieldDefinitions: customFieldDefinitionsIn(response.data!),
        assignableUsers: [
          for (final u in data.users ?? const <api.Profile>[])
            AssignableUser.fromJson(u.json),
        ],
        // `lead_obj.stage` is only an id; the names travel beside it.
        stage: LeadStageRef.fromJson(data.pipelineStage?.json),
        canDelete: data.canDelete ?? false,
        scoreRules: [
          for (final r in data.scoreRules ?? const <api.LeadScoreRule>[])
            (name: r.name ?? '', points: r.points ?? 0),
        ],
      );
    } catch (e, st) {
      debugPrint('[leads_provider] getLeadDetail($id) threw: $e\n$st');
      return null;
    }
  }

  Future<ApiResponse<Map<String, dynamic>>> createLead(
    Map<String, dynamic> leadData,
  ) async {
    try {
      final response = await _apiService.post(ApiConfig.leads, leadData);
      if (response.success) await refresh();
      return response;
    } catch (e) {
      return ApiResponse(success: false, message: e.toString(), statusCode: 0);
    }
  }

  /// PATCH, never PUT. `LeadDetailView.put` clears `contacts`, `teams`,
  /// `tags` and `assigned_to` whether or not the body mentions them. The edit
  /// form sends neither contacts nor teams, and the detail screen's sheets
  /// send a single key, so a PUT from either one stripped the rest. PATCH
  /// touches a relation only when its key is present, and saves the other
  /// fields before converting when the body also sets `converted`.
  Future<ApiResponse<Map<String, dynamic>>> updateLead(
    String id,
    Map<String, dynamic> leadData,
  ) async {
    try {
      final url = '${ApiConfig.leads}$id/';
      final response = await _apiService.patch(url, leadData);
      if (response.success) await refresh();
      return response;
    } catch (e) {
      return ApiResponse(success: false, message: e.toString(), statusCode: 0);
    }
  }

  /// Quick status change, optimistic local update.
  Future<ApiResponse<Map<String, dynamic>>> updateLeadStatus(
    String id,
    LeadStatus status,
  ) async {
    try {
      final url = '${ApiConfig.leads}$id/';
      final response = await _apiService.patch(url, {'status': status.value});

      if (response.success) {
        final current = state.value;
        if (current != null) {
          final updatedLeads = current.leads.map((l) {
            if (l.id == id) return l.copyWith(status: status);
            return l;
          }).toList();
          state = AsyncValue.data(current.copyWith(leads: updatedLeads));
        }
      }
      return response;
    } catch (e) {
      return ApiResponse(success: false, message: e.toString(), statusCode: 0);
    }
  }

  Future<ApiResponse<Map<String, dynamic>>> deleteLead(String id) async {
    try {
      final url = '${ApiConfig.leads}$id/';
      final response = await _apiService.delete(url);
      if (response.success) {
        final current = state.value;
        if (current != null) {
          state = AsyncValue.data(
            current.copyWith(
              leads: current.leads.where((l) => l.id != id).toList(),
              totalCount: current.totalCount > 0 ? current.totalCount - 1 : 0,
            ),
          );
        }
      }
      return response;
    } catch (e) {
      return ApiResponse(success: false, message: e.toString(), statusCode: 0);
    }
  }

  Future<ApiResponse<Map<String, dynamic>>> addComment(
    String leadId,
    String comment,
  ) async {
    try {
      final url = '${ApiConfig.leads}$leadId/';
      return await _apiService.post(url, {'comment': comment});
    } catch (e) {
      return ApiResponse(success: false, message: e.toString(), statusCode: 0);
    }
  }

  Future<ApiResponse<Map<String, dynamic>>> updateComment(
    String commentId,
    String comment,
  ) async {
    try {
      final url = ApiConfig.leadComment(commentId);
      return await _apiService.patch(url, {'comment': comment});
    } catch (e) {
      return ApiResponse(success: false, message: e.toString(), statusCode: 0);
    }
  }

  Future<ApiResponse<Map<String, dynamic>>> deleteComment(
    String commentId,
  ) async {
    try {
      final url = ApiConfig.leadComment(commentId);
      return await _apiService.delete(url);
    } catch (e) {
      return ApiResponse(success: false, message: e.toString(), statusCode: 0);
    }
  }
}

final leadsProvider = AsyncNotifierProvider<LeadsNotifier, LeadsListData>(
  LeadsNotifier.new,
);

/// Convenience providers. Read from the AsyncValue.
final leadsListProvider = Provider<List<Lead>>((ref) {
  return ref.watch(leadsProvider).value?.leads ?? const [];
});

final leadsLoadingProvider = Provider<bool>((ref) {
  return ref.watch(leadsProvider).isLoading;
});

final leadsErrorProvider = Provider<String?>((ref) {
  return ref.watch(leadsProvider).error?.toString();
});
