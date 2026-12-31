import 'package:bottle_crm/core/theme/theme.dart';
import 'package:bottle_crm/widgets/common/export_csv_button.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  Future<void> show(WidgetTester tester, {VoidCallback? onImport}) =>
      tester.pumpWidget(
        MaterialApp(
          theme: AppTheme.light,
          home: Scaffold(
            appBar: AppBar(
              actions: [
                ExportCsvButton(
                  endpoint: '/x',
                  filePrefix: 'deals',
                  query: () async => {},
                  onImport: onImport,
                ),
              ],
            ),
          ),
        ),
      );

  testWidgets('without an import it is a plain export button', (tester) async {
    await show(tester);
    expect(find.byTooltip('Export CSV'), findsOneWidget);
    expect(find.byTooltip('Import or export'), findsNothing);
  });

  testWidgets('with an import it is a menu of both', (tester) async {
    var imports = 0;
    await show(tester, onImport: () => imports++);
    await tester.tap(find.byTooltip('Import or export'));
    await tester.pumpAndSettle();
    expect(find.text('Export CSV'), findsOneWidget);
    await tester.tap(find.text('Import from a spreadsheet'));
    await tester.pumpAndSettle();
    expect(imports, 1);
  });
}
