import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../config/api_config.dart';
import '../data/api/schema.g.dart' as api;
import '../services/api_service.dart';
import 'auth_provider.dart';

/// Entries per page, the same as the web.
const int recycleBinPageSize = 25;

/// One page of the bin, by offset.
final recycleBinProvider = FutureProvider.autoDispose
    .family<api.RecycleBinListResponse, int>((ref, offset) async {
      ref.watch(selectedOrgProvider.select((o) => o?.id));
      final response = await ApiService().get(
        ApiConfig.recycleBin,
        queryParams: {'limit': '$recycleBinPageSize', 'offset': '$offset'},
      );
      final data = response.data;
      if (!response.success || data == null) {
        throw Exception(response.message ?? 'Could not load the recycle bin');
      }
      return api.RecycleBinListResponse.fromJson(data);
    }, retry: (_, _) => null);

typedef BinRestore = ({api.RecycleBinRestoreResponse? restored, String? error});

class RecycleBinApi {
  RecycleBinApi([ApiService? api]) : _api = api ?? ApiService();

  final ApiService _api;

  static const _gone = 'This is no longer in the recycle bin.';

  Future<BinRestore> restore(String id) async {
    final r = await _api.post(
      '${ApiConfig.recycleBinEntry(id)}restore/',
      const {},
    );
    final data = r.data;
    if (r.success && data != null) {
      return (
        restored: api.RecycleBinRestoreResponse.fromJson(data),
        error: null,
      );
    }
    return (
      restored: null,
      error: r.statusCode == 404 ? _gone : r.message ?? 'Could not restore it.',
    );
  }

  /// Null when it was deleted for good, else why not.
  Future<String?> delete(String id) async {
    final r = await _api.delete(ApiConfig.recycleBinEntry(id));
    if (r.success) return null;
    return r.statusCode == 404 ? _gone : r.message ?? 'Could not delete it.';
  }
}

final recycleBinApiProvider = Provider<RecycleBinApi>((ref) => RecycleBinApi());
