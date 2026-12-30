import 'dart:async';
import 'dart:math';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:intl/intl.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';

import '../../core/theme/theme.dart';
import '../../data/api/schema.g.dart' as api;
import '../../data/models/lookup_models.dart';
import '../../providers/lookup_provider.dart';
import '../../services/api_service.dart';
import '../forms/multi_select_sheet.dart';

/// One choice in a bulk picker. [asksDate] is for a closing stage.
typedef BulkChoice = ({String value, String label, bool asksDate});

/// What a list can move besides owner, tags and team: a status or a stage.
typedef BulkMove = ({String field, String label, List<BulkChoice> choices});

/// The API's `MAX_BULK_IDS`. A bigger selection goes in several requests.
const bulkBatchSize = 200;

final _number = NumberFormat.decimalPattern('en_US');

/// Selecting rows on the leads, contacts, accounts, deals and tasks lists and
/// changing them together. Same actions, order and wording as the web's
/// `recordActions` and `bulkSummaryText` in `frontend/src/lib/v2/bulk.ts`.
/// Tickets have their own endpoints and actions, so their screen has its own.
mixin BulkSelect<W extends ConsumerStatefulWidget> on ConsumerState<W> {
  bool bulkSelecting = false;
  final Set<String> _picked = {};

  /// The [bulkFilters] that [pickBulkMatching] last picked every match of.
  Object? _matchedFilters;
  bool _askingForAll = false;

  /// How far a change to the selection has got, or null when none is running.
  ({String verb, int done, int total})? _run;

  /// The module's list URL, trailing slash included.
  String get bulkEndpoint;

  /// Singular and lower case, as in `lead`.
  String get bulkNoun;

  /// The rows on screen. Only these are ever sent, so a row a filter has
  /// taken away is never changed unseen. The exception is every match of the
  /// list's filters, for as long as the list still has those filters.
  Iterable<String> get bulkLoadedIds;

  /// How many records the list's filters match, on screen or not.
  int get bulkTotal;

  /// The list's filters as the API reads them.
  FutureOr<Map<String, Object>> bulkQuery();

  /// Equal to itself for as long as the list's filters stay the same.
  Object get bulkFilters;

  BulkMove? get bulkMove => null;

  Future<void> bulkRefresh();

  bool get _matched =>
      _matchedFilters != null && _matchedFilters == bulkFilters;

  bool get bulkRunning => _run != null;

  List<String> get bulkSelected => _matched
      ? _picked.toList()
      : bulkLoadedIds.where(_picked.contains).toList();

  /// "3 selected", or how far the running change has got.
  String get bulkStatus {
    final run = _run;
    if (run == null) return '${_number.format(bulkSelected.length)} selected';
    final doing = run.verb == 'delete' ? 'Deleting' : 'Updating';
    return '$doing: ${_number.format(run.done)} of ${_number.format(run.total)}';
  }

  void toggleBulk(String id) {
    if (bulkRunning) return;
    setState(() {
      if (!_matched) _matchedFilters = null;
      if (!_picked.remove(id)) _picked.add(id);
    });
  }

  /// Pick every record the list's filters match.
  Future<void> pickBulkMatching() async {
    final filters = bulkFilters;
    setState(() => _askingForAll = true);
    final query = await bulkQuery();
    final response = await ApiService().get(
      Uri.parse(
        '${bulkEndpoint}bulk/ids/',
      ).replace(queryParameters: query.isEmpty ? null : query).toString(),
    );
    if (!mounted) return;
    setState(() => _askingForAll = false);
    // Another filter, or no selecting any more: the answer is about a list
    // that is not on screen.
    if (!bulkSelecting || filters != bulkFilters) return;
    final matching = api.BulkMatchingIds.fromJson(response.data ?? const {});
    final ids = matching.ids;
    if (!response.success || ids == null) {
      _say(response.message ?? 'Could not select them all. Try again.');
      return;
    }
    setState(() {
      _picked
        ..clear()
        ..addAll(ids);
      _matchedFilters = filters;
    });
    final count = matching.count ?? ids.length;
    if (count > ids.length) {
      _say(
        'Only the newest ${_number.format(ids.length)} of '
        '${_number.format(count)} are selected, the most one change can take.',
      );
    }
  }

  void clearBulk() => setState(() {
    bulkSelecting = false;
    _unpick();
  });

  void _unpick() {
    _picked.clear();
    _matchedFilters = null;
  }

  /// "Select all 240 leads", or null when that would add nothing.
  Widget? bulkSelectAll() {
    if (!bulkSelecting || bulkRunning || _matched) return null;
    if (bulkSelected.isEmpty || bulkTotal <= bulkSelected.length) return null;
    return TextButton(
      onPressed: _askingForAll ? null : pickBulkMatching,
      child: Text('Select all ${_number.format(bulkTotal)} ${bulkNoun}s'),
    );
  }

  Widget bulkSelectButton() => IconButton(
    tooltip: 'Select ${bulkNoun}s',
    icon: const Icon(LucideIcons.checkSquare),
    onPressed: () => setState(() => bulkSelecting = true),
  );

  /// The app bar's only action while selecting.
  Widget bulkCancelButton() => IconButton(
    tooltip: 'Cancel selection',
    icon: const Icon(LucideIcons.x),
    onPressed: bulkRunning ? null : clearBulk,
  );

  /// [child] as it is, or while selecting, one large target that picks it.
  /// The box overlays the row so its layout stays the same.
  Widget bulkRow(String id, Widget child) {
    if (!bulkSelecting) return child;
    return GestureDetector(
      behavior: HitTestBehavior.opaque,
      onTap: () => toggleBulk(id),
      child: Stack(
        children: [
          IgnorePointer(child: child),
          Positioned(
            top: 6,
            left: 6,
            child: Container(
              decoration: BoxDecoration(
                color: AppColors.surface,
                shape: BoxShape.circle,
                border: Border.all(color: AppColors.border),
              ),
              child: Checkbox(
                value: _picked.contains(id),
                onChanged: (_) => toggleBulk(id),
                materialTapTargetSize: MaterialTapTargetSize.shrinkWrap,
                visualDensity: VisualDensity.compact,
              ),
            ),
          ),
        ],
      ),
    );
  }

  /// The bottom bar, or null while nothing is picked.
  Widget? bulkBar() {
    if (!bulkSelecting || bulkSelected.isEmpty) return null;
    // Themed buttons carry an infinite minimum width, which a Row does not
    // bound. See AppLayout.buttonMinSizeInRow.
    return Container(
      decoration: BoxDecoration(
        color: AppColors.surface,
        border: Border(top: BorderSide(color: AppColors.border)),
      ),
      child: SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(16, 10, 12, 10),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              ?bulkSelectAll(),
              Row(
                children: [
                  Expanded(child: Text(bulkStatus, style: AppTypography.label)),
                  TextButton(
                    style: TextButton.styleFrom(
                      minimumSize: AppLayout.buttonMinSizeInRow,
                    ),
                    onPressed: bulkRunning ? null : () => setState(_unpick),
                    child: const Text('Clear'),
                  ),
                  const SizedBox(width: 4),
                  FilledButton(
                    style: FilledButton.styleFrom(
                      minimumSize: AppLayout.buttonMinSizeInRow,
                    ),
                    onPressed: bulkRunning ? null : openBulkActions,
                    child: const Text('Actions'),
                  ),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }

  Future<void> openBulkActions() async {
    final move = bulkMove;
    final action = await _pickOne('Actions', [
      ('assigned_to', 'Reassign'),
      if (move != null) ('move', move.label),
      ('add_tags', 'Add tags'),
      ('remove_tags', 'Remove tags'),
      ('add_teams', 'Add to a team'),
      ('delete', 'Delete'),
    ]);
    if (!mounted) return;
    switch (action) {
      case 'assigned_to':
        await _pickPeople();
      case 'move':
        await moveBulk();
      case 'add_tags' || 'remove_tags':
        await _pickTags(action!);
      case 'add_teams':
        await _pickTeam();
      case 'delete':
        await deleteBulk();
    }
  }

  Future<String?> _pickOne(String title, List<(String, String)> rows) {
    return showModalBottomSheet<String>(
      context: context,
      backgroundColor: AppColors.surface,
      isScrollControlled: true,
      useSafeArea: true,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (context) => SafeArea(
        child: ConstrainedBox(
          constraints: BoxConstraints(
            maxHeight: MediaQuery.sizeOf(context).height * 0.8,
          ),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Padding(
                padding: const EdgeInsets.fromLTRB(16, 16, 16, 8),
                child: Text(title, style: AppTypography.label),
              ),
              Flexible(
                child: ListView(
                  shrinkWrap: true,
                  children: [
                    for (final (value, label) in rows)
                      ListTile(
                        title: Text(
                          label,
                          style: AppTypography.body.copyWith(
                            color: value == 'delete'
                                ? AppColors.danger600
                                : AppColors.textPrimary,
                          ),
                        ),
                        onTap: () => Navigator.pop(context, value),
                      ),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  /// A picker's options, or null after saying why there are none.
  Future<List<T>?> _options<T>(Future<List<T>?> load, String what) async {
    final items = await load;
    if (!mounted) return null;
    if (items != null && items.isNotEmpty) return items;
    _say(
      items == null
          ? 'Could not load the $what. Try again.'
          : 'There are no $what to choose from.',
    );
    return null;
  }

  Future<void> _pickPeople() async {
    final people = await _options<UserLookup>(
      loadLookup(ref, usersLookupProvider),
      'people',
    );
    if (people == null) return;
    final id = await _pickOne('Reassign to', [
      for (final person in people) (person.id, person.displayName),
    ]);
    if (id == null) return;
    await _update({
      'assigned_to': [id],
    });
  }

  Future<void> _pickTeam() async {
    final teams = await _options<TeamLookup>(
      loadLookup(ref, teamsLookupProvider),
      'teams',
    );
    if (teams == null) return;
    final id = await _pickOne('Add to a team', [
      for (final team in teams) (team.id, team.name),
    ]);
    if (id == null) return;
    await _update({
      'add_teams': [id],
    });
  }

  Future<void> _pickTags(String field) async {
    final tags = await _options<TagLookup>(
      loadLookup(ref, tagsLookupProvider),
      'tags',
    );
    if (tags == null || !mounted) return;
    final picked = await MultiSelectSheet.show<TagLookup>(
      context: context,
      title: field == 'add_tags' ? 'Add tags' : 'Remove tags',
      items: tags,
      initialSelection: const [],
      labelOf: (t) => t.name,
      searchText: (t) => t.name,
    );
    if (picked == null || picked.isEmpty) return;
    await _update({field: picked.map((t) => t.id).toList()});
  }

  Future<void> moveBulk() async {
    final move = bulkMove;
    if (move == null) return;
    final value = await _pickOne(move.label, [
      for (final choice in move.choices) (choice.value, choice.label),
    ]);
    if (value == null || !mounted) return;
    final fields = <String, dynamic>{move.field: value};
    if (move.choices.firstWhere((c) => c.value == value).asksDate) {
      final when = await _pickOne('Closed on', const [
        ('keep', 'The closing date each has, or today'),
        ('pick', 'Pick a date'),
      ]);
      if (when == null || !mounted) return;
      if (when == 'pick') {
        final now = DateTime.now();
        final date = await showDatePicker(
          context: context,
          initialDate: now,
          firstDate: DateTime(2000),
          lastDate: now.add(const Duration(days: 1)),
        );
        if (date == null) return;
        fields['closed_on'] = date.toIso8601String().substring(0, 10);
      }
    }
    await _update(fields);
  }

  Future<void> deleteBulk() async {
    final ids = bulkSelected;
    if (ids.isEmpty) return;
    final what =
        '${_number.format(ids.length)} $bulkNoun${ids.length == 1 ? '' : 's'}';
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text('Delete $what?'),
        content: Text(
          'Restore ${ids.length == 1 ? 'it' : 'them'} from the recycle bin '
          'within 30 days.',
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
    await _send('delete', ids);
  }

  Future<void> _update(Map<String, dynamic> fields) async {
    final ids = bulkSelected;
    if (ids.isEmpty) return;
    await _send('update', ids, {'fields': fields});
  }

  /// One batch after another, stopping at the first that fails: those before
  /// it are saved. Leaving the screen does not stop it.
  Future<void> _send(
    String verb,
    List<String> ids, [
    Map<String, dynamic> body = const {},
  ]) async {
    void progress(int done) {
      if (!mounted) return;
      setState(() => _run = (verb: verb, done: done, total: ids.length));
    }

    final results = <api.BulkOutcome>[];
    var done = 0;
    String? failure;
    progress(0);
    while (done < ids.length && failure == null) {
      final batch = ids.sublist(done, min(done + bulkBatchSize, ids.length));
      final response = await ApiService().post('${bulkEndpoint}bulk/$verb/', {
        'ids': batch,
        ...body,
      });
      if (!response.success) {
        failure = response.message ?? 'Could not $verb these ${bulkNoun}s.';
        continue;
      }
      final data = response.data ?? const <String, dynamic>{};
      results.addAll(
        (verb == 'delete'
                ? api.BulkDeleteResult.fromJson(data).results
                : api.BulkUpdateResult.fromJson(data).results) ??
            const [],
      );
      done += batch.length;
      progress(done);
    }
    if (!mounted) return;
    setState(() => _run = null);
    if (done == 0) {
      // The selection stays, so the same rows can be tried again.
      _say(failure!);
      return;
    }
    final summary = bulkSummary(results, verb: verb);
    if (failure == null) {
      _say(summary);
      clearBulk();
    } else {
      final left = _number.format(ids.length - done);
      _say('$summary. Stopped with $left still selected: $failure');
      setState(() => _picked.removeAll(ids.take(done)));
    }
    await bulkRefresh();
  }

  void _say(String text) => ScaffoldMessenger.of(context).showSnackBar(
    SnackBar(content: Text(text), behavior: SnackBarBehavior.floating),
  );
}

const _reasons = [
  ('no_access', 'skipped (no access)'),
  ('blocked', 'kept (other records depend on them)'),
  ('invalid', 'invalid'),
];

/// One headline count, a part per kind of refusal, then the first reason the
/// server gave.
String bulkSummary(List<api.BulkOutcome> results, {required String verb}) {
  int count(String status) => results.where((r) => r.status == status).length;
  final done = '${verb}d';
  final parts = [
    '${count(done)} $done',
    for (final (status, words) in _reasons)
      if (count(status) > 0) '${count(status)} $words',
  ];
  Object? reason = results.where((r) => r.detail != null).firstOrNull?.detail;
  while (reason is Map && reason.isNotEmpty ||
      reason is List && reason.isNotEmpty) {
    reason = reason is Map ? reason.values.first : (reason as List).first;
  }
  return reason is String ? '${parts.join(' · ')}. $reason' : parts.join(' · ');
}
