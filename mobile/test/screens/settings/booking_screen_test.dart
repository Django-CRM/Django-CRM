import 'package:bottle_crm/core/theme/theme.dart';
import 'package:bottle_crm/data/api/enterprise_schema.g.dart' as enterprise;
import 'package:bottle_crm/data/models/org_settings.dart';
import 'package:bottle_crm/providers/booking_provider.dart';
import 'package:bottle_crm/providers/settings_provider.dart';
import 'package:bottle_crm/screens/settings/booking_screen.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

const _url = 'https://app.example.com/book/a-rather-long-name-here-abcdefgh';

Map<String, dynamic> _page({
  bool available = true,
  bool exists = true,
  bool calendar = false,
}) => {
  'available': available,
  'exists': exists,
  'url': exists ? _url : '',
  'is_active': true,
  'duration_minutes': 30,
  'gap_minutes': 0,
  'notice_hours': 5,
  'days_ahead': 30,
  'timezone': 'Asia/Kolkata',
  'message': '',
  'location': 'Phone',
  'has_calendar': calendar,
  'calendar_error': calendar ? 'That address did not answer.' : '',
  'hours': [
    for (var n = 0; n < 7; n++)
      n < 5
          ? {'open': '09:00', 'close': '17:00'}
          : {'open': null, 'close': null},
  ],
};

const _meeting = {
  'id': 'b1',
  'starts_at': '2027-01-05T09:00:00Z',
  'ends_at': '2027-01-05T09:30:00Z',
  'status': 'booked',
  'guest_name': 'David Lee With A Long Family Name',
  'guest_email': 'david.lee.long.address@buyer.example.com',
  'guest_phone': '+1 555 0100',
  'note': 'About pricing',
  'can_cancel': true,
};

class _Fake extends BookingRepository {
  _Fake(this.page, {this.upcoming = const [], this.problem});

  final Map<String, dynamic> page;
  final List<Map<String, dynamic>> upcoming;
  final String? problem;
  final List<Map<String, dynamic>> saved = [];
  final List<String> cancelled = [];
  int newLinks = 0;

  @override
  Future<BookingData> load() async => (
    page: enterprise.BookingPage.fromJson(page),
    past: const <enterprise.Booking>[],
    upcoming: [for (final b in upcoming) enterprise.Booking.fromJson(b)],
  );

  @override
  Future<String?> save(Map<String, dynamic> settings) async {
    saved.add(settings);
    return problem;
  }

  @override
  Future<String?> newLink() async {
    newLinks++;
    return problem;
  }

  @override
  Future<String?> cancel(String id) async {
    cancelled.add(id);
    return problem;
  }
}

void main() {
  Future<void> pump(WidgetTester tester, _Fake fake) async {
    tester.view.devicePixelRatio = 1;
    tester.view.physicalSize = const Size(390, 844);
    tester.platformDispatcher.textScaleFactorTestValue = 1.3;
    addTearDown(tester.view.reset);
    addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          bookingRepositoryProvider.overrideWithValue(fake),
          orgTimezonesProvider.overrideWith(
            (_) async => const [TimezoneOption(name: 'UTC', offsetMinutes: 0)],
          ),
        ],
        child: MaterialApp(theme: AppTheme.light, home: const BookingScreen()),
      ),
    );
    await tester.pumpAndSettle();
  }

  Future<void> tap(WidgetTester tester, String text) async {
    await tester.ensureVisible(find.text(text).last);
    await tester.pumpAndSettle();
    await tester.tap(find.text(text).last);
    await tester.pumpAndSettle();
  }

  testWidgets('a plan without it offers nothing to set up or buy', (
    tester,
  ) async {
    await pump(tester, _Fake(_page(available: false, exists: false)));
    expect(find.textContaining('does not include'), findsOneWidget);
    expect(find.text('Set up my link'), findsNothing);
  });

  testWidgets('setting it up sends every setting and keeps odd values', (
    tester,
  ) async {
    final fake = _Fake(_page(exists: false));
    await pump(tester, fake);
    await tap(tester, 'Set up my link');
    await tap(tester, 'Saturday');
    await tap(tester, 'Save');
    expect(tester.takeException(), isNull);
    final sent = fake.saved.single;
    expect(sent['notice_hours'], 5);
    expect(sent['timezone'], 'Asia/Kolkata');
    expect(sent['hours'][5], {'open': '09:00', 'close': '17:00'});
    expect(sent['hours'][6], {'open': null, 'close': null});
    expect(sent.containsKey('calendar_url'), isFalse);
    expect(find.text('Saved'), findsOneWidget);
  });

  testWidgets('a refused save stays open and says why', (tester) async {
    final fake = _Fake(_page(), problem: 'Choose at least one day.');
    await pump(tester, fake);
    await tap(tester, 'Change settings');
    await tap(tester, 'Save');
    expect(find.text('Choose at least one day.'), findsOneWidget);
    expect(find.text('People can book me'), findsOneWidget);
  });

  testWidgets('disconnecting the calendar sends an empty address', (
    tester,
  ) async {
    final fake = _Fake(_page(calendar: true));
    await pump(tester, fake);
    expect(find.textContaining('did not answer'), findsOneWidget);
    await tap(tester, 'Change settings');
    await tap(tester, 'Disconnect my calendar');
    await tap(tester, 'Save');
    expect(fake.saved.single['calendar_url'], '');
  });

  testWidgets('cancelling and replacing the link both ask first', (
    tester,
  ) async {
    final fake = _Fake(_page(), upcoming: [_meeting]);
    await pump(tester, fake);
    expect(tester.takeException(), isNull);
    expect(find.textContaining('David Lee'), findsOneWidget);

    await tap(tester, 'Cancel meeting');
    await tap(tester, 'Keep it');
    expect(fake.cancelled, isEmpty);
    await tap(tester, 'Cancel meeting');
    await tap(tester, 'Cancel meeting');
    expect(fake.cancelled, ['b1']);

    await tap(tester, 'New link');
    await tap(tester, 'Keep it');
    expect(fake.newLinks, 0);
    await tap(tester, 'New link');
    await tap(tester, 'Replace it');
    expect(fake.newLinks, 1);
  });
}
