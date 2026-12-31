import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';

import '../../core/theme/theme.dart';
import '../../providers/auth_provider.dart';
import '../../providers/automation_provider.dart';
import '../../providers/custom_objects_provider.dart';
import '../../providers/org_apps_provider.dart';
import '../../providers/org_modules_provider.dart';
import '../../routes/app_router.dart';
import '../../widgets/common/common.dart';

/// The launcher for the org settings cluster, mirroring `/settings` on the web.
///
/// **Not admin-gated, on purpose.** The reads underneath it are open to any
/// member: `CustomFieldDefinitionListCreateView.get` carries only
/// `IsAuthenticated, HasOrgContext`, and the admin check sits on POST, PUT and
/// DELETE. The web's sidebar says the same in as many words ("the hub is
/// readable by any member"). Gating the read here would hide from a member the
/// definitions that shape the forms they fill in every day, and would be this
/// app disagreeing with the API about who may look.
///
/// Each page hides its own write controls from a non-admin, which is UX rather
/// than a guard: the server answers 403 either way.
///
/// Every settings page the web has is here. Two of the reads underneath are
/// admin-only server-side and say so on arrival rather than here: the reopen
/// policy and the org-wide token list.
class SettingsHubScreen extends StatelessWidget {
  const SettingsHubScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppColors.surfaceDim,
      appBar: AppBar(
        title: const Text('Organization settings'),
        backgroundColor: AppColors.surface,
        elevation: 0,
        scrolledUnderElevation: 1,
      ),
      body: SingleChildScrollView(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const _SectionHeader('Records'),
            MenuRow(
              icon: LucideIcons.listPlus,
              label: 'Custom fields',
              description: 'Extra fields on leads, deals, tickets and the rest',
              onTap: () => context.push(AppRoutes.settingsCustomFields),
            ),
            Consumer(
              builder: (context, ref, _) {
                final answer = shownCustomObjects(
                  ref.watch(customObjectsProvider),
                );
                final show =
                    answer != null &&
                    answer.offered &&
                    (ref.watch(isOrgAdminProvider) ||
                        answer.objects.isNotEmpty);
                if (!show) return const SizedBox.shrink();
                return MenuRow(
                  icon: LucideIcons.boxes,
                  label: 'Objects',
                  description: 'Your own record types, with their fields',
                  onTap: () => context.push(AppRoutes.settingsObjects),
                );
              },
            ),
            MenuRow(
              icon: LucideIcons.mail,
              label: 'Email templates',
              description: 'Emails you send often, filled in for each person',
              onTap: () => context.push(AppRoutes.settingsEmailTemplates),
            ),
            MenuRow(
              icon: LucideIcons.tags,
              label: 'Tags',
              description: 'The labels shared across every record type',
              onTap: () => context.push(AppRoutes.settingsTags),
            ),
            _ModuleGate(
              module: 'leads',
              child: MenuRow(
                icon: LucideIcons.squareKanban,
                label: 'Lead pipelines',
                description: 'The stages leads move through on the board',
                onTap: () => context.push(AppRoutes.settingsLeadPipelines),
              ),
            ),
            _ModuleGate(
              module: 'leads',
              child: Consumer(
                builder: (context, ref, _) => ref.watch(isOrgAdminProvider)
                    ? MenuRow(
                        icon: LucideIcons.trendingUp,
                        label: 'Lead scoring',
                        description: 'Points that put the best leads first',
                        onTap: () =>
                            context.push(AppRoutes.settingsScoringRules),
                      )
                    : const SizedBox.shrink(),
              ),
            ),
            // Not gated on Leads: deals pick from the same list.
            MenuRow(
              icon: LucideIcons.compass,
              label: 'Lead sources',
              description: 'Where leads come from, as the pickers list it',
              onTap: () => context.push(AppRoutes.settingsLeadSources),
            ),
            _ModuleGate(
              module: 'deals',
              child: MenuRow(
                icon: LucideIcons.chartNoAxesColumn,
                label: 'Deal pipelines',
                description:
                    'The stages deals move through, and when they stall',
                onTap: () => context.push(AppRoutes.settingsDealPipelines),
              ),
            ),
            Consumer(
              builder: (context, ref, _) => ref.watch(productsOnProvider)
                  ? MenuRow(
                      icon: LucideIcons.package,
                      label: 'Products',
                      description:
                          'The products and prices invoices and estimates use',
                      onTap: () => context.push(AppRoutes.products),
                    )
                  : const SizedBox.shrink(),
            ),
            _ModuleGate(
              module: 'invoices',
              child: MenuRow(
                icon: LucideIcons.shieldCheck,
                label: 'Estimate approvals',
                description:
                    'Which estimates someone else checks before they are sent',
                onTap: () => context.push(AppRoutes.settingsEstimateApprovals),
              ),
            ),
            _ModuleGate(
              module: 'tickets',
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const _SectionHeader('Tickets'),
                  MenuRow(
                    icon: LucideIcons.gitBranch,
                    label: 'Routing',
                    description: 'Who a new ticket is assigned to',
                    onTap: () => context.push(AppRoutes.settingsRouting),
                  ),
                  MenuRow(
                    icon: LucideIcons.bellOff,
                    label: 'Escalation',
                    description:
                        'What happens when a ticket misses its SLA target',
                    onTap: () => context.push(AppRoutes.settingsEscalation),
                  ),
                  MenuRow(
                    icon: LucideIcons.clock,
                    label: 'Business hours',
                    description:
                        'The week every response target is measured against',
                    onTap: () => context.push(AppRoutes.settingsBusinessHours),
                  ),
                  MenuRow(
                    icon: LucideIcons.rotateCcw,
                    label: 'Reopen policy',
                    description: 'Whether a reply brings a closed ticket back',
                    onTap: () => context.push(AppRoutes.settingsReopen),
                  ),
                  MenuRow(
                    icon: LucideIcons.messageSquareQuote,
                    label: 'Saved replies',
                    description: 'Canned answers to insert into a ticket reply',
                    onTap: () => context.push(AppRoutes.settingsMacros),
                  ),
                  MenuRow(
                    icon: LucideIcons.mail,
                    label: 'Inbound email',
                    description: 'The addresses that turn mail into tickets',
                    onTap: () => context.push(AppRoutes.settingsInboundEmail),
                  ),
                  MenuRow(
                    icon: LucideIcons.circleCheckBig,
                    label: 'Approval rules',
                    description:
                        'What gates a ticket close, and who can clear it',
                    onTap: () =>
                        context.push(AppRoutes.settingsTicketApprovals),
                  ),
                ],
              ),
            ),
            const _SectionHeader('Organization'),
            MenuRow(
              icon: LucideIcons.building2,
              label: 'Organization',
              description: 'Company details printed on documents, and defaults',
              onTap: () => context.push(AppRoutes.settingsOrganization),
            ),
            // Named for what the server offers: an API without industry apps
            // (a 404) still has the modules page under its old name.
            Consumer(
              builder: (context, ref, _) {
                if (!ref.watch(isOrgAdminProvider)) {
                  return const SizedBox.shrink();
                }
                final apps = ref.watch(shownAppsProvider) != null;
                if (!apps && ref.watch(shownModulesProvider) == null) {
                  return const SizedBox.shrink();
                }
                return MenuRow(
                  icon: LucideIcons.layoutGrid,
                  label: apps ? 'Apps' : 'Modules',
                  description: apps
                      ? 'Industry apps, and the parts of BottleCRM this '
                            'organization uses'
                      : 'Switch off the parts of BottleCRM this '
                            'organization does not use',
                  onTap: () => context.push(AppRoutes.settingsApps),
                );
              },
            ),
            MenuRow(
              icon: LucideIcons.keyRound,
              label: 'API tokens',
              description: 'Programmatic access, and what to revoke',
              onTap: () => context.push(AppRoutes.settingsApiTokens),
            ),
            // Admins only, as on the web: every webhooks route answers a
            // member 403, reads included. The role is a display hint; the API
            // is the gate.
            Consumer(
              builder: (context, ref, _) => ref.watch(isOrgAdminProvider)
                  ? MenuRow(
                      icon: LucideIcons.webhook,
                      label: 'Webhooks',
                      description:
                          'Send record changes to Zapier, n8n, Slack or '
                          'your own code',
                      onTap: () => context.push(AppRoutes.settingsWebhooks),
                    )
                  : const SizedBox.shrink(),
            ),
            Consumer(
              builder: (context, ref, _) {
                // Members never ask: the rules answer them 403.
                if (!ref.watch(isOrgAdminProvider) ||
                    automationNotOffered(ref.watch(automationRulesProvider))) {
                  return const SizedBox.shrink();
                }
                return MenuRow(
                  icon: LucideIcons.zap,
                  label: 'Automation',
                  description:
                      'Rules that act when a record is created or changes',
                  onTap: () => context.push(AppRoutes.settingsAutomation),
                );
              },
            ),
            Consumer(
              builder: (context, ref, _) => ref.watch(isOrgAdminProvider)
                  ? MenuRow(
                      icon: LucideIcons.shieldCheck,
                      label: 'Validation rules',
                      description: 'Stop a save until the record is right',
                      onTap: () =>
                          context.push(AppRoutes.settingsValidationRules),
                    )
                  : const SizedBox.shrink(),
            ),
            // Admins only, as on the web: the audit log answers a member 403.
            Consumer(
              builder: (context, ref, _) => ref.watch(isOrgAdminProvider)
                  ? MenuRow(
                      icon: LucideIcons.scrollText,
                      label: 'Audit log',
                      description:
                          'Sign-ins, API tokens, calendar feeds, merges, '
                          'refused requests and paused webhooks',
                      onTap: () => context.push(AppRoutes.settingsAuditLog),
                    )
                  : const SizedBox.shrink(),
            ),
            MenuRow(
              icon: LucideIcons.trash2,
              label: 'Recycle bin',
              description: 'Restore what was deleted in the last 30 days',
              onTap: () => context.push(AppRoutes.settingsRecycleBin),
            ),
            // Beside web forms, which it also lists: each is a way in for
            // someone with no account.
            _ModuleGate(
              module: 'leads',
              child: MenuRow(
                icon: LucideIcons.inbox,
                label: 'Lead capture',
                description:
                    'Web forms, webhooks and email addresses that bring '
                    'leads in',
                onTap: () => context.push(AppRoutes.settingsLeadCapture),
              ),
            ),
            // Filed with the organization cluster rather than with records,
            // beside API tokens. What a published form grants is the ability
            // for a stranger with no account to write into this org, which is
            // an access question; that it arrives as a lead is the smaller
            // half.
            MenuRow(
              icon: LucideIcons.clipboardList,
              label: 'Web forms',
              description:
                  'Forms you embed on your own site, and the leads '
                  'they bring in',
              onTap: () => context.push(AppRoutes.settingsWebForms),
            ),
            // Beside web forms for the same reason: it is what a stranger with
            // no account can reach. The public pages are web-only; this is the
            // switch and the address.
            _ModuleGate(
              module: 'knowledge_base',
              child: MenuRow(
                icon: LucideIcons.globe,
                label: 'Help center',
                description:
                    'Your published articles, public for customers and '
                    'search engines',
                onTap: () => context.push(AppRoutes.settingsHelpCenter),
              ),
            ),
            const SizedBox(height: 48),
          ],
        ),
      ),
    );
  }
}

class _SectionHeader extends StatelessWidget {
  const _SectionHeader(this.title);

  final String title;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 24, 16, 8),
      child: Text(
        title.toUpperCase(),
        style: AppTypography.overline.copyWith(
          color: AppColors.textSecondary,
          letterSpacing: 1.2,
        ),
      ),
    );
  }
}

/// Shows its child while the module is on.
class _ModuleGate extends ConsumerWidget {
  const _ModuleGate({required this.module, required this.child});

  final String module;
  final Widget child;

  @override
  Widget build(BuildContext context, WidgetRef ref) =>
      ref.watch(moduleOnProvider(module)) ? child : const SizedBox.shrink();
}
