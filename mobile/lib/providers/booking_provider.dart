import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../config/api_config.dart';
import '../data/api/enterprise_schema.g.dart' as enterprise;
import '../services/api_service.dart';
import 'auth_provider.dart';

/// Your booking link, the meetings ahead and the ones behind.
typedef BookingData = ({
  enterprise.BookingPage page,
  List<enterprise.Booking> past,
  List<enterprise.Booking> upcoming,
});

/// Calls to `/api/bookings/` (hosted only), which answers only for the caller.
class BookingRepository {
  BookingRepository({ApiService? api}) : _api = api ?? ApiService();

  final ApiService _api;

  Future<BookingData> load() async {
    final answers = await Future.wait([
      _api.get(ApiConfig.bookingPage),
      _api.get(ApiConfig.bookings),
      _api.get('${ApiConfig.bookings}?past=true'),
    ]);
    for (final answer in answers) {
      if (!answer.success || answer.data == null) {
        throw Exception(answer.message ?? 'Could not load your booking link.');
      }
    }
    List<enterprise.Booking> rows(int n) =>
        enterprise.BookingListResponse.fromJson(answers[n].data!).bookings ??
        const [];
    return (
      page: enterprise.BookingPage.fromJson(answers[0].data!),
      past: rows(2),
      upcoming: rows(1),
    );
  }

  /// Each returns null once done, or the sentence to show.
  Future<String?> save(Map<String, dynamic> settings) async =>
      _problem(await _api.put(ApiConfig.bookingPage, settings));

  Future<String?> newLink() async =>
      _problem(await _api.post(ApiConfig.bookingNewLink, const {}));

  Future<String?> cancel(String id) async =>
      _problem(await _api.post(ApiConfig.bookingCancel(id), const {}));

  String? _problem(ApiResponse<Map<String, dynamic>> answer) =>
      answer.success ? null : answer.message ?? 'That did not work. Try again.';
}

final bookingRepositoryProvider = Provider<BookingRepository>(
  (ref) => BookingRepository(),
);

final bookingProvider = FutureProvider.autoDispose<BookingData>((ref) {
  ref.watch(selectedOrgProvider.select((org) => org?.id));
  return ref.watch(bookingRepositoryProvider).load();
}, retry: (_, _) => null);
