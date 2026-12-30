import 'dart:io';

import 'package:flutter_test/flutter_test.dart';

/// A sheet that can fill the screen draws its title under the phone's clock
/// unless it asks for the safe area.
void main() {
  test('every tall sheet stays clear of the status bar', () {
    final missing = <String>[];
    for (final file in Directory('lib').listSync(recursive: true)) {
      if (file is! File || !file.path.endsWith('.dart')) continue;
      final source = file.readAsStringSync();
      for (final call in RegExp(
        r'showModalBottomSheet(<[^(]*>)?\(',
      ).allMatches(source)) {
        var end = call.end;
        for (var depth = 1; depth > 0; end++) {
          if (source[end] == '(') depth++;
          if (source[end] == ')') depth--;
        }
        final body = source.substring(call.start, end);
        if (body.contains('isScrollControlled: true') &&
            !body.contains('useSafeArea: true')) {
          final line = '\n'.allMatches(source.substring(0, call.start)).length;
          missing.add('${file.path}:${line + 1}');
        }
      }
    }
    expect(missing, isEmpty);
  });
}
