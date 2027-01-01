/// An invoice's payment reminder settings, as the server's daily job reads
/// them. The twin of the web's `lib/v2/reminders.ts`.
class PaymentReminders {
  const PaymentReminders({
    this.enabled = true,
    this.daysBefore = 3,
    this.daysAfter = 7,
    this.weekly = false,
  });

  final bool enabled;

  /// Days before the due date, 0 for none. [daysAfter] likewise.
  final int daysBefore;
  final int daysAfter;

  /// Every week until it is paid, rather than once on each side.
  final bool weekly;

  PaymentReminders copyWith({
    bool? enabled,
    int? daysBefore,
    int? daysAfter,
    bool? weekly,
  }) => PaymentReminders(
    enabled: enabled ?? this.enabled,
    daysBefore: daysBefore ?? this.daysBefore,
    daysAfter: daysAfter ?? this.daysAfter,
    weekly: weekly ?? this.weekly,
  );

  /// What the customer will get, in a sentence.
  String get summary {
    if (!enabled || (daysBefore == 0 && daysAfter == 0)) {
      return 'No reminders are sent.';
    }
    String days(int n) => n == 1 ? '1 day' : '$n days';
    final when = daysBefore > 0 ? 'after it' : 'after the due date';
    final parts = [
      if (daysBefore > 0)
        weekly && daysBefore > 7
            ? 'every week from ${days(daysBefore)} before the due date'
            : 'once, ${days(daysBefore)} before the due date',
      if (daysAfter > 0)
        weekly
            ? 'every week from ${days(daysAfter)} $when until it is paid'
            : 'once, ${days(daysAfter)} $when',
    ];
    return 'The customer is emailed ${parts.join(', and ')}.';
  }

  /// The API's fields. Switched off, the days stay as they were.
  Map<String, dynamic> toPayload() => {
    'reminder_enabled': enabled,
    if (enabled) ...{
      'reminder_days_before': daysBefore,
      'reminder_days_after': daysAfter,
      'reminder_frequency': weekly ? 'WEEKLY' : 'ONCE',
    },
  };
}
