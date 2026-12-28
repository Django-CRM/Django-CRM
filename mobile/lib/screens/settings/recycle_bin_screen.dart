import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:intl/intl.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';

import '../../core/theme/theme.dart';
import '../../data/api/schema.g.dart' as api;
import '../../providers/auth_provider.dart';
import '../../providers/recycle_bin_provider.dart';
import '../../routes/record_routes.dart';

/// What was deleted in the last 30 days. An admin sees everything and may
/// delete it for good; a member sees and restores what they deleted.
class RecycleBinScreen extends ConsumerStatefulWidget {
  const RecycleBinScreen({super.key});

  @override
  ConsumerState<RecycleBinScreen> createState() => _RecycleBinScreenState();
}

class _RecycleBinScreenState extends ConsumerState<RecycleBinScreen> {
  int _offset = 0;
  bool _busy = false;

  Future<void> _restore(String id) async {
    final messenger = ScaffoldMessenger.of(context);
    final router = GoRouter.of(context);
    setState(() => _busy = true);
    final (:restored, :error) = await ref
        .read(recycleBinApiProvider)
        .restore(id);
    if (!mounted) return;
    setState(() => _busy = false);
    _reload();
    final path = restored == null
        ? null
        : linkedRecordRoute(restored.objectKey ?? '', restored.recordId ?? '');
    messenger.showSnackBar(
      SnackBar(
        content: Text(
          error ??
              (restored?.linksLost ?? false
                  ? 'Restored. Something it was linked to no longer exists, so '
                        'check its details.'
                  : 'Restored.'),
        ),
        action: path == null
            ? null
            : SnackBarAction(label: 'Open', onPressed: () => router.push(path)),
      ),
    );
  }

  Future<void> _delete(api.DeletedRecord row) async {
    final messenger = ScaffoldMessenger.of(context);
    final sure = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Delete it for good?'),
        content: Text(
          '${row.name ?? ''} and its notes and files are deleted. This cannot '
          'be undone.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx, false),
            child: const Text('Keep it'),
          ),
          TextButton(
            style: TextButton.styleFrom(foregroundColor: AppColors.danger600),
            onPressed: () => Navigator.pop(ctx, true),
            child: const Text('Delete for good'),
          ),
        ],
      ),
    );
    if (sure != true || !mounted) return;
    setState(() => _busy = true);
    final error = await ref.read(recycleBinApiProvider).delete(row.id ?? '');
    if (!mounted) return;
    setState(() => _busy = false);
    _reload();
    messenger.showSnackBar(
      SnackBar(content: Text(error ?? 'Deleted for good.')),
    );
  }

  void _reload() => ref.invalidate(recycleBinProvider);

  @override
  Widget build(BuildContext context) => Scaffold(
    backgroundColor: AppColors.surfaceDim,
    appBar: AppBar(
      title: const Text('Recycle bin'),
      backgroundColor: AppColors.surface,
      elevation: 0,
      scrolledUnderElevation: 1,
    ),
    body: _body(),
  );

  Widget _body() {
    final async = ref.watch(recycleBinProvider(_offset));
    if (async.isLoading) {
      return const Center(child: CircularProgressIndicator());
    }
    final page = async.hasError ? null : async.value;
    if (page == null) {
      return _Notice('Could not load the recycle bin', onRetry: _reload);
    }
    final rows = page.results ?? const <api.DeletedRecord>[];
    if (rows.isEmpty) {
      return const _Notice(
        'Nothing here. Leads, contacts, accounts, deals, tickets and tasks '
        'come here when they are deleted.',
      );
    }
    final admin = ref.watch(isOrgAdminProvider);
    final caption = AppTypography.caption.copyWith(
      color: AppColors.textSecondary,
    );
    return ListView(
      padding: const EdgeInsets.fromLTRB(16, 12, 16, 48),
      children: [
        Padding(
          padding: const EdgeInsets.only(bottom: 10),
          child: Text(
            '${admin ? 'Deleted records' : 'Records you deleted'} stay here '
            'for ${page.days ?? 30} days.',
            style: caption,
          ),
        ),
        for (final row in rows) _card(row, admin, caption),
        Row(
          children: [
            if (_offset > 0)
              TextButton(
                style: TextButton.styleFrom(
                  minimumSize: AppLayout.buttonMinSizeInRow,
                ),
                onPressed: () => setState(() => _offset -= recycleBinPageSize),
                child: const Text('Newer'),
              ),
            const Spacer(),
            if (_offset + recycleBinPageSize < (page.count ?? 0))
              TextButton(
                style: TextButton.styleFrom(
                  minimumSize: AppLayout.buttonMinSizeInRow,
                ),
                onPressed: () => setState(() => _offset += recycleBinPageSize),
                child: const Text('Older'),
              ),
          ],
        ),
      ],
    );
  }

  Widget _card(api.DeletedRecord row, bool admin, TextStyle caption) {
    final also = [
      for (final a in row.also ?? const <api.DeletedWith>[])
        '${a.count} ${a.label}',
    ].join(' and ');
    final by = row.deletedBy == null ? '' : ' by ${row.deletedBy}';
    return Container(
      margin: const EdgeInsets.only(bottom: 10),
      padding: const EdgeInsets.fromLTRB(14, 12, 14, 4),
      decoration: BoxDecoration(
        color: AppColors.surface,
        borderRadius: BorderRadius.circular(8),
        border: Border.all(color: AppColors.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            (row.name ?? '').isEmpty ? 'No name' : row.name!,
            maxLines: 2,
            overflow: TextOverflow.ellipsis,
            style: AppTypography.body.copyWith(fontWeight: FontWeight.w600),
          ),
          const SizedBox(height: 3),
          Text(
            also.isEmpty ? '${row.label}' : '${row.label}, with $also',
            style: caption,
          ),
          Text('Deleted ${_day(row.deletedAt)}$by', style: caption),
          Text('Kept until ${_day(row.expiresAt)}', style: caption),
          Wrap(
            spacing: 8,
            children: [
              TextButton(
                style: TextButton.styleFrom(minimumSize: const Size(44, 44)),
                onPressed: _busy ? null : () => _restore(row.id ?? ''),
                child: const Text('Restore'),
              ),
              if (admin)
                TextButton(
                  style: TextButton.styleFrom(
                    minimumSize: const Size(44, 44),
                    foregroundColor: AppColors.danger600,
                  ),
                  onPressed: _busy ? null : () => _delete(row),
                  child: const Text('Delete now'),
                ),
            ],
          ),
        ],
      ),
    );
  }

  String _day(Object? at) {
    final day = at is DateTime ? at : DateTime.tryParse('${at ?? ''}');
    return day == null ? '' : DateFormat.yMMMd().format(day.toLocal());
  }
}

class _Notice extends StatelessWidget {
  const _Notice(this.message, {this.onRetry});

  final String message;
  final VoidCallback? onRetry;

  @override
  Widget build(BuildContext context) => Center(
    child: SingleChildScrollView(
      padding: const EdgeInsets.all(32),
      child: Column(
        children: [
          Icon(LucideIcons.trash2, size: 40, color: AppColors.textTertiary),
          const SizedBox(height: 16),
          Text(message, style: AppTypography.body, textAlign: TextAlign.center),
          if (onRetry != null) ...[
            const SizedBox(height: 16),
            OutlinedButton(onPressed: onRetry, child: const Text('Try again')),
          ],
        ],
      ),
    ),
  );
}
