import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:intl/intl.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../core/theme/theme.dart';
import '../../data/api/enterprise_schema.g.dart' as enterprise;
import '../../providers/booking_provider.dart';
import '../../widgets/common/button_wrap.dart';
import 'booking_form_sheet.dart';

/// Your booking link, as `/profile/booking` on the web: the link to send, the
/// meetings people booked, and when you can be booked.
class BookingScreen extends ConsumerStatefulWidget {
  const BookingScreen({super.key});

  @override
  ConsumerState<BookingScreen> createState() => _BookingScreenState();
}

class _BookingScreenState extends ConsumerState<BookingScreen> {
  bool _busy = false;

  BookingRepository get _repository => ref.read(bookingRepositoryProvider);

  void _say(String text) =>
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(text)));

  Future<void> _run(Future<String?> Function() call, String done) async {
    setState(() => _busy = true);
    final problem = await call();
    if (!mounted) return;
    setState(() => _busy = false);
    ref.invalidate(bookingProvider);
    _say(problem ?? done);
  }

  Future<bool> _confirm(String title, String body, String action) async =>
      await showDialog<bool>(
        context: context,
        builder: (context) => AlertDialog(
          title: Text(title),
          content: Text(body),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(context, false),
              child: const Text('Keep it'),
            ),
            TextButton(
              onPressed: () => Navigator.pop(context, true),
              child: Text(action),
            ),
          ],
        ),
      ) ??
      false;

  Future<void> _edit(enterprise.BookingPage page) async {
    final saved = await showBookingFormSheet(context, page);
    if (saved != true || !mounted) return;
    ref.invalidate(bookingProvider);
    _say('Saved');
  }

  Future<void> _newLink() async {
    if (await _confirm(
      'Get a new link?',
      'The old link stops working at once. Meetings already booked stay.',
      'Replace it',
    )) {
      await _run(_repository.newLink, 'You have a new link');
    }
  }

  Future<void> _cancel(enterprise.Booking booking) async {
    if (await _confirm(
      'Cancel this meeting?',
      '${booking.guestName} is told by email.',
      'Cancel meeting',
    )) {
      await _run(() => _repository.cancel(booking.id!), 'Meeting cancelled');
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppColors.surfaceDim,
      appBar: AppBar(
        title: const Text('Booking link'),
        backgroundColor: AppColors.surface,
        elevation: 0,
        scrolledUnderElevation: 1,
      ),
      body: ref
          .watch(bookingProvider)
          .when(
            skipLoadingOnRefresh: true,
            loading: () => const Center(child: CircularProgressIndicator()),
            error: (_, _) => Center(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  const Text('Could not load your booking link'),
                  const SizedBox(height: 16),
                  OutlinedButton(
                    onPressed: () => ref.invalidate(bookingProvider),
                    child: const Text('Try again'),
                  ),
                ],
              ),
            ),
            data: (data) => RefreshIndicator(
              onRefresh: () => ref.refresh(bookingProvider.future),
              child: ListView(
                padding: const EdgeInsets.only(bottom: 96),
                children: [
                  _top(data.page),
                  if (data.page.exists == true || data.upcoming.isNotEmpty) ...[
                    const _Header('Coming up'),
                    if (data.upcoming.isEmpty)
                      const _Card(
                        child: Text(
                          'No meetings yet. Send your link to somebody.',
                        ),
                      ),
                    for (final booking in data.upcoming)
                      _Meeting(
                        booking: booking,
                        onCancel: _busy || booking.canCancel != true
                            ? null
                            : () => _cancel(booking),
                      ),
                  ],
                  if (data.past.isNotEmpty) ...[
                    const _Header('Past meetings'),
                    for (final booking in data.past) _Meeting(booking: booking),
                  ],
                ],
              ),
            ),
          ),
    );
  }

  Widget _top(enterprise.BookingPage page) {
    // Plans are bought on the web only, so the phone just says what is so.
    if (page.available != true) {
      return const _Card(
        child: Text(
          'People can pick a free time with you from one link. Your '
          'organization\'s plan does not include booking links.',
        ),
      );
    }
    if (page.exists != true) {
      return _Card(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text(
              'Send one link, and people pick a free time with you. Each one '
              'lands in your CRM.',
            ),
            const SizedBox(height: 12),
            FilledButton(
              onPressed: () => _edit(page),
              child: const Text('Set up my link'),
            ),
          ],
        ),
      );
    }
    final url = page.url ?? '';
    return _Card(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            page.isActive == true
                ? 'Your link is on'
                : 'Your link is off. Nobody can book you.',
            style: AppTypography.body.copyWith(fontWeight: FontWeight.w600),
          ),
          const SizedBox(height: 6),
          SelectableText(url, style: AppTypography.caption),
          if (page.calendarError?.isNotEmpty == true) ...[
            const SizedBox(height: 8),
            Text(
              'Your calendar: ${page.calendarError}',
              style: AppTypography.caption.copyWith(color: AppColors.danger600),
            ),
          ],
          const SizedBox(height: 12),
          ButtonWrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              FilledButton.icon(
                onPressed: () async {
                  await Clipboard.setData(ClipboardData(text: url));
                  if (mounted) _say('Link copied');
                },
                icon: const Icon(LucideIcons.copy, size: 16),
                label: const Text('Copy link'),
              ),
              OutlinedButton.icon(
                onPressed: () => launchUrl(
                  Uri.parse(url),
                  mode: LaunchMode.externalApplication,
                ),
                icon: const Icon(LucideIcons.externalLink, size: 16),
                label: const Text('Open'),
              ),
              OutlinedButton.icon(
                onPressed: _busy ? null : () => _edit(page),
                icon: const Icon(LucideIcons.settings2, size: 16),
                label: const Text('Change settings'),
              ),
              OutlinedButton.icon(
                onPressed: _busy ? null : _newLink,
                icon: const Icon(LucideIcons.refreshCw, size: 16),
                label: const Text('New link'),
              ),
            ],
          ),
        ],
      ),
    );
  }
}

class _Meeting extends StatelessWidget {
  const _Meeting({required this.booking, this.onCancel});

  final enterprise.Booking booking;
  final VoidCallback? onCancel;

  @override
  Widget build(BuildContext context) {
    final start = DateTime.tryParse(booking.startsAt ?? '')?.toLocal();
    final cancelled = booking.status == 'cancelled';
    final record = booking.contact != null
        ? '/contacts/${booking.contact}'
        : booking.lead != null
        ? '/leads/${booking.lead}'
        : null;
    final reach = [
      booking.guestEmail,
      booking.guestPhone,
    ].where((v) => v != null && v.isNotEmpty).join(', ');
    return _Card(
      onTap: record == null ? null : () => context.push(record),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            [
              if (start != null)
                DateFormat('EEE, d MMM y, h:mm a').format(start),
              if (cancelled) 'cancelled',
            ].join(' · '),
            style: AppTypography.body.copyWith(
              fontWeight: FontWeight.w600,
              color: cancelled ? AppColors.textSecondary : null,
            ),
          ),
          const SizedBox(height: 2),
          Text(booking.guestName ?? ''),
          Text(
            reach,
            style: AppTypography.caption.copyWith(
              color: AppColors.textSecondary,
            ),
          ),
          if (booking.note?.isNotEmpty == true)
            Padding(
              padding: const EdgeInsets.only(top: 4),
              child: Text(booking.note!, style: AppTypography.caption),
            ),
          if (onCancel != null)
            TextButton(
              style: TextButton.styleFrom(
                minimumSize: const Size(0, 44),
                padding: EdgeInsets.zero,
              ),
              onPressed: onCancel,
              child: const Text('Cancel meeting'),
            ),
        ],
      ),
    );
  }
}

class _Card extends StatelessWidget {
  const _Card({required this.child, this.onTap});

  final Widget child;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(bottom: 1),
    child: Material(
      color: AppColors.surface,
      child: InkWell(
        onTap: onTap,
        child: Container(
          width: double.infinity,
          padding: const EdgeInsets.fromLTRB(16, 14, 16, 14),
          child: child,
        ),
      ),
    ),
  );
}

class _Header extends StatelessWidget {
  const _Header(this.title);

  final String title;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.fromLTRB(16, 22, 16, 8),
    child: Text(
      title.toUpperCase(),
      style: AppTypography.overline.copyWith(
        color: AppColors.textSecondary,
        letterSpacing: 1.2,
      ),
    ),
  );
}
