import 'dart:ui' show Color;

import 'package:bottle_crm/core/theme/app_colors.dart';
import 'package:bottle_crm/data/models/tag.dart';
import 'package:flutter_test/flutter_test.dart';

/// The eighteen names `Tags.COLOR_CHOICES` allows in the backend.
const backendColorNames = [
  'gray',
  'red',
  'orange',
  'amber',
  'yellow',
  'lime',
  'green',
  'emerald',
  'teal',
  'cyan',
  'sky',
  'blue',
  'indigo',
  'violet',
  'purple',
  'fuchsia',
  'pink',
  'rose',
];

void main() {
  test('maps every color name the backend allows', () {
    for (final name in backendColorNames) {
      expect(tagColor(name), isA<Color>(), reason: name);
    }
  });

  test('draws teal as teal, not gray', () {
    expect(tagColor('teal'), AppColors.teal500);
  });

  test('reads the name case-insensitively', () {
    expect(tagColor('TEAL'), tagColor('teal'));
  });

  test('falls back to gray for a name it does not know', () {
    expect(tagColor('chartreuse'), AppColors.gray400);
  });
}
