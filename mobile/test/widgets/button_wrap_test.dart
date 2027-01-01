import 'dart:io';

import 'package:bottle_crm/core/theme/theme.dart';
import 'package:bottle_crm/widgets/common/button_wrap.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  testWidgets('themed buttons share a line', (tester) async {
    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.light,
        home: Scaffold(
          body: ButtonWrap(
            children: [
              TextButton(onPressed: () {}, child: const Text('Edit')),
              OutlinedButton(
                onPressed: () {},
                style: OutlinedButton.styleFrom(foregroundColor: Colors.red),
                child: const Text('Delete'),
              ),
              ElevatedButton(onPressed: () {}, child: const Text('Send')),
            ],
          ),
        ),
      ),
    );
    final edit = tester.getRect(find.byType(TextButton));
    final delete = tester.getRect(find.byType(OutlinedButton));
    final send = tester.getRect(find.byType(ElevatedButton));
    expect(edit.overlaps(delete), isFalse);
    expect(delete.center.dy, closeTo(edit.center.dy, 1));
    expect(send.center.dy, closeTo(edit.center.dy, 1));
  });

  test('no plain Wrap holds a button that takes the whole line', () {
    final bad = <String>[];
    for (final f in Directory(
      'lib',
    ).listSync(recursive: true).whereType<File>()) {
      if (!f.path.endsWith('.dart')) continue;
      final source = f.readAsStringSync();
      for (final wrap in RegExp(r'\bWrap\(').allMatches(source)) {
        final inside = _call(source, wrap.end);
        for (final b in RegExp(
          r'\b(TextButton|OutlinedButton|ElevatedButton)(\.icon)?\(',
        ).allMatches(inside)) {
          if (!_call(inside, b.end).contains('inimumSize')) bad.add(f.path);
        }
      }
    }
    expect(bad, isEmpty, reason: 'use ButtonWrap');
  });
}

/// The arguments of a call, from just after its opening bracket.
String _call(String source, int start) {
  var depth = 1, i = start;
  while (depth > 0 && i < source.length) {
    if (source[i] == '(') depth++;
    if (source[i] == ')') depth--;
    i++;
  }
  return source.substring(start, i);
}
