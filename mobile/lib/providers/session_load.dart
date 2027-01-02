// An extension reads the notifier's own `state` and `ref` as the class would.
// ignore_for_file: invalid_use_of_protected_member, invalid_use_of_visible_for_testing_member
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../services/api_service.dart';

extension SessionLoad<T> on AsyncNotifier<T> {
  /// Sets [state] to what [load] answers, or to its error. An answer that
  /// arrives after an organization switch or a sign-out is dropped: it holds
  /// the rows of the session that ended.
  Future<void> loadState(Future<T> Function() load) async {
    final session = ApiService().session;
    final next = await AsyncValue.guard(load);
    if (!ref.mounted || ApiService().session != session) return;
    state = next;
  }
}
