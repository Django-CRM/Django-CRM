import 'dart:convert';

import 'package:bottle_crm/core/theme/theme.dart';
import 'package:bottle_crm/providers/auth_provider.dart';
import 'package:bottle_crm/services/api_service.dart';
import 'package:bottle_crm/services/attachment_upload.dart';
import 'package:bottle_crm/widgets/common/personal_data_export.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

const _id = '3f2b8c1e-5a4d-4e8b-9c3a-1d2e3f4a5b6c';

Future<List<String>> _pump(
  WidgetTester tester, {
  required String object,
  bool admin = true,
  AttachmentDownloadResult result = const AttachmentDownloadResult(
    success: true,
  ),
}) async {
  final asked = <String>[];
  await tester.pumpWidget(
    ProviderScope(
      overrides: [isOrgAdminProvider.overrideWithValue(admin)],
      child: MaterialApp(
        theme: AppTheme.light,
        home: Scaffold(
          body: PersonalDataExport(
            object: object,
            recordId: _id,
            download: ({required url, required fileName}) async {
              asked.add(url);
              return result;
            },
          ),
        ),
      ),
    ),
  );
  return asked;
}

void main() {
  for (final (object, root) in [('contact', 'contacts'), ('lead', 'leads')]) {
    testWidgets('an admin downloads the data of a $object', (tester) async {
      final asked = await _pump(tester, object: object);
      await tester.tap(find.text('Export personal data'));
      await tester.pumpAndSettle();
      expect(asked.single, endsWith('/$root/$_id/personal-data/'));
      expect(find.byType(SnackBar), findsNothing);
    });
  }

  testWidgets('a failure is told and can be tried again', (tester) async {
    final asked = await _pump(
      tester,
      object: 'contact',
      result: const AttachmentDownloadResult(success: false, error: 'No room.'),
    );
    await tester.tap(find.text('Export personal data'));
    await tester.pump();
    expect(find.text('No room.'), findsOneWidget);
    await tester.tap(find.text('Export personal data'));
    await tester.pump();
    expect(asked, hasLength(2));
  });

  testWidgets('nobody but an admin is offered it', (tester) async {
    await _pump(tester, object: 'contact', admin: false);
    expect(find.text('Export personal data'), findsNothing);
  });

  group('erasing', () {
    late List<http.Request> posts;

    void answer(int status, Map<String, dynamic> body) {
      posts = [];
      ApiService().setClientForTesting(
        MockClient((request) async {
          if (request.method != 'POST') return http.Response('{}', 200);
          posts.add(request);
          return http.Response(jsonEncode(body), status);
        }),
      );
    }

    Future<void> open(WidgetTester tester) async {
      await _pump(tester, object: 'lead');
      await tester.tap(find.text('Erase personal data'));
      await tester.pumpAndSettle();
    }

    testWidgets('needs the word typed, then says what was kept', (
      tester,
    ) async {
      answer(200, {
        'error': false,
        'kept': {'tickets': 2, 'invoices': 1, 'deals': 0},
      });
      await open(tester);
      await tester.enterText(find.byType(TextField), 'erase');
      await tester.pump();
      await tester.tap(find.text('Erase for good'));
      await tester.pumpAndSettle();
      expect(posts, isEmpty);

      await tester.enterText(find.byType(TextField), 'ERASE');
      await tester.pump();
      await tester.tap(find.text('Erase for good'));
      await tester.pumpAndSettle();
      expect(posts.single.url.path, endsWith('/leads/$_id/personal-data/'));
      expect(jsonDecode(posts.single.body), {'confirm': 'ERASE'});
      expect(find.text('Kept: 2 emptied tickets, 1 invoice.'), findsOneWidget);
    });

    testWidgets('a refusal is told', (tester) async {
      answer(400, {'error': true, 'message': 'Stop it first.'});
      await open(tester);
      await tester.enterText(find.byType(TextField), 'ERASE');
      await tester.pump();
      await tester.tap(find.text('Erase for good'));
      await tester.pumpAndSettle();
      expect(find.text('Stop it first.'), findsOneWidget);
      expect(find.text('This person was erased'), findsNothing);
    });

    testWidgets('cancelling sends nothing', (tester) async {
      answer(200, {});
      await open(tester);
      await tester.tap(find.text('Cancel'));
      await tester.pumpAndSettle();
      expect(posts, isEmpty);
    });
  });
}
