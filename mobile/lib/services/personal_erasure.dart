import '../data/api/schema.g.dart';

/// What an erasure left behind, in the words of the web's `keptText`
/// (`frontend/src/lib/v2/personal-erasure.ts`).
String keptText(PersonErasureKept? kept) {
  final parts = [
    for (final (count, one, many) in [
      (kept?.tickets, 'emptied ticket', 'emptied tickets'),
      (
        kept?.sharedTickets,
        'ticket shared with other people',
        'tickets shared with other people',
      ),
      (kept?.deals, 'deal', 'deals'),
      (kept?.tasks, 'task', 'tasks'),
      (kept?.invoices, 'invoice', 'invoices'),
      (kept?.estimates, 'estimate', 'estimates'),
      (kept?.recurringInvoices, 'recurring invoice', 'recurring invoices'),
      (kept?.orders, 'order', 'orders'),
    ])
      if ((count ?? 0) > 0) '$count ${count == 1 ? one : many}',
  ];
  return parts.isEmpty
      ? 'No linked records were left.'
      : 'Kept: ${parts.join(', ')}.';
}
