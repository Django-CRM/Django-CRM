import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';

import '../../core/theme/theme.dart';
import '../../data/api/schema.g.dart' as api;
import '../../providers/tickets_provider.dart';

String _names(List<api.CaseViewer> people) {
  final names = [for (final p in people) p.name ?? ''];
  if (names.length == 1) return names.first;
  if (names.length == 2) return '${names[0]} and ${names[1]}';
  final more = names.length - 2;
  return '${names[0]}, ${names[1]} and $more ${more == 1 ? 'other' : 'others'}';
}

/// Who else has the ticket open, those replying first, in the web's words
/// (`viewers.ts`). Empty when nobody does.
String ticketViewersText(List<api.CaseViewer> viewers) {
  final replying = [
    for (final v in viewers)
      if (v.replying == true) v,
  ];
  final looking = [
    for (final v in viewers)
      if (v.replying != true) v,
  ];
  final reply = replying.isEmpty
      ? ''
      : '${_names(replying)} ${replying.length == 1 ? 'is' : 'are'} replying';
  if (looking.isEmpty) return reply.isEmpty ? '' : '$reply to this ticket.';
  final also =
      '${_names(looking)} ${looking.length == 1 ? 'is' : 'are'} '
      'also looking at this ticket.';
  return reply.isEmpty ? also : '$reply. $also';
}

/// Says this person has the ticket open and shows who else does, so two people
/// do not answer one customer. Quiet while the app is in the background.
class TicketViewersBar extends ConsumerStatefulWidget {
  const TicketViewersBar({
    super.key,
    required this.ticketId,
    required this.replying,
  });

  final String ticketId;
  final bool replying;

  @override
  ConsumerState<TicketViewersBar> createState() => _TicketViewersBarState();
}

class _TicketViewersBarState extends ConsumerState<TicketViewersBar>
    with WidgetsBindingObserver {
  static const _every = Duration(seconds: 20);

  late final TicketsNotifier _tickets = ref.read(ticketsProvider.notifier);
  Timer? _timer;
  int _asked = 0;
  List<api.CaseViewer> _viewers = const [];

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _start();
  }

  @override
  void didUpdateWidget(TicketViewersBar old) {
    super.didUpdateWidget(old);
    if (old.replying != widget.replying && _timer != null) unawaited(_say());
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _stop();
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) {
      if (_timer == null) _start();
    } else if (state == AppLifecycleState.paused) {
      _stop();
    }
  }

  void _start() {
    _timer = Timer.periodic(_every, (_) => unawaited(_say()));
    unawaited(_say());
  }

  void _stop() {
    if (_timer == null) return;
    _timer?.cancel();
    _timer = null;
    unawaited(_tickets.stopViewing(widget.ticketId));
  }

  Future<void> _say() async {
    final asked = ++_asked;
    final viewers = await _tickets.sayViewing(
      widget.ticketId,
      replying: widget.replying,
    );
    // Only the latest answer counts.
    if (mounted && asked == _asked) setState(() => _viewers = viewers);
  }

  @override
  Widget build(BuildContext context) {
    final text = ticketViewersText(_viewers);
    if (text.isEmpty) return const SizedBox.shrink();
    return Semantics(
      liveRegion: true,
      child: Container(
        width: double.infinity,
        color: AppColors.warning50,
        padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
        child: Row(
          children: [
            const Icon(
              LucideIcons.users,
              size: 16,
              color: AppColors.warning700,
            ),
            const SizedBox(width: 8),
            Expanded(
              child: Text(
                text,
                style: AppTypography.body.copyWith(
                  color: AppColors.textPrimary,
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
