import 'dart:convert';

import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

/// A server with custom reports, for the provider and screen tests. Each reply
/// can be swapped; every request sent is kept.
class FakeReportsServer {
  static const id = '11111111-1111-4111-8111-111111111111';
  static const dashboardId = '55555555-5555-4555-8555-555555555555';
  static const ada = '22222222-2222-4222-8222-222222222222';
  static const campaign = '33333333-3333-4333-8333-333333333333';

  List<Map<String, Object?>> reports = [report()];
  List<Map<String, Object?>> lists = [leads, deals, tickets, accounts];
  Map<String, Object?> data = counted;

  /// By report id, instead of [data].
  final Map<String, Map<String, Object?>> dataFor = {};
  List<Map<String, Object?>> dashboards = [];

  /// `METHOD path-suffix` to the status and body answered instead.
  final Map<String, (int, Object?)> refusals = {};
  final List<http.Request> sent = [];

  Iterable<http.Request> to(String method, String suffix) =>
      sent.where((r) => r.method == method && r.url.path.endsWith(suffix));

  Map<String, dynamic> bodyOf(http.Request request) =>
      jsonDecode(request.body) as Map<String, dynamic>;

  late final client = MockClient((request) async {
    sent.add(request);
    final path = request.url.path;
    for (final MapEntry(:key, :value) in refusals.entries) {
      final [method, suffix] = key.split(' ');
      if (request.method == method && path.endsWith(suffix)) {
        return _json(value.$2, value.$1);
      }
    }
    if (path.endsWith('/reports/options/')) return _json({'lists': lists});
    if (path.endsWith('/reports/dashboards/')) {
      return request.method == 'POST'
          ? _json(dashboard(), 201)
          : _json({'dashboards': dashboards, 'limit': 50, 'report_limit': 3});
    }
    if (path.contains('/reports/dashboards/')) {
      return request.method == 'DELETE'
          ? http.Response('', 204)
          : _json(dashboards.first);
    }
    for (final MapEntry(:key, :value) in dataFor.entries) {
      if (path.endsWith('/$key/data/')) return _json(value);
    }
    if (path.endsWith('/reports/preview/') || path.endsWith('/data/')) {
      return _json(data);
    }
    if (path.endsWith('/export/')) {
      return http.Response('Status,Records\r\nNew,3\r\n', 200);
    }
    if (path.endsWith('/api/reports/')) {
      return request.method == 'POST'
          ? _json({...report(), ...bodyOf(request)}, 201)
          : _json({'reports': reports, 'limit': 100});
    }
    if (path.contains('/api/reports/')) {
      return switch (request.method) {
        'DELETE' => http.Response('', 204),
        'PATCH' => _json({...reports.first, ...bodyOf(request)}),
        _ => _json(reports.first),
      };
    }
    if (path.endsWith('/users/get-teams-and-users/')) {
      return _json({'teams': [], 'profiles': []});
    }
    return _json({'detail': 'Not faked: $path'}, 500);
  });

  static http.Response _json(Object? body, [int status = 200]) => http.Response(
    jsonEncode(body),
    status,
    headers: {'content-type': 'application/json; charset=utf-8'},
  );

  static Map<String, Object?> report({
    String name = 'Leads by status',
    String module = 'leads',
    Map<String, List<String>> filters = const {},
    List<String> groupBy = const ['status'],
    String measure = 'count',
    String amount = '',
    String display = 'table',
    bool shared = false,
    bool mine = true,
    bool canDelete = true,
    String owner = 'Ada Lovelace',
  }) => {
    'id': id,
    'name': name,
    'module': module,
    'filters': filters,
    'group_by': groupBy,
    'measure': measure,
    'amount_field': amount,
    'display': display,
    'is_shared': shared,
    'owner_name': owner,
    'is_mine': mine,
    'can_delete': canDelete,
    'created_at': '2026-12-30T06:45:00Z',
    'updated_at': '2026-12-30T06:45:00Z',
  };

  static Map<String, Object?> dashboard({
    List<Map<String, Object?>>? reports,
    bool mine = true,
    bool shared = false,
  }) => {
    'id': dashboardId,
    'name': 'Monday',
    'reports': reports ?? [report()],
    'is_shared': shared,
    'owner_name': 'Ada Lovelace',
    'is_mine': mine,
    'can_delete': mine,
    'created_at': '2026-12-31T06:45:00Z',
    'updated_at': '2026-12-31T06:45:00Z',
  };

  static Map<String, Object?> _list(
    String module,
    String label,
    Map<String, String> groups, [
    Map<String, String> amounts = const {},
  ]) => {
    'module': module,
    'label': label,
    'group_by': [
      for (final MapEntry(:key, :value) in groups.entries)
        {
          'key': key,
          'label': value,
          'overlapping': key == 'person' || key == 'tag',
          'month': key.endsWith('_month'),
        },
    ],
    'amounts': [
      for (final MapEntry(:key, :value) in amounts.entries)
        {'key': key, 'label': value},
    ],
  };

  static final leads = _list(
    'leads',
    'Leads',
    {'person': 'Assigned to', 'status': 'Status', 'source': 'Source'},
    {'opportunity_amount': 'Opportunity amount'},
  );
  static final deals = _list(
    'opportunities',
    'Deals',
    {
      'person': 'Assigned to',
      'stage': 'Stage',
      'created_month': 'Month created',
    },
    {'amount': 'Amount'},
  );
  static final tickets = _list('cases', 'Tickets', {
    'person': 'Assigned to',
    'status': 'Status',
  });
  static final accounts = _list(
    'accounts',
    'Accounts',
    {'industry': 'Industry'},
    {'annual_revenue': 'Annual revenue'},
  );

  static Map<String, Object?> row(
    List<String> labels,
    String? value, {
    int count = 1,
    String? currency,
  }) => {
    'groups': [
      for (final l in labels) {'value': l.toLowerCase(), 'label': l},
    ],
    'currency': currency,
    'count': count,
    'value': value,
  };

  static final counted = <String, Object?>{
    'groups': [
      {'key': 'status', 'label': 'Status'},
    ],
    'measure': 'count',
    'measure_label': 'Count',
    'rows': [
      row(['Assigned'], '1200', count: 1200),
      row(['Closed'], '300', count: 300),
    ],
    'totals': [
      {'currency': null, 'count': 1500, 'value': '1500'},
    ],
    'overlapping': false,
    'without_amount': 0,
    'truncated': false,
  };

  /// Two groupings, two currencies, and every note.
  static final money = <String, Object?>{
    'groups': [
      {'key': 'person', 'label': 'Assigned to'},
      {'key': 'stage', 'label': 'Stage'},
    ],
    'measure': 'sum',
    'measure_label': 'Total: Amount',
    'rows': [
      row(['Ada Lovelace', 'Won'], '4200.00', count: 3, currency: 'EUR'),
      row(['Ada Lovelace', 'Won'], '1000.00', currency: 'USD'),
      row(['Ada Lovelace', 'Lost'], '-250.00', currency: 'USD'),
      row(['Nobody', 'Won'], '500.00', currency: 'USD'),
    ],
    'totals': [
      {'currency': 'EUR', 'count': 3, 'value': '4200.00'},
      {'currency': 'USD', 'count': 3, 'value': '1250.00'},
    ],
    'overlapping': true,
    'without_amount': 2,
    'truncated': true,
  };
}
