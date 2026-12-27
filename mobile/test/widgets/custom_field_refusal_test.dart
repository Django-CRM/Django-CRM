import 'package:bottle_crm/core/theme/theme.dart';
import 'package:bottle_crm/data/models/custom_field_definition.dart';
import 'package:bottle_crm/data/models/lookup_models.dart';
import 'package:bottle_crm/data/models/ticket.dart';
import 'package:bottle_crm/providers/lookup_provider.dart';
import 'package:bottle_crm/providers/tasks_provider.dart';
import 'package:bottle_crm/providers/tickets_provider.dart';
import 'package:bottle_crm/screens/tasks/task_form_screen.dart';
import 'package:bottle_crm/screens/tickets/ticket_form_screen.dart';
import 'package:bottle_crm/widgets/common/common.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

/// A refused save answers `errors.custom_fields` with one entry per field key.
/// The task and ticket forms show each message under its field, as the web
/// does, and drop it once that field is edited. The save's own message still
/// shows, so a refusal with nothing to place beside a field reads as before.
void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  List<CustomFieldDefinition> definitions(String target) => [
    CustomFieldDefinition(
      id: '1',
      targetModel: target,
      key: 'budget',
      label: 'Budget',
      fieldType: CustomFieldType.text,
    ),
    CustomFieldDefinition(
      id: '2',
      targetModel: target,
      key: 'region',
      label: 'Region',
      fieldType: CustomFieldType.text,
    ),
  ];

  Map<String, dynamic> refusedWith(Map<String, dynamic> errors) => {
    'error': true,
    'errors': errors,
  };

  group('customFieldRefusal', () {
    final defs = definitions('Task');

    test('labels each message for a field the form has', () {
      final body = refusedWith({
        'custom_fields': {
          'budget': 'is required',
          'region': ['must be one of', "['EU', 'US']"],
        },
      });
      expect(customFieldRefusal(body, defs), {
        'budget': 'Budget is required',
        'region': "Region must be one of ['EU', 'US']",
      });
    });

    test('leaves out a key with no field, and any other refusal', () {
      expect(
        customFieldRefusal(
          refusedWith({
            'custom_fields': {'gone': 'is required'},
          }),
          defs,
        ),
        isEmpty,
      );
      expect(
        customFieldRefusal(
          refusedWith({
            'title': ['This field is required.'],
          }),
          defs,
        ),
        isEmpty,
      );
      expect(
        customFieldRefusal(
          refusedWith({'custom_fields': 'must be an object'}),
          defs,
        ),
        isEmpty,
      );
      expect(customFieldRefusal(null, defs), isEmpty);
    });

    test('withoutEditedFields keeps only the untouched fields', () {
      expect(
        withoutEditedFields(
          {'budget': 'Budget is required', 'region': 'Region is required'},
          {'budget': null, 'region': null},
          {'budget': '10', 'region': null},
        ),
        {'region': 'Region is required'},
      );
    });
  });

  Finder input(String label) => find.descendant(
    of: find.widgetWithText(FloatingLabelInput, label),
    matching: find.byType(TextField),
  );

  group('the task form', () {
    Future<void> saveRefused(
      WidgetTester tester,
      Map<String, dynamic> errors,
      String message,
    ) async {
      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            tasksProvider.overrideWith(
              () => _RefusedTasks(refusedWith(errors), message),
            ),
            customFieldDefinitionsProvider(
              'Task',
            ).overrideWith((ref) async => definitions('Task')),
          ],
          child: MaterialApp(
            theme: AppTheme.light,
            home: const TaskFormScreen(),
          ),
        ),
      );
      await tester.pumpAndSettle();
      await tester.enterText(find.byType(TextFormField).first, 'Call back');
      final button = find.text('Create Task');
      await tester.ensureVisible(button);
      await tester.tap(button);
      await tester.pumpAndSettle();
    }

    testWidgets('shows each custom field error under its field', (
      tester,
    ) async {
      await saveRefused(tester, {
        'custom_fields': {'budget': 'is required', 'region': 'is required'},
      }, 'Budget: is required\nRegion: is required');

      expect(find.text('Budget is required'), findsOneWidget);
      expect(find.text('Region is required'), findsOneWidget);
      // The save's own message still shows, as it did before.
      expect(
        find.text('Budget: is required\nRegion: is required'),
        findsOneWidget,
      );

      await tester.ensureVisible(input('Budget'));
      await tester.enterText(input('Budget'), '100');
      await tester.pumpAndSettle();

      expect(find.text('Budget is required'), findsNothing);
      expect(find.text('Region is required'), findsOneWidget);
    });

    testWidgets('a refusal with no custom field error shows only the message', (
      tester,
    ) async {
      await saveRefused(tester, {
        'title': ['Title is taken.'],
        'custom_fields': {'gone': 'is required'},
      }, 'Title: Title is taken.');

      expect(find.text('Title: Title is taken.'), findsOneWidget);
      expect(find.textContaining('is required'), findsNothing);
    });
  });

  group('the ticket form', () {
    testWidgets('shows a custom field error under its field', (tester) async {
      final notifier = _RefusedTickets(
        refusedWith({
          'custom_fields': {'region': 'is required'},
        }),
      );
      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            ticketsProvider.overrideWith(() => notifier),
            usersProvider.overrideWithValue(const []),
            tagsProvider.overrideWithValue(const []),
            contactOptionsProvider.overrideWithValue(const []),
            accountOptionsProvider.overrideWithValue(const [
              AccountLookup(id: 'a1', name: 'Acme'),
            ]),
            customFieldDefinitionsProvider(
              'Case',
            ).overrideWith((ref) async => definitions('Case')),
          ],
          child: MaterialApp(
            theme: AppTheme.light,
            home: const TicketFormScreen(ticketId: 't1'),
          ),
        ),
      );
      await tester.pumpAndSettle();

      final button = find.text('Update Ticket');
      await tester.ensureVisible(button);
      await tester.tap(button);
      await tester.pumpAndSettle();

      expect(find.text('Region is required'), findsOneWidget);
      expect(find.text('Budget is required'), findsNothing);

      await tester.ensureVisible(input('Region'));
      await tester.enterText(input('Region'), 'EU');
      await tester.pumpAndSettle();
      expect(find.text('Region is required'), findsNothing);
    });
  });
}

class _RefusedTasks extends TasksNotifier {
  _RefusedTasks(this.body, this.message);

  final Map<String, dynamic> body;
  final String message;

  @override
  Future<ApiResponse<Map<String, dynamic>>> createTask(
    Map<String, dynamic> data,
  ) async => ApiResponse(
    success: false,
    data: body,
    message: message,
    statusCode: 400,
  );
}

class _RefusedTickets extends TicketsNotifier {
  _RefusedTickets(this.body);

  final Map<String, dynamic> body;

  @override
  Future<TicketsListData> build() async =>
      const TicketsListData(tickets: [], totalCount: 0, hasMore: false);

  @override
  Future<Ticket?> getTicketById(String id) async => Ticket(
    id: id,
    name: 'Printer on fire',
    status: TicketStatus.newStatus,
    priority: TicketPriority.normal,
    ticketType: TicketType.question,
    accountId: 'a1',
    createdAt: DateTime(2026, 5, 1),
  );

  @override
  Future<ApiResponse<Map<String, dynamic>>> updateTicket(
    String id,
    Map<String, dynamic> ticketData,
  ) async => ApiResponse(
    success: false,
    data: body,
    message: 'Region: is required',
    statusCode: 400,
  );
}
