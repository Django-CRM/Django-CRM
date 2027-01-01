import 'package:bottle_crm/core/theme/theme.dart';
import 'package:bottle_crm/data/models/contact.dart';
import 'package:bottle_crm/providers/auth_provider.dart';
import 'package:bottle_crm/providers/contacts_provider.dart';
import 'package:bottle_crm/providers/duplicates_provider.dart';
import 'package:bottle_crm/screens/contacts/contact_detail_screen.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

class _NoDuplicates extends DuplicatesApi {
  @override
  Future<RecordDuplicates> forRecord(DuplicateModule module, String id) async =>
      const RecordDuplicates();
}

class _Contacts extends ContactsNotifier {
  _Contacts({required this.mayUnblock});
  final bool mayUnblock;
  bool blocked = true;

  @override
  Future<ContactsListData> build() async => const ContactsListData();

  @override
  Future<Contact?> getContact(String id, {void Function()? onNotFound}) async =>
      Contact.fromJson(
        {'id': id, 'first_name': 'Pat', 'email': 'pat@example.com'},
        emailBlocked: blocked ? 'undeliverable' : null,
        canUnblockEmail: blocked && mayUnblock,
      );

  @override
  Future<String?> unblockEmail(String id) async {
    blocked = false;
    return null;
  }
}

void main() {
  Future<void> open(WidgetTester tester, {required bool mayUnblock}) async {
    tester.view.devicePixelRatio = 3;
    tester.view.physicalSize = const Size(390 * 3, 2400 * 3);
    addTearDown(tester.view.reset);
    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          contactsProvider.overrideWith(
            () => _Contacts(mayUnblock: mayUnblock),
          ),
          duplicatesApiProvider.overrideWithValue(_NoDuplicates()),
          isOrgAdminProvider.overrideWithValue(mayUnblock),
          currentUserProvider.overrideWithValue(null),
        ],
        child: MaterialApp(
          theme: AppTheme.light,
          home: const ContactDetailScreen(contactId: 'c1'),
        ),
      ),
    );
    await tester.pumpAndSettle();
  }

  testWidgets('an admin has a bounced address tried again', (tester) async {
    await open(tester, mayUnblock: true);
    expect(find.textContaining('does not reach'), findsOneWidget);
    await tester.tap(find.text('Try this email again'));
    await tester.pumpAndSettle();
    expect(tester.takeException(), isNull);
    expect(find.textContaining('does not reach'), findsNothing);
    expect(find.text('Try this email again'), findsNothing);
  });

  testWidgets('a member is told, and offered nothing', (tester) async {
    await open(tester, mayUnblock: false);
    expect(find.textContaining('does not reach'), findsOneWidget);
    expect(find.text('Try this email again'), findsNothing);
  });
}
