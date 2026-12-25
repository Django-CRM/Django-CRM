import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';

import '../../config/api_config.dart';
import '../../core/theme/theme.dart';
import '../../data/api/schema.g.dart' as api;
import '../../data/models/org_settings.dart';
import '../../providers/auth_provider.dart';
import '../../providers/org_apps_provider.dart';
import '../../providers/settings_provider.dart';
import '../../routes/app_router.dart';
import '../../services/api_service.dart';
import '../../widgets/common/confirm_sign_out.dart';
import '../../widgets/forms/unsaved_changes.dart';

/// Creating an organization from the phone.
///
/// Until now this only existed on the web, while the org picker's empty state
/// told people to "create a new organization" and gave them no way to. A user
/// who signed in here before anyone had invited them reached a screen whose
/// only working control was Sign Out.
class OrgCreateScreen extends ConsumerStatefulWidget {
  const OrgCreateScreen({super.key});

  @override
  ConsumerState<OrgCreateScreen> createState() => _OrgCreateScreenState();
}

class _OrgCreateScreenState extends ConsumerState<OrgCreateScreen> {
  final _formKey = GlobalKey<FormState>();
  final _nameController = TextEditingController();

  /// `{name, offsetMinutes}` from `/api/org/timezones/`. Fetched rather than
  /// built on the device: the server validates against its own tz database, and
  /// a name this app invented could be rejected or, worse, stored as a
  /// different spelling of the same zone.
  List<_Zone> _zones = const [];
  String _timezone = 'UTC';

  /// The chosen app id (a pack id); empty is "Not listed".
  String _vertical = '';
  bool _loadingZones = true;
  bool _submitting = false;

  /// Read once: creating the first org must not change the screen under it.
  late final bool _firstOrg =
      ref.read(authProvider).organizations?.isEmpty ?? false;

  @override
  void initState() {
    super.initState();
    _loadZones();
  }

  @override
  void dispose() {
    _nameController.dispose();
    super.dispose();
  }

  Future<void> _loadZones() async {
    final response = await ApiService().get(ApiConfig.timezones);
    if (!mounted) return;

    final body = response.data;
    final zones = response.success && body != null
        ? [
            for (final zone
                in api.TimezoneListResponse.fromJson(body).timezones ??
                    const <api.TimezoneOption>[])
              _Zone.fromJson(zone.json),
          ]
        : const <_Zone>[];

    setState(() {
      _zones = zones;
      _timezone = _bestGuess(zones);
      _loadingZones = false;
    });
  }

  /// The device cannot name its own IANA zone without a platform package, but
  /// it always knows its current offset from UTC, and that narrows 490 choices
  /// to a handful. The first match is a guess, clearly editable, and far better
  /// than starting an Indian user at Africa/Abidjan.
  String _bestGuess(List<_Zone> zones) {
    if (zones.isEmpty) return 'UTC';
    final deviceOffset = DateTime.now().timeZoneOffset.inMinutes;
    for (final zone in zones) {
      if (zone.offsetMinutes == deviceOffset) return zone.name;
    }
    return zones.any((z) => z.name == 'UTC') ? 'UTC' : zones.first.name;
  }

  Future<void> _submit() async {
    if (_submitting) return;
    if (!(_formKey.currentState?.validate() ?? false)) return;

    setState(() => _submitting = true);
    final failure = await ref
        .read(authProvider.notifier)
        .createOrganization(_nameController.text.trim(), timezone: _timezone);

    if (!mounted) return;
    if (failure != null) {
      setState(() => _submitting = false);
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(failure), backgroundColor: AppColors.danger600),
      );
      return;
    }

    // The org already exists and is selected, so an app that will not
    // install must not undo it, as on the web. Unlike the web, say so: the
    // Apps settings can install it again.
    String? installFailure;
    if (_vertical.isNotEmpty) {
      installFailure = await ref
          .read(orgAppsProvider.notifier)
          .installAtSignup(_vertical);
    }

    if (!mounted) return;
    setState(() => _submitting = false);
    if (installFailure != null) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(
            'Your organization is ready, but the industry setup did not '
            'install ($installFailure). You can install it from Apps in '
            'Organization settings.',
          ),
        ),
      );
    }
    // A new workspace is empty, so the first thing offered is bringing in
    // the people from a spreadsheet, with a skip to the dashboard. The web's
    // org/new goes to /welcome the same way.
    context.go(AppRoutes.importWelcome);
  }

  /// The timezone is a guess the screen made, not something the user typed,
  /// so only a name counts as work worth keeping.
  bool get _hasUnsavedChanges => _nameController.text.trim().isNotEmpty;

  @override
  Widget build(BuildContext context) {
    // A list that fails to load hides the question, as the web does.
    final packs = ref.watch(orgPacksProvider).value ?? const <VerticalPack>[];
    final business = packs.where((pack) => pack.id == _vertical).firstOrNull;
    return UnsavedChangesGuard(
      hasUnsavedChanges: () => _hasUnsavedChanges,
      isSaving: _submitting,
      child: Scaffold(
        backgroundColor: AppColors.surfaceDim,
        appBar: AppBar(
          title: const Text('New Organization'),
          backgroundColor: Colors.white,
          foregroundColor: Colors.black,
          elevation: 0,
          actions: [
            // Nothing to go back to, so this screen carries the way out.
            if (_firstOrg)
              IconButton(
                icon: const Icon(LucideIcons.logOut),
                onPressed: _submitting
                    ? null
                    : () => confirmSignOut(context, ref),
                tooltip: 'Sign Out',
              ),
          ],
        ),
        body: SafeArea(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(16),
            child: Form(
              key: _formKey,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    _firstOrg
                        ? 'It holds your contacts, leads and deals. If your '
                              'team already uses BottleCRM, ask an '
                              'administrator to invite you instead.'
                        : 'It holds your contacts, leads and deals.',
                    style: TextStyle(
                      fontSize: 14,
                      color: AppColors.textSecondary,
                    ),
                  ),
                  const SizedBox(height: 16),
                  TextFormField(
                    controller: _nameController,
                    autofocus: true,
                    textCapitalization: TextCapitalization.words,
                    enabled: !_submitting,
                    maxLength: 100,
                    decoration: const InputDecoration(
                      labelText: 'Organization name',
                      hintText: 'e.g. Acme Inc.',
                      helperText:
                          'Your business name, or your own name if you work '
                          'alone.',
                      helperMaxLines: 2,
                      counterText: '',
                      border: OutlineInputBorder(),
                    ),
                    validator: (value) {
                      if ((value?.trim() ?? '').isEmpty) {
                        return 'Give the organization a name';
                      }
                      return null;
                    },
                  ),
                  const SizedBox(height: 20),
                  if (_loadingZones)
                    const Padding(
                      padding: EdgeInsets.symmetric(vertical: 8),
                      child: LinearProgressIndicator(),
                    )
                  else
                    DropdownButtonFormField<String>(
                      initialValue: _timezone,
                      isExpanded: true,
                      decoration: const InputDecoration(
                        labelText: 'Time zone',
                        border: OutlineInputBorder(),
                      ),
                      items: _zones
                          .map(
                            (zone) => DropdownMenuItem(
                              value: zone.name,
                              child: Text(
                                zone.label,
                                overflow: TextOverflow.ellipsis,
                              ),
                            ),
                          )
                          .toList(),
                      onChanged: _submitting
                          ? null
                          : (value) {
                              if (value != null) {
                                setState(() => _timezone = value);
                              }
                            },
                    ),
                  if (packs.isNotEmpty) ...[
                    const SizedBox(height: 20),
                    DropdownButtonFormField<String>(
                      initialValue: _vertical,
                      isExpanded: true,
                      decoration: InputDecoration(
                        labelText: 'Kind of business (optional)',
                        border: const OutlineInputBorder(),
                        helperText: business == null
                            ? 'Choose one to start with its pipeline, tags '
                                  'and sample records. You can change this '
                                  'later in Settings.'
                            : '${business.description} Adds a starter '
                                      'pipeline, tags, fields and sample '
                                      'records. You can change this later in '
                                      'Settings.'
                                  .trim(),
                        helperMaxLines: 6,
                      ),
                      items: [
                        const DropdownMenuItem(
                          value: '',
                          child: Text('Not listed'),
                        ),
                        for (final pack in packs)
                          DropdownMenuItem(
                            value: pack.id,
                            child: Text(
                              pack.name,
                              overflow: TextOverflow.ellipsis,
                            ),
                          ),
                      ],
                      onChanged: _submitting
                          ? null
                          : (value) => setState(() => _vertical = value ?? ''),
                    ),
                  ],
                  const SizedBox(height: 24),
                  SizedBox(
                    width: double.infinity,
                    child: FilledButton(
                      onPressed: _submitting ? null : _submit,
                      child: _submitting
                          ? const SizedBox(
                              height: 18,
                              width: 18,
                              child: CircularProgressIndicator(strokeWidth: 2),
                            )
                          : const Text('Create organization'),
                    ),
                  ),
                  if (_firstOrg) ...[
                    const SizedBox(height: 8),
                    Center(
                      child: TextButton(
                        onPressed: _submitting
                            ? null
                            : () => context.push(AppRoutes.accountDelete),
                        child: const Text('Delete account'),
                      ),
                    ),
                  ],
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class _Zone {
  const _Zone({required this.name, required this.offsetMinutes});

  final String name;
  final int offsetMinutes;

  /// Reads a `TimezoneOption`.
  factory _Zone.fromJson(Map<String, dynamic> json) {
    final w = api.TimezoneOption.fromJson(json);
    return _Zone(name: w.name ?? 'UTC', offsetMinutes: w.offsetMinutes ?? 0);
  }

  /// "Asia/Kolkata (UTC+05:30)". The offset is what makes a 490-entry list
  /// readable; the name alone tells most people very little.
  String get label {
    final pretty = name.replaceAll('_', ' ');
    if (offsetMinutes == 0) return '$pretty (UTC)';
    final sign = offsetMinutes < 0 ? '-' : '+';
    final abs = offsetMinutes.abs();
    final hh = (abs ~/ 60).toString().padLeft(2, '0');
    final mm = (abs % 60).toString().padLeft(2, '0');
    return '$pretty (UTC$sign$hh:$mm)';
  }
}
