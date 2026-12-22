import 'package:bottle_crm/core/theme/theme.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  // Every name in the backend's `Tags.COLOR_CHOICES` except gray, which is
  // also the fallback.
  const names = [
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

  for (final name in names) {
    test('$name does not fall back to gray', () {
      expect(tagColor(name), isNot(AppColors.gray400));
    });
  }

  test('gray and unknown names are gray', () {
    expect(tagColor('gray'), AppColors.gray400);
    expect(tagColor('not-a-color'), AppColors.gray400);
  });

  test('the name is matched whatever its case', () {
    expect(tagColor('TEAL'), AppColors.teal500);
  });
}
