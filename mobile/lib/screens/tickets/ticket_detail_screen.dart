import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';
import '../../core/theme/theme.dart';
import '../../data/api/schema.g.dart' as api;
import '../../data/models/attachment.dart';
import '../../data/models/ticket.dart';
import '../../data/models/comment.dart';
import '../../data/models/custom_field_definition.dart';
import 'close_with_children_dialog.dart';
import 'macro_picker_sheet.dart';
import '../../data/models/macro.dart';
import '../../data/models/email_message.dart';
import '../../data/models/org_settings.dart';
import '../../providers/auth_provider.dart';
import '../../providers/lookup_provider.dart';
import '../../providers/org_modules_provider.dart';
import '../../providers/settings_provider.dart';
import '../../providers/tickets_provider.dart';
import '../../config/api_config.dart';
import '../../services/api_service.dart' show ApiResponse;
import '../../services/attachment_upload.dart';
import '../../data/models/lookup_models.dart';
import '../../widgets/common/record_buttons.dart';
import '../../widgets/common/record_history.dart';
import '../../widgets/common/common.dart';
import '../../widgets/common/mention_text.dart';
import '../../widgets/forms/multi_select_sheet.dart';
import '../../widgets/tickets/ticket_approval_panel.dart';
import '../../widgets/tickets/ticket_properties_card.dart';
import '../../widgets/tickets/ticket_solutions_panel.dart';
import '../../widgets/tickets/ticket_time_panel.dart';
import '../../widgets/tickets/ticket_viewers_bar.dart';
import '../../widgets/objects/related_objects_section.dart';

part 'ticket_detail/actions.dart';
part 'ticket_detail/activity_tile.dart';
part 'ticket_detail/conversation.dart';
part 'ticket_detail/files.dart';
part 'ticket_detail/links.dart';
part 'ticket_detail/overview.dart';
part 'ticket_detail/ticket_picker.dart';
part 'ticket_detail/tiles.dart';

/// Ticket Detail Screen, Overview / Comments / Activity tabs.
class TicketDetailScreen extends ConsumerStatefulWidget {
  final String ticketId;

  const TicketDetailScreen({super.key, required this.ticketId});

  @override
  ConsumerState<TicketDetailScreen> createState() => _TicketDetailScreenState();
}

enum _ThreadSegment { public, internal, emails }

abstract class _TicketDetailBase extends ConsumerState<TicketDetailScreen>
    with SingleTickerProviderStateMixin {
  late TabController _tabController;
  final TextEditingController _commentController = TextEditingController();

  TicketDetailResult? _detail;

  /// Other open tickets on the same account. Context beside the ticket, so a
  /// failure here leaves it empty rather than failing the screen.
  List<Ticket> _alsoOpen = const [];
  TicketWatchers? _watchers;
  TicketTreeNode? _tree;
  bool _isLoading = true;
  bool _isAddingComment = false;

  /// A macro picked into the composer whose actions ride along as chips, and
  /// the chips still on. They apply right after the reply posts. Null when no
  /// macro with actions is in the composer.
  Macro? _composerMacro;
  List<String> _keptActions = const [];
  bool _isUploadingAttachment = false;
  _ThreadSegment _segment = _ThreadSegment.public;

  /// Why the ticket could not be loaded, when it was not a 404 (offline, a
  /// server error): shown with a retry. A 404 leaves this null and [_detail]
  /// null, and reads as "not found".
  String? _error;

  @override
  void initState() {
    super.initState();
    _tabController = TabController(length: 4, vsync: this);
    _fetchDetail();
  }

  @override
  void dispose() {
    _tabController.dispose();
    _commentController.dispose();
    super.dispose();
  }

  Future<void> _fetchDetail() async {
    setState(() {
      _isLoading = true;
      _error = null;
    });
    final notifier = ref.read(ticketsProvider.notifier);
    String? failure;
    Future<TicketDetailResult?> loadDetail() async {
      try {
        return await notifier.getTicketDetail(widget.ticketId);
      } on TicketLoadFailure catch (e) {
        failure = e.message;
        return null;
      }
    }

    final results = await Future.wait([
      loadDetail(),
      notifier.getWatchers(widget.ticketId),
      notifier.fetchTree(widget.ticketId),
    ]);
    if (!mounted) return;
    final detail = results[0] as TicketDetailResult?;
    if (detail != null && detail.ticketObj.id != widget.ticketId) {
      // This ticket was merged, and the API answered with the one it was
      // merged into. Open that one in this screen's place, as the web
      // redirects, so every action here names the surviving ticket.
      context.pushReplacement('/tickets/${detail.ticketObj.id}');
      return;
    }
    setState(() {
      _isLoading = false;
      _detail = detail;
      _watchers = results[1] as TicketWatchers?;
      _tree = results[2] as TicketTreeNode?;
      _error = failure;
    });

    // Second request, after the ticket, because it needs the account id the
    // detail response carries. The web rail asks the same question the same
    // way; the phone showed nothing at all.
    final accountId = detail?.ticketObj.accountId;
    if (accountId == null || accountId.isEmpty) {
      if (mounted) setState(() => _alsoOpen = const []);
      return;
    }
    final siblings = await notifier.getAlsoOpenOnAccount(
      accountId: accountId,
      excludeTicketId: widget.ticketId,
    );
    if (mounted) setState(() => _alsoOpen = siblings);
  }

  // ===========================================================================
  // FILES TAB
  // ===========================================================================

  void _snack(String message) {
    if (!mounted) return;
    ScaffoldMessenger.of(
      context,
    ).showSnackBar(SnackBar(content: Text(message)));
  }

  bool get _isAdmin => ref.read(isOrgAdminProvider);

  /// The ticket's write rule, as the server answered it (`comment_permission`
  /// on the detail). Gates every change this screen offers: edit, status,
  /// priority, reassign, close, link, time, attachments, solutions, approval
  /// requests. Watching is a read and stays open to readers.
  bool get _canWrite => _detail?.commentPermission == true;

  Widget _actionRow({
    required IconData icon,
    required String label,
    required VoidCallback onTap,
    Color? iconColor,
    Color? labelColor,
  }) {
    return InkWell(
      onTap: onTap,
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
        child: Row(
          children: [
            Icon(icon, size: 20, color: iconColor ?? AppColors.textSecondary),
            const SizedBox(width: 16),
            // Expanded so a long label wraps instead of overflowing: the
            // detach row names the parent, and a ticket subject has no limit
            // a 390px sheet can hold.
            Expanded(
              child: Text(
                label,
                style: AppTypography.body.copyWith(
                  color: labelColor ?? AppColors.textPrimary,
                  fontWeight: FontWeight.w500,
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _card({required String title, required Widget child}) {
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
          Text(
            title,
            style: AppTypography.overline.copyWith(
              color: AppColors.textSecondary,
            ),
          ),
          const SizedBox(height: 12),
          child,
        ],
      ),
    );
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
}

class _TicketDetailScreenState extends _TicketDetailBase
    with
        _TicketConversation,
        _TicketFiles,
        _TicketLinks,
        _TicketOverview,
        _TicketActions {
  @override
  Widget build(BuildContext context) {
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
    if (_detail == null) {
      // A 404 is the same answer for a missing ticket and one the caller may
      // not open, so "not found" says both and offers no retry: asking again
      // gets the same answer. Anything else (offline, a server error) may
      // work next time, so it says what went wrong and offers one.
      final notFound = _error == null;
      return Scaffold(
        appBar: AppBar(
          leading: IconButton(
            icon: const Icon(LucideIcons.chevronLeft),
            tooltip: 'Back',
            onPressed: () => context.pop(),
          ),
        ),
        body: Center(
          child: Padding(
            padding: const EdgeInsets.all(24),
            child: Column(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                Icon(
                  notFound ? LucideIcons.fileX : LucideIcons.cloudOff,
                  size: 48,
                  color: AppColors.gray400,
                ),
                const SizedBox(height: 16),
                Text(
                  notFound ? 'Ticket not found' : 'Could not load this ticket',
                  style: AppTypography.h3,
                  textAlign: TextAlign.center,
                ),
                const SizedBox(height: 8),
                Text(
                  _error ??
                      'It does not exist, or you do not have access to it.',
                  style: AppTypography.body.copyWith(
                    color: AppColors.textSecondary,
                  ),
                  textAlign: TextAlign.center,
                ),
                if (!notFound) ...[
                  const SizedBox(height: 16),
                  TextButton(
                    onPressed: _fetchDetail,
                    style: TextButton.styleFrom(
                      minimumSize: const Size(44, 44),
                    ),
                    child: const Text('Retry'),
                  ),
                ],
              ],
            ),
          ),
        ),
      );
    }

    final c = _detail!.ticketObj;

    return Scaffold(
      backgroundColor: AppColors.surface,
      appBar: AppBar(
        backgroundColor: AppColors.surface,
        elevation: 0,
        scrolledUnderElevation: 1,
        leading: IconButton(
          icon: const Icon(LucideIcons.chevronLeft),
          tooltip: 'Back',
          onPressed: () => context.pop(),
        ),
        title: Text(
          c.name,
          maxLines: 1,
          overflow: TextOverflow.ellipsis,
          style: AppTypography.h3,
        ),
        actions: [
          IconButton(
            tooltip: (_watchers?.isCurrentUserWatching ?? false)
                ? 'Unwatch'
                : 'Watch',
            icon: Icon(
              (_watchers?.isCurrentUserWatching ?? false)
                  ? LucideIcons.eye
                  : LucideIcons.eyeOff,
              color: (_watchers?.isCurrentUserWatching ?? false)
                  ? AppColors.primary600
                  : AppColors.textSecondary,
            ),
            onPressed: _toggleWatch,
          ),
          // Every change to the ticket takes its write rule on the server,
          // which `comment_permission` reports. A reader (a watcher) is not
          // offered an edit the API would answer 403.
          if (_canWrite)
            IconButton(
              tooltip: 'Edit',
              icon: const Icon(LucideIcons.pencil),
              onPressed: () async {
                final result = await context.push(
                  '/tickets/${widget.ticketId}/edit',
                );
                if (result == true && mounted) _fetchDetail();
              },
            ),
          IconButton(
            tooltip: 'More',
            icon: const Icon(LucideIcons.moreVertical),
            onPressed: _openActionSheet,
          ),
        ],
        bottom: TabBar(
          controller: _tabController,
          labelColor: AppColors.primary600,
          unselectedLabelColor: AppColors.textSecondary,
          indicatorColor: AppColors.primary600,
          indicatorWeight: 2,
          labelStyle: AppTypography.label,
          tabs: const [
            Tab(text: 'Overview'),
            Tab(text: 'Comments'),
            Tab(text: 'Files'),
            Tab(text: 'Activity'),
          ],
        ),
      ),
      body: Column(
        children: [
          _buildHeaderStrip(c),
          ListenableBuilder(
            listenable: _commentController,
            builder: (_, _) => TicketViewersBar(
              ticketId: widget.ticketId,
              // An internal note is not a reply to the customer.
              replying:
                  _canWrite &&
                  _segment != _ThreadSegment.internal &&
                  _commentController.text.trim().isNotEmpty,
            ),
          ),
          Expanded(
            child: TabBarView(
              controller: _tabController,
              children: [
                _buildOverview(c),
                _buildCommentsTab(c),
                _buildFilesTab(),
                _buildActivityTab(),
              ],
            ),
          ),
        ],
      ),
    );
  }
}
