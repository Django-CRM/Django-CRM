import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:intl/intl.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';

import '../../core/theme/theme.dart';
import '../../data/api/schema.g.dart' show LeadCreateResponse;
import '../../data/models/first_person.dart';
import '../../providers/contacts_provider.dart';
import '../../providers/csv_import_provider.dart';
import '../../providers/dashboard_provider.dart';
import '../../providers/leads_provider.dart';
import '../../providers/org_modules_provider.dart';
import '../../providers/profile_provider.dart';
import '../../providers/tasks_provider.dart';
import '../../routes/app_router.dart';
import '../../services/org_date.dart';
import '../../widgets/forms/csv_import_sheet.dart';

/// The first screen after creating a workspace, and where the dashboard's
/// card sends a workspace that is still empty: add one person and choose when
/// to follow up, import a spreadsheet, or skip. The web's `/welcome`
/// (`frontend/src/routes/(app)/welcome/+page.svelte`), in the same words.
///
/// Who may import is the server's call: a member without import rights who
/// reaches this screen gets the import views' 403, worded as on the web.
class ImportWelcomeScreen extends ConsumerStatefulWidget {
  const ImportWelcomeScreen({super.key, this.pickFile, this.saveFile});

  /// Stand-ins for the platform pickers, for tests only.
  final Future<PlatformFile?> Function()? pickFile;
  final Future<String?> Function(String fileName, List<int> bytes)? saveFile;

  @override
  ConsumerState<ImportWelcomeScreen> createState() =>
      _ImportWelcomeScreenState();
}

class _ImportWelcomeScreenState extends ConsumerState<ImportWelcomeScreen> {
  /// Where the records will land. The sheet's "Import as leads instead"
  /// moves a contacts import here, as the web page's `onUseLeads` does.
  CsvImportTarget _chosen = CsvImportTarget.contacts;

  final _first = TextEditingController();
  final _last = TextEditingController();
  final _phone = TextEditingController();
  final _email = TextEditingController();

  bool _busy = false;
  String? _error;
  ({String id, String name, bool isLead})? _saved;
  DateTime? _due;

  @override
  void dispose() {
    for (final c in [_first, _last, _phone, _email]) {
      c.dispose();
    }
    super.dispose();
  }

  /// Null leaves the record unassigned; its creator can still open it.
  Future<String?> _myId() async {
    try {
      final id = (await ref.read(profileProvider.future)).id;
      return id.isEmpty ? null : id;
    } catch (_) {
      return null;
    }
  }

  Future<void> _add() async {
    if (_busy) return;
    final asLead = _chosen == CsvImportTarget.leads;
    final person = FirstPerson(
      firstName: _first.text,
      lastName: _last.text,
      phone: _phone.text,
      email: _email.text,
    );
    final problem = person.problem(asLead: asLead);
    if (problem != null) {
      setState(() => _error = problem);
      return;
    }
    setState(() {
      _busy = true;
      _error = null;
    });
    final payload = person.toPayload(ownerId: await _myId());
    if (!mounted) return;
    final String? id;
    final String? error;
    if (asLead) {
      final reply = await ref.read(leadsProvider.notifier).createLead(payload);
      id = LeadCreateResponse.fromJson(reply.data ?? {}).id;
      error = reply.success ? null : reply.message ?? _notSaved;
    } else {
      final reply = await ref
          .read(contactsProvider.notifier)
          .createContact(payload);
      id = reply.id;
      error = reply.error;
    }
    if (!mounted) return;
    setState(() {
      _busy = false;
      if (error != null || id == null) {
        _error = error ?? _notSaved;
      } else {
        _saved = (id: id, name: person.name, isLead: asLead);
      }
    });
    if (error == null) ref.invalidate(dashboardProvider);
  }

  static const _notSaved = 'Could not save this person.';

  Future<void> _followUp(DateTime due) async {
    final person = _saved;
    if (_busy || person == null) return;
    setState(() {
      _busy = true;
      _error = null;
    });
    final ownerId = await _myId();
    if (!mounted) return;
    final reply = await ref
        .read(tasksProvider.notifier)
        .createTask(
          followUpPayload(
            name: person.name,
            personId: person.id,
            isLead: person.isLead,
            due: due,
            ownerId: ownerId,
          ),
        );
    if (!mounted) return;
    setState(() {
      _busy = false;
      if (reply.success) {
        _due = due;
      } else {
        _error = reply.message ?? 'Could not save the follow-up.';
      }
    });
    if (reply.success) ref.invalidate(dashboardProvider);
  }

  void _addAnother() {
    for (final c in [_first, _last, _phone, _email]) {
      c.clear();
    }
    setState(() {
      _saved = null;
      _due = null;
      _error = null;
    });
  }

  Future<void> _import({required bool leadsOn}) {
    return showCsvImportSheet(
      context,
      _chosen,
      onImported: _imported,
      onUseLeads: leadsOn
          ? () => setState(() => _chosen = CsvImportTarget.leads)
          : null,
      pickFile: widget.pickFile,
      saveFile: widget.saveFile,
    );
  }

  /// On to the list the records went into. Both it and the dashboard, whose
  /// card is what offered this, may hold what they fetched before the import.
  void _imported() {
    final router = GoRouter.of(context);
    ref.invalidate(dashboardProvider);
    if (_chosen == CsvImportTarget.leads) {
      ref.invalidate(leadsProvider);
      router.go(AppRoutes.leads);
      return;
    }
    ref.invalidate(contactsProvider);
    // Contacts sits outside the tab bar, so the dashboard goes under it and
    // back lands there rather than closing the app.
    router.go(AppRoutes.dashboard);
    router.push(AppRoutes.contacts);
  }

  @override
  Widget build(BuildContext context) {
    final leadsOn = ref.watch(moduleOnProvider('leads'));
    return Scaffold(
      backgroundColor: AppColors.surfaceDim,
      appBar: AppBar(backgroundColor: AppColors.surface, elevation: 0),
      body: SafeArea(
        top: false,
        child: SingleChildScrollView(
          padding: const EdgeInsets.fromLTRB(16, 16, 16, 24),
          child: Center(
            child: ConstrainedBox(
              // A phone uses its whole width; a tablet keeps a readable
              // column, as the web page does at 720px.
              constraints: const BoxConstraints(maxWidth: 560),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  if (_saved case final person?)
                    ..._savedStep(person)
                  else
                    ..._addStep(leadsOn: leadsOn),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }

  List<Widget> _addStep({required bool leadsOn}) => [
    Text('Add your first person', style: AppTypography.h2),
    const SizedBox(height: 4),
    _muted(
      'Start with someone you spoke to this week, or bring in a '
      'spreadsheet.',
    ),
    const SizedBox(height: 20),
    _Choice(
      icon: LucideIcons.users,
      title: 'Customers and people you work with',
      line: 'Saved as contacts.',
      selected: _chosen == CsvImportTarget.contacts,
      onTap: () => setState(() => _chosen = CsvImportTarget.contacts),
    ),
    if (leadsOn) ...[
      const SizedBox(height: 10),
      _Choice(
        icon: LucideIcons.target,
        title: "People you're trying to sell to",
        line: 'Saved as leads to follow up.',
        selected: _chosen == CsvImportTarget.leads,
        onTap: () => setState(() => _chosen = CsvImportTarget.leads),
      ),
    ],
    const SizedBox(height: 16),
    _field(_first, 'First name', caps: TextCapitalization.words),
    _field(_last, 'Last name', caps: TextCapitalization.words),
    _field(_phone, 'Phone (optional)', type: TextInputType.phone),
    _field(_email, 'Email (optional)', type: TextInputType.emailAddress),
    if (_error case final error?) _problem(error),
    FilledButton(
      style: _tall,
      onPressed: _busy ? null : _add,
      child: const Text('Add person'),
    ),
    TextButton(
      style: _tall,
      onPressed: () => context.push(
        _chosen == CsvImportTarget.leads
            ? AppRoutes.leadCreate
            : AppRoutes.contactCreate,
      ),
      child: const Text('Use the full form'),
    ),
    const SizedBox(height: 16),
    Text('Or bring everyone in from a spreadsheet', style: AppTypography.label),
    const SizedBox(height: 10),
    OutlinedButton(
      style: _tall,
      onPressed: () => _import(leadsOn: leadsOn),
      child: const Text('Import a spreadsheet'),
    ),
    const SizedBox(height: 8),
    TextButton(
      style: _tall,
      onPressed: () => context.go(AppRoutes.dashboard),
      child: const Text('Skip for now'),
    ),
  ];

  List<Widget> _savedStep(({String id, String name, bool isLead}) person) {
    final due = _due;
    if (due != null || !ref.watch(moduleOnProvider('tasks'))) {
      return [
        Text(
          due != null ? 'Follow-up set' : '${person.name} is saved',
          style: AppTypography.h2,
        ),
        const SizedBox(height: 4),
        _muted(
          due != null
              ? '“Follow up with ${person.name}” will be on your dashboard on '
                    '${DateFormat('d MMMM yyyy').format(due)}.'
              : 'Add a few more people, or have a look around.',
        ),
        const SizedBox(height: 20),
        FilledButton(
          style: _tall,
          onPressed: () => context.go(AppRoutes.dashboard),
          child: const Text('Go to dashboard'),
        ),
        const SizedBox(height: 8),
        OutlinedButton(
          style: _tall,
          onPressed: _addAnother,
          child: const Text('Add another person'),
        ),
      ];
    }
    return [
      Text(
        '${person.name} is saved. When will you follow up?',
        style: AppTypography.h2,
      ),
      const SizedBox(height: 4),
      _muted('We’ll put it on your dashboard for that day.'),
      const SizedBox(height: 20),
      if (_error case final error?) _problem(error),
      for (final choice in followUpChoices(orgToday())) ...[
        OutlinedButton(
          style: _tall,
          onPressed: _busy ? null : () => _followUp(choice.date),
          child: Text(choice.label),
        ),
        const SizedBox(height: 8),
      ],
      TextButton(
        style: _tall,
        onPressed: _busy ? null : _addAnother,
        child: const Text('No follow-up, add another person'),
      ),
      TextButton(
        style: _tall,
        onPressed: () => context.go(AppRoutes.dashboard),
        child: const Text('Skip for now'),
      ),
    ];
  }

  static final _tall = ButtonStyle(
    minimumSize: WidgetStateProperty.all(
      const Size.fromHeight(AppLayout.buttonHeightLarge),
    ),
  );

  Widget _muted(String text) => Text(
    text,
    style: AppTypography.body.copyWith(color: AppColors.textSecondary),
  );

  Widget _problem(String text) => Padding(
    padding: const EdgeInsets.only(bottom: 12),
    child: Semantics(
      liveRegion: true,
      child: Text(
        text,
        style: AppTypography.bodySmall.copyWith(color: AppColors.danger600),
      ),
    ),
  );

  Widget _field(
    TextEditingController controller,
    String label, {
    TextInputType? type,
    TextCapitalization caps = TextCapitalization.none,
  }) => Padding(
    padding: const EdgeInsets.only(bottom: 12),
    child: TextField(
      controller: controller,
      enabled: !_busy,
      keyboardType: type,
      textCapitalization: caps,
      decoration: InputDecoration(
        labelText: label,
        border: const OutlineInputBorder(),
      ),
    ),
  );
}

/// One answer to who is being added, by hand or from a spreadsheet.
class _Choice extends StatelessWidget {
  const _Choice({
    required this.icon,
    required this.title,
    required this.line,
    required this.selected,
    required this.onTap,
  });

  final IconData icon;
  final String title;
  final String line;
  final bool selected;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return Semantics(
      selected: selected,
      button: true,
      child: Material(
        color: AppColors.surface,
        borderRadius: AppLayout.borderRadiusMd,
        child: InkWell(
          borderRadius: AppLayout.borderRadiusMd,
          onTap: onTap,
          child: Container(
            constraints: const BoxConstraints(minHeight: 64),
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
            decoration: BoxDecoration(
              border: Border.all(
                color: selected ? AppColors.textPrimary : AppColors.border,
                width: selected ? 2 : 1,
              ),
              borderRadius: AppLayout.borderRadiusMd,
            ),
            child: Row(
              children: [
                Icon(icon, size: 20, color: AppColors.textSecondary),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        title,
                        style: AppTypography.body.copyWith(
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                      const SizedBox(height: 2),
                      Text(
                        line,
                        style: AppTypography.bodySmall.copyWith(
                          color: AppColors.textSecondary,
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(width: 8),
                Icon(
                  selected ? LucideIcons.circleCheck : LucideIcons.circle,
                  size: 18,
                  color: selected
                      ? AppColors.textPrimary
                      : AppColors.textTertiary,
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
