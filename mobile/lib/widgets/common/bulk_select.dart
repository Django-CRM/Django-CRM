import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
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

/// Selecting rows on the leads, contacts, accounts, deals and tasks lists and
/// changing them in one request. Same actions, order and wording as the web's
/// `recordActions` and `bulkSummaryText` in `frontend/src/lib/v2/bulk.ts`.
/// Tickets have their own endpoints and actions, so their screen has its own.
mixin BulkSelect<W extends ConsumerStatefulWidget> on ConsumerState<W> {
  bool bulkSelecting = false;
  final Set<String> _picked = {};

  /// The module's list URL, trailing slash included.
  String get bulkEndpoint;

  /// Singular and lower case, as in `lead`.
  String get bulkNoun;

  /// The rows on screen. Only these are ever sent, so a row a filter has
  /// taken away is never changed unseen.
  Iterable<String> get bulkLoadedIds;

  BulkMove? get bulkMove => null;

  Future<void> bulkRefresh();

  List<String> get bulkSelected =>
      bulkLoadedIds.where(_picked.contains).toList();

  void toggleBulk(String id) => setState(() {
    if (!_picked.remove(id)) _picked.add(id);
  });

  void clearBulk() => setState(() {
    bulkSelecting = false;
    _picked.clear();
  });

  Widget bulkSelectButton() => IconButton(
    tooltip: 'Select ${bulkNoun}s',
    icon: const Icon(LucideIcons.checkSquare),
    onPressed: () => setState(() => bulkSelecting = true),
  );

  /// The app bar's only action while selecting.
  Widget bulkCancelButton() => IconButton(
    tooltip: 'Cancel selection',
    icon: const Icon(LucideIcons.x),
    onPressed: clearBulk,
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
    final count = bulkSelected.length;
    if (!bulkSelecting || count == 0) return null;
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
          child: Row(
            children: [
              Expanded(
                child: Text('$count selected', style: AppTypography.label),
              ),
              TextButton(
                style: TextButton.styleFrom(
                  minimumSize: AppLayout.buttonMinSizeInRow,
                ),
                onPressed: () => setState(_picked.clear),
                child: const Text('Clear'),
              ),
              const SizedBox(width: 4),
              FilledButton(
                style: FilledButton.styleFrom(
                  minimumSize: AppLayout.buttonMinSizeInRow,
                ),
                onPressed: openBulkActions,
                child: const Text('Actions'),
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
  Future<List<T>?> _options<T>(Future<List<T>> future, String what) async {
    final items = await future.catchError((_) => <T>[]);
    if (!mounted) return null;
    if (items.isNotEmpty) return items;
    _say('There are no $what to choose from.');
    return null;
  }

  Future<void> _pickPeople() async {
    final people = await _options<UserLookup>(
      ref.read(usersLookupProvider.future),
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
      ref.read(teamsLookupProvider.future),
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
      ref.read(tagsLookupProvider.future),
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
    final what = '${ids.length} $bulkNoun${ids.length == 1 ? '' : 's'}';
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text('Delete $what?'),
        content: const Text('This cannot be undone.'),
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
    await _send('delete', {'ids': ids});
  }

  Future<void> _update(Map<String, dynamic> fields) async {
    final ids = bulkSelected;
    if (ids.isEmpty) return;
    await _send('update', {'ids': ids, 'fields': fields});
  }

  Future<void> _send(String verb, Map<String, dynamic> body) async {
    final response = await ApiService().post(
      '${bulkEndpoint}bulk/$verb/',
      body,
    );
    if (!mounted) return;
    if (!response.success) {
      // The selection stays, so the same rows can be tried again.
      _say(response.message ?? 'Could not $verb these ${bulkNoun}s.');
      return;
    }
    final data = response.data ?? const <String, dynamic>{};
    final results = verb == 'delete'
        ? api.BulkDeleteResult.fromJson(data).results
        : api.BulkUpdateResult.fromJson(data).results;
    _say(bulkSummary(results ?? const [], verb: verb));
    clearBulk();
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
