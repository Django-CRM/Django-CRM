import 'package:bottle_crm/data/api/schema.g.dart';
import 'package:bottle_crm/services/personal_erasure.dart';
import 'package:flutter_test/flutter_test.dart';

/// The `kept` block of an erasure response, as the API sends it: every kind
/// present, zero unless a test says otherwise.
PersonErasureKept kept([Map<String, int> counts = const {}]) =>
    PersonErasureKept.fromJson({
      'tickets': 0,
      'shared_tickets': 0,
      'deals': 0,
      'tasks': 0,
      'invoices': 0,
      'estimates': 0,
      'recurring_invoices': 0,
      'orders': 0,
      ...counts,
    });

void main() {
  group('keptText', () {
    // The same two cases as frontend/src/lib/v2/personal-erasure.test.ts.
    test('names each kind that was kept', () {
      expect(
        keptText(kept({'tickets': 1, 'invoices': 3})),
        'Kept: 1 emptied ticket, 3 invoices.',
      );
    });

    test('says so when nothing was', () {
      expect(keptText(kept()), 'No linked records were left.');
    });

    test('says so when there is no kept block at all', () {
      expect(keptText(null), 'No linked records were left.');
    });

    test('uses the singular for one and the plural for two or more', () {
      expect(keptText(kept({'deals': 1})), 'Kept: 1 deal.');
      expect(keptText(kept({'deals': 2})), 'Kept: 2 deals.');
      expect(
        keptText(kept({'recurring_invoices': 1})),
        'Kept: 1 recurring invoice.',
      );
      expect(
        keptText(kept({'recurring_invoices': 12})),
        'Kept: 12 recurring invoices.',
      );
    });

    test('lists every kind in order, joined with commas', () {
      expect(
        keptText(
          kept({
            'tickets': 2,
            'shared_tickets': 2,
            'deals': 2,
            'tasks': 2,
            'invoices': 2,
            'estimates': 2,
            'recurring_invoices': 2,
            'orders': 2,
          }),
        ),
        'Kept: 2 emptied tickets, 2 tickets shared with other people, '
        '2 deals, 2 tasks, 2 invoices, 2 estimates, 2 recurring invoices, '
        '2 orders.',
      );
    });

    test('leaves out the kinds with none', () {
      expect(
        keptText(kept({'tasks': 1, 'orders': 4})),
        'Kept: 1 task, 4 orders.',
      );
    });

    test('words emptied tickets and shared tickets differently', () {
      expect(keptText(kept({'tickets': 1})), 'Kept: 1 emptied ticket.');
      expect(
        keptText(kept({'shared_tickets': 1})),
        'Kept: 1 ticket shared with other people.',
      );
      expect(
        keptText(kept({'shared_tickets': 3})),
        'Kept: 3 tickets shared with other people.',
      );
    });
  });
}
