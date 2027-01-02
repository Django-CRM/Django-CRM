import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/theme/theme.dart';
import '../../data/api/enterprise_schema.g.dart' as enterprise;
import '../../providers/booking_provider.dart';
import '../../providers/settings_provider.dart';

const _week = [
  'Monday',
  'Tuesday',
  'Wednesday',
  'Thursday',
  'Friday',
  'Saturday',
  'Sunday',
];
const _durations = [15, 20, 30, 45, 60, 90, 120];
const _gaps = [0, 5, 10, 15, 30, 60];
const _notice = {
  0: 'None',
  1: '1 hour',
  2: '2 hours',
  4: '4 hours',
  12: '12 hours',
  24: '1 day',
  48: '2 days',
  168: '1 week',
};
const _ahead = {7: '1 week', 14: '2 weeks', 30: '30 days', 60: '60 days'};

/// Set up or change your booking link. True once it is saved.
Future<bool?> showBookingFormSheet(
  BuildContext context,
  enterprise.BookingPage page,
) => showModalBottomSheet<bool>(
  context: context,
  isScrollControlled: true,
  useSafeArea: true,
  builder: (_) => _BookingFormSheet(page: page),
);

class _BookingFormSheet extends ConsumerStatefulWidget {
  const _BookingFormSheet({required this.page});

  final enterprise.BookingPage page;

  @override
  ConsumerState<_BookingFormSheet> createState() => _BookingFormSheetState();
}

class _BookingFormSheetState extends ConsumerState<_BookingFormSheet> {
  late final page = widget.page;
  late final _message = TextEditingController(text: page.message);
  late final _location = TextEditingController(text: page.location);
  final _calendar = TextEditingController();

  late bool _active = page.isActive ?? true;
  late int _duration = page.durationMinutes ?? 30;
  late int _gap = page.gapMinutes ?? 0;
  late int _noticeHours = page.noticeHours ?? 4;
  late int _daysAhead = page.daysAhead ?? 30;
  late String _timezone = page.timezone ?? 'UTC';
  late final List<({bool on, String open, String close})> _days = [
    for (final (n, _) in _week.indexed)
      (
        on: page.hours?[n].open != null,
        open: page.hours?[n].open ?? '09:00',
        close: page.hours?[n].close ?? '17:00',
      ),
  ];
  bool _dropCalendar = false;
  bool _saving = false;
  String? _error;

  @override
  void dispose() {
    _message.dispose();
    _location.dispose();
    _calendar.dispose();
    super.dispose();
  }

  Future<void> _pick(int n, {required bool opening}) async {
    final day = _days[n];
    final parts = (opening ? day.open : day.close).split(':');
    final picked = await showTimePicker(
      context: context,
      initialTime: TimeOfDay(
        hour: int.parse(parts[0]),
        minute: int.parse(parts[1]),
      ),
    );
    if (picked == null || !mounted) return;
    final value =
        '${picked.hour.toString().padLeft(2, '0')}:'
        '${picked.minute.toString().padLeft(2, '0')}';
    setState(
      () => _days[n] = (
        on: true,
        open: opening ? value : day.open,
        close: opening ? day.close : value,
      ),
    );
  }

  Future<void> _save() async {
    setState(() {
      _saving = true;
      _error = null;
    });
    final address = _calendar.text.trim();
    final problem = await ref.read(bookingRepositoryProvider).save({
      'is_active': _active,
      'duration_minutes': _duration,
      'gap_minutes': _gap,
      'notice_hours': _noticeHours,
      'days_ahead': _daysAhead,
      'timezone': _timezone,
      'message': _message.text.trim(),
      'location': _location.text.trim(),
      'hours': [
        for (final day in _days)
          {
            'open': day.on ? day.open : null,
            'close': day.on ? day.close : null,
          },
      ],
      // Left out, the stored address stays.
      if (_dropCalendar)
        'calendar_url': ''
      else if (address.isNotEmpty)
        'calendar_url': address,
    });
    if (!mounted) return;
    if (problem == null) {
      Navigator.pop(context, true);
      return;
    }
    setState(() {
      _saving = false;
      _error = problem;
    });
  }

  Widget _choice<T>(
    String label,
    T value,
    Map<T, String> options,
    ValueChanged<T> onChanged,
  ) => Padding(
    padding: const EdgeInsets.only(bottom: 14),
    child: DropdownButtonFormField<T>(
      initialValue: value,
      isExpanded: true,
      decoration: InputDecoration(
        labelText: label,
        border: const OutlineInputBorder(),
      ),
      items: [
        // A value set elsewhere still needs its own entry.
        for (final entry in {value: '$value', ...options}.entries)
          DropdownMenuItem(
            value: entry.key,
            child: Text(entry.value, overflow: TextOverflow.ellipsis),
          ),
      ],
      onChanged: (picked) {
        if (picked != null) setState(() => onChanged(picked));
      },
    ),
  );

  Widget _text(
    String label,
    TextEditingController controller,
    int maxLength, {
    String? helper,
    int maxLines = 1,
  }) => Padding(
    padding: const EdgeInsets.only(bottom: 14),
    child: TextField(
      controller: controller,
      maxLength: maxLength,
      maxLines: maxLines,
      decoration: InputDecoration(
        labelText: label,
        helperText: helper,
        helperMaxLines: 4,
        counterText: '',
        border: const OutlineInputBorder(),
      ),
    ),
  );

  Widget _day(int n) {
    final day = _days[n];
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        SwitchListTile(
          contentPadding: EdgeInsets.zero,
          title: Text(_week[n]),
          value: day.on,
          onChanged: (on) => setState(
            () => _days[n] = (on: on, open: day.open, close: day.close),
          ),
        ),
        if (day.on)
          Padding(
            padding: const EdgeInsets.only(bottom: 8),
            child: Row(
              children: [
                for (final opening in [true, false]) ...[
                  if (!opening) const SizedBox(width: 8),
                  Expanded(
                    child: OutlinedButton(
                      onPressed: () => _pick(n, opening: opening),
                      child: Text(
                        opening ? 'From ${day.open}' : 'To ${day.close}',
                      ),
                    ),
                  ),
                ],
              ],
            ),
          ),
      ],
    );
  }

  @override
  Widget build(BuildContext context) {
    final zones = ref.watch(orgTimezonesProvider).value ?? const [];
    return Padding(
      padding: EdgeInsets.fromLTRB(
        16,
        16,
        16,
        MediaQuery.viewInsetsOf(context).bottom + 16,
      ),
      child: SingleChildScrollView(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('Booking link', style: AppTypography.h3),
            SwitchListTile(
              contentPadding: EdgeInsets.zero,
              title: const Text('People can book me'),
              value: _active,
              onChanged: (on) => setState(() => _active = on),
            ),
            const SizedBox(height: 8),
            _choice('Meeting length', _duration, {
              for (final n in _durations) n: '$n minutes',
            }, (v) => _duration = v),
            _choice('Time zone', _timezone, {
              for (final zone in zones)
                zone.name: zone.name.replaceAll('_', ' '),
            }, (v) => _timezone = v),
            Text('Days and hours', style: AppTypography.label),
            for (final (n, _) in _week.indexed) _day(n),
            const SizedBox(height: 12),
            _choice(
              'Shortest notice',
              _noticeHours,
              _notice,
              (v) => _noticeHours = v,
            ),
            _choice('How far ahead', _daysAhead, _ahead, (v) => _daysAhead = v),
            _choice('Break between meetings', _gap, {
              for (final n in _gaps) n: n == 0 ? 'None' : '$n minutes',
            }, (v) => _gap = v),
            _text(
              'Where you meet',
              _location,
              300,
              helper:
                  'Your video link, or: I will call you. Only people who book '
                  'see it.',
            ),
            _text('Message on the page', _message, 500, maxLines: 3),
            if (page.hasCalendar == true)
              SwitchListTile(
                contentPadding: EdgeInsets.zero,
                title: const Text('Disconnect my calendar'),
                subtitle: const Text('Your busy times are no longer hidden.'),
                value: _dropCalendar,
                onChanged: (on) => setState(() => _dropCalendar = on),
              ),
            if (!_dropCalendar)
              _text(
                page.hasCalendar == true
                    ? 'Another calendar address'
                    : 'Calendar address (optional)',
                _calendar,
                2000,
                helper:
                    'Hides the times you are busy. Paste the secret iCal '
                    'address from Google Calendar settings, or the ICS link '
                    'of a published Outlook calendar.',
              ),
            if (_error != null)
              Padding(
                padding: const EdgeInsets.only(bottom: 12),
                child: Text(
                  _error!,
                  style: AppTypography.caption.copyWith(
                    color: AppColors.danger600,
                  ),
                ),
              ),
            SizedBox(
              width: double.infinity,
              height: 48,
              child: FilledButton(
                onPressed: _saving ? null : _save,
                child: Text(_saving ? 'Saving…' : 'Save'),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
