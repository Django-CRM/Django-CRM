import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../config/api_config.dart';
import '../data/api/schema.g.dart' as api;
import '../data/models/report.dart';
import '../services/api_service.dart';
import 'saved_views_provider.dart' show firstSentence;

/// Custom reports. Who may see, change or delete one is the server's answer:
/// a private report of somebody else is a 404, a refused change a 403.

/// The report was deleted, made private, or its list was switched off. Asking
/// again cannot help, so a screen offers no retry for it.
class ReportGone implements Exception {
  const ReportGone();
}

const reportGoneMessage =
    'It may have been deleted, stopped being shared, or belong to a list that '
    'is switched off.';

Future<Map<String, dynamic>> _read(
  String url,
  String fallback, {
  bool one = false,
}) async {
  final response = await ApiService().get(url);
  final data = response.data;
  if (response.success && data != null) return data;
  if (response.statusCode == 404) {
    if (one) throw const ReportGone();
    throw Exception('This server does not have reports yet.');
  }
  throw Exception(response.message ?? fallback);
}

// All autoDispose, so nothing outlives a sign-out or an org switch, and none
// retries by itself: a failure shows at once with its own button.

/// The caller's own reports and the shared ones, by name.
final reportsProvider = FutureProvider.autoDispose<List<SavedReport>>((
  ref,
) async {
  final data = await _read(ApiConfig.reports, 'Could not load the reports.');
  return [
    for (final r
        in api.ReportListResponse.fromJson(data).reports ??
            const <api.SavedReport>[])
      SavedReport.fromJson(r.json),
  ];
}, retry: (_, _) => null);

/// The lists a report can be made from, with what each groups by and adds up.
final reportOptionsProvider = FutureProvider.autoDispose<List<ReportList>>((
  ref,
) async {
  final data = await _read(
    ApiConfig.reportOptions,
    'Could not load what a report can show.',
  );
  return [
    for (final l
        in api.ReportOptions.fromJson(data).lists ?? const <api.ReportList>[])
      ReportList.fromJson(l.json),
  ];
}, retry: (_, _) => null);

final reportProvider = FutureProvider.autoDispose.family<SavedReport, String>(
  (ref, id) async => SavedReport.fromJson(
    await _read(ApiConfig.report(id), 'Could not load this report.', one: true),
  ),
  retry: (_, _) => null,
);

final reportDataProvider = FutureProvider.autoDispose
    .family<ReportData, String>(
      (ref, id) async => ReportData.fromJson(
        await _read(
          ApiConfig.reportData(id),
          'Could not load the figures.',
          one: true,
        ),
      ),
      retry: (_, _) => null,
    );

/// The caller's own dashboards and the shared ones, by name, and how many
/// reports one holds.
final reportDashboardsProvider =
    FutureProvider.autoDispose<({List<ReportDashboard> rows, int most})>((
      ref,
    ) async {
      final data = api.ReportDashboardListResponse.fromJson(
        await _read(
          ApiConfig.reportDashboards,
          'Could not load the dashboards.',
        ),
      );
      return (
        rows: [
          for (final d in data.dashboards ?? const <api.ReportDashboard>[])
            ReportDashboard.fromJson(d.json),
        ],
        most: data.reportLimit ?? 0,
      );
    }, retry: (_, _) => null);

final reportDashboardProvider = FutureProvider.autoDispose
    .family<ReportDashboard, String>(
      (ref, id) async => ReportDashboard.fromJson(
        await _read(
          ApiConfig.reportDashboard(id),
          'Could not load this dashboard.',
          one: true,
        ),
      ),
      retry: (_, _) => null,
    );

/// The writes, and the preview. Each answers a result or the sentence to show.
class ReportsApi {
  final ApiService _api = ApiService();

  Future<({ReportData? data, String? error})> preview(ReportQuestion q) async {
    final response = await _api.post(ApiConfig.reportPreview, q.toJson());
    final data = response.data;
    if (response.success && data != null) {
      return (data: ReportData.fromJson(data), error: null);
    }
    return (data: null, error: _refusal(response, 'Could not work it out.'));
  }

  /// Saves a new report, or changes [id] when given.
  Future<({SavedReport? report, String? error})> save({
    String? id,
    required String name,
    required bool isShared,
    required ReportQuestion question,
  }) async {
    final own = {'name': name.trim(), 'is_shared': isShared};
    final response = id == null
        ? await _api.post(ApiConfig.reports, {...own, ...question.toJson()})
        : await _api.patch(ApiConfig.report(id), {
            ...own,
            ...question.changeableJson,
          });
    final data = response.data;
    if (response.success && data != null) {
      return (report: SavedReport.fromJson(data), error: null);
    }
    return (
      report: null,
      error: _refusal(response, 'Could not save the report.'),
    );
  }

  /// Null once deleted.
  Future<String?> delete(String id) async {
    final response = await _api.delete(ApiConfig.report(id));
    return response.success
        ? null
        : _refusal(response, 'Could not delete the report.');
  }

  /// Saves a new dashboard, or changes [id] when given.
  Future<({ReportDashboard? dashboard, String? error})> saveDashboard({
    String? id,
    required String name,
    required bool isShared,
    required List<String> reports,
  }) async {
    final body = {
      'name': name.trim(),
      'is_shared': isShared,
      'reports': reports,
    };
    final response = id == null
        ? await _api.post(ApiConfig.reportDashboards, body)
        : await _api.patch(ApiConfig.reportDashboard(id), body);
    final data = response.data;
    if (response.success && data != null) {
      return (dashboard: ReportDashboard.fromJson(data), error: null);
    }
    return (
      dashboard: null,
      error: _refusal(
        response,
        'Could not save the dashboard.',
        what: 'dashboard',
      ),
    );
  }

  /// Null once deleted.
  Future<String?> deleteDashboard(String id) async {
    final response = await _api.delete(ApiConfig.reportDashboard(id));
    return response.success
        ? null
        : _refusal(
            response,
            'Could not delete the dashboard.',
            what: 'dashboard',
          );
  }

  String _refusal(
    ApiResponse<Map<String, dynamic>> response,
    String fallback, {
    String what = 'report',
  }) {
    if (response.statusCode == 404) return 'This $what no longer exists.';
    return firstSentence(response.data) ?? response.message ?? fallback;
  }
}
