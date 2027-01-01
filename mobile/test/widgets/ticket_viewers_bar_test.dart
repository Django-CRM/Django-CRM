import 'package:bottle_crm/core/theme/theme.dart';
import 'package:bottle_crm/data/api/schema.g.dart' as api;
import 'package:bottle_crm/providers/tickets_provider.dart';
import 'package:bottle_crm/widgets/tickets/ticket_viewers_bar.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

class _Tickets extends TicketsNotifier {
  List<api.CaseViewer> viewers = const [];
  final said = <bool>[];
  int left = 0;

  @override
  Future<TicketsListData> build() async => const TicketsListData();

  @override
  Future<List<api.CaseViewer>> sayViewing(
    String id, {
    required bool replying,
  }) async {
    said.add(replying);
    return viewers;
  }

  @override
  Future<void> stopViewing(String id) async => left++;
}

api.CaseViewer _person(String name, {bool replying = false}) =>
    api.CaseViewer.fromJson({'id': name, 'name': name, 'replying': replying});

void main() {
  test('the words match the web', () {
    expect(ticketViewersText(const []), '');
    expect(
      ticketViewersText([_person('Ravi')]),
      'Ravi is also looking at this ticket.',
    );
    expect(
      ticketViewersText([_person('Ravi', replying: true)]),
      'Ravi is replying to this ticket.',
    );
    expect(
      ticketViewersText([_person('Ravi', replying: true), _person('Priya')]),
      'Ravi is replying. Priya is also looking at this ticket.',
    );
    expect(
      ticketViewersText([for (final n in 'ABCD'.split('')) _person(n)]),
      'A, B and 2 others are also looking at this ticket.',
    );
  });

  late _Tickets tickets;
  setUp(() => tickets = _Tickets());

  Future<void> show(WidgetTester tester, {bool replying = false}) =>
      tester.pumpWidget(
        ProviderScope(
          overrides: [ticketsProvider.overrideWith(() => tickets)],
          child: MaterialApp(
            theme: AppTheme.light,
            home: Scaffold(
              body: TicketViewersBar(ticketId: 't1', replying: replying),
            ),
          ),
        ),
      );

  testWidgets('asks on opening and every 20 seconds', (tester) async {
    await show(tester);
    await tester.pump();
    expect(tickets.said, [false]);
    expect(find.byType(Text), findsNothing);

    tickets.viewers = [_person('Ravi', replying: true)];
    await tester.pump(const Duration(seconds: 20));
    await tester.pump();
    expect(find.text('Ravi is replying to this ticket.'), findsOneWidget);

    tickets.viewers = const [];
    await tester.pump(const Duration(seconds: 20));
    await tester.pump();
    expect(find.byType(Text), findsNothing);
  });

  testWidgets('says so at once when a reply is started', (tester) async {
    await show(tester);
    await show(tester, replying: true);
    expect(tickets.said, [false, true]);
  });

  testWidgets('leaves in the background, returns on resume, leaves on close', (
    tester,
  ) async {
    await show(tester);
    final states = [
      AppLifecycleState.inactive,
      AppLifecycleState.hidden,
      AppLifecycleState.paused,
    ];
    for (final s in states) {
      tester.binding.handleAppLifecycleStateChanged(s);
    }
    expect(tickets.left, 1);
    await tester.pump(const Duration(minutes: 1));
    expect(tickets.said, [false]);

    for (final s in [...states.reversed.skip(1), AppLifecycleState.resumed]) {
      tester.binding.handleAppLifecycleStateChanged(s);
    }
    expect(tickets.said, [false, false]);

    await tester.pumpWidget(const SizedBox());
    expect(tickets.left, 2);
  });
}
