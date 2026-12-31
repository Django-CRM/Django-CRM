import '../api/schema.g.dart' as api;
import 'ticket.dart' show TicketStatus;

/// Custom reports: a question over one of the six record lists (its filters,
/// what to group by, what to count or add up). It holds no figures; the server
/// works them out for whoever asks, from the records that person may read.

/// The server's `measure` and `display` values with their labels.
const reportMeasures = {'count': 'Count', 'sum': 'Total', 'average': 'Average'};
const reportDisplays = {
  'table': 'Table',
  'bar': 'Bar chart',
  'line': 'Line chart',
  'pie': 'Pie chart',
  'number': 'Number',
};

/// The model's `max_length` on a report name.
const reportNameMax = 100;

/// A lead report's own filter: leads that became customers count too. The
/// leads list hides them and has no such parameter.
const convertedFilter = 'converted';

bool includesConverted(Map<String, List<String>> filters) =>
    filters[convertedFilter]?.contains('true') ?? false;

/// What a new report on [module] starts filtered to: open tickets and active
/// contacts, as the web does.
Map<String, List<String>> startingFilters(String module) => switch (module) {
  'cases' => {
    'status': [
      TicketStatus.newStatus.value,
      TicketStatus.assigned.value,
      TicketStatus.pending.value,
    ],
  },
  'contacts' => {
    'is_active': ['true'],
  },
  _ => const {},
};

/// What to work out, saved or not.
class ReportQuestion {
  const ReportQuestion({
    required this.module,
    this.filters = const {},
    this.groupBy = const [],
    this.measure = 'count',
    this.amountField = '',
    this.display = 'table',
  });

  final String module;

  /// `{param: [value, ...]}`, the list's own query parameters. Every key the
  /// server sent is kept, including ones this app has no editor for.
  final Map<String, List<String>> filters;
  final List<String> groupBy;
  final String measure;
  final String amountField;
  final String display;

  /// Everything but `module`, which is fixed once a report exists.
  Map<String, dynamic> get changeableJson => {
    'filters': filters,
    'group_by': groupBy,
    'measure': measure,
    'amount_field': amountField,
    'display': display,
  };

  Map<String, dynamic> toJson() => {'module': module, ...changeableJson};
}

class SavedReport {
  const SavedReport({
    required this.id,
    required this.name,
    required this.question,
    this.isShared = false,
    this.ownerName = '',
    this.isMine = false,
    this.canDelete = false,
  });

  final String id;
  final String name;
  final ReportQuestion question;
  final bool isShared;

  /// Empty when whoever made it has left the org.
  final String ownerName;
  final bool isMine;
  final bool canDelete;

  /// Reads a `SavedReport`.
  factory SavedReport.fromJson(Map<String, dynamic> json) {
    final w = api.SavedReport.fromJson(json);
    return SavedReport(
      id: w.id ?? '',
      name: w.name ?? '',
      question: ReportQuestion(
        module: w.module ?? '',
        filters: w.filters ?? const {},
        groupBy: w.groupBy ?? const [],
        measure: w.measure ?? 'count',
        amountField: w.amountField ?? '',
        display: w.display ?? 'table',
      ),
      isShared: w.isShared ?? false,
      ownerName: w.ownerName ?? '',
      isMine: w.isMine ?? false,
      canDelete: w.canDelete ?? false,
    );
  }
}

/// Saved reports on one page. It holds no figures: each report on it is still
/// worked out for whoever looks.
class ReportDashboard {
  const ReportDashboard({
    required this.id,
    required this.name,
    this.reports = const [],
    this.isShared = false,
    this.ownerName = '',
    this.isMine = false,
    this.canDelete = false,
  });

  final String id;
  final String name;

  /// Those the viewer may open, in order.
  final List<SavedReport> reports;
  final bool isShared;

  /// Empty when whoever made it has left the org.
  final String ownerName;
  final bool isMine;
  final bool canDelete;

  /// Reads a `ReportDashboard`.
  factory ReportDashboard.fromJson(Map<String, dynamic> json) {
    final w = api.ReportDashboard.fromJson(json);
    return ReportDashboard(
      id: w.id ?? '',
      name: w.name ?? '',
      reports: [
        for (final r in w.reports ?? const <api.SavedReport>[])
          SavedReport.fromJson(r.json),
      ],
      isShared: w.isShared ?? false,
      ownerName: w.ownerName ?? '',
      isMine: w.isMine ?? false,
      canDelete: w.canDelete ?? false,
    );
  }
}

class ReportGroupOption {
  const ReportGroupOption({
    required this.key,
    required this.label,
    this.month = false,
  });

  final String key;
  final String label;

  /// A line chart needs one of these first.
  final bool month;
}

/// One list a report can be made from. Only lists whose module is on come.
class ReportList {
  const ReportList({
    required this.module,
    required this.label,
    this.groups = const [],
    this.amounts = const {},
  });

  final String module;
  final String label;
  final List<ReportGroupOption> groups;

  /// `{key: label}`. Empty for a list that can only be counted.
  final Map<String, String> amounts;

  /// Reads a `ReportList`.
  factory ReportList.fromJson(Map<String, dynamic> json) {
    final w = api.ReportList.fromJson(json);
    return ReportList(
      module: w.module ?? '',
      label: w.label ?? w.module ?? '',
      groups: [
        for (final g in w.groupBy ?? const <api.ReportGroupOption>[])
          ReportGroupOption(
            key: g.key ?? '',
            label: g.label ?? g.key ?? '',
            month: g.month ?? false,
          ),
      ],
      amounts: {
        for (final a in w.amounts ?? const <api.ReportAmountOption>[])
          a.key ?? '': a.label ?? a.key ?? '',
      },
    );
  }

  /// `{key: label}` of what a report shown as [display] can group by first.
  Map<String, String> firstGroups(String display) => {
    for (final g in groups)
      if (display != 'line' || g.month) g.key: g.label,
  };

  String groupLabel(String key) =>
      groups.where((g) => g.key == key).firstOrNull?.label ?? readableKey(key);
}

ReportList? reportListFor(List<ReportList> lists, String module) =>
    lists.where((l) => l.module == module).firstOrNull;

/// `closed_month` as "Closed month", for a key nothing names.
String readableKey(String key) {
  final words = key.replaceAll(RegExp('_+'), ' ').trim();
  return words.isEmpty ? key : '${words[0].toUpperCase()}${words.substring(1)}';
}

/// "Deals · Total of Amount · by Assigned to, then Stage".
String describeQuestion(ReportQuestion q, List<ReportList> lists) {
  final list = reportListFor(lists, q.module);
  final amount = list?.amounts[q.amountField] ?? readableKey(q.amountField);
  final what = q.measure == 'count'
      ? 'Count'
      : '${reportMeasures[q.measure] ?? readableKey(q.measure)} of $amount';
  final by = [
    for (final key in q.groupBy) list?.groupLabel(key) ?? readableKey(key),
  ];
  return [
    list?.label ?? readableKey(q.module),
    what,
    if (by.isNotEmpty) 'by ${by.join(', then ')}',
  ].join(' · ');
}

/// A total or one row's figure. [value] is the server's text: a whole number
/// for a count, an amount in [currency] otherwise, null for an average of
/// nothing.
class ReportFigure {
  const ReportFigure({this.currency, this.count = 0, this.value});

  final String? currency;
  final int count;
  final String? value;
}

class ReportRow {
  const ReportRow({
    required this.labels,
    required this.figure,
    this.keys = const [],
  });

  /// What each grouping is grouped on, `YYYY-MM` for a month. Two accounts can
  /// share a name, so the label cannot tell their rows apart. Null for records
  /// with none.
  final List<String?> keys;

  String? get firstKey => keys.firstOrNull;

  /// One per grouping, in order.
  final List<String> labels;
  final ReportFigure figure;
}

/// What `data/` and `preview/` answer.
class ReportData {
  const ReportData({
    this.groupLabels = const [],
    this.measure = 'count',
    this.measureLabel = '',
    this.rows = const [],
    this.totals = const [],
    this.overlapping = false,
    this.withoutAmount = 0,
    this.truncated = false,
  });

  final List<String> groupLabels;
  final String measure;
  final String measureLabel;
  final List<ReportRow> rows;

  /// Each record counted once, one per currency.
  final List<ReportFigure> totals;

  /// A record can be in more than one row.
  final bool overlapping;
  final int withoutAmount;
  final bool truncated;

  bool get isMoney => measure != 'count';

  /// Reads a `ReportData`.
  factory ReportData.fromJson(Map<String, dynamic> json) {
    final w = api.ReportData.fromJson(json);
    return ReportData(
      groupLabels: [
        for (final g in w.groups ?? const <api.ReportGroup>[]) g.label ?? '',
      ],
      measure: w.measure ?? 'count',
      measureLabel: w.measureLabel ?? '',
      rows: [
        for (final r in w.rows ?? const <api.ReportRow>[])
          ReportRow(
            keys: [
              for (final g in r.groups ?? const <api.ReportGroupValue>[])
                g.value,
            ],
            labels: [
              for (final g in r.groups ?? const <api.ReportGroupValue>[])
                g.label ?? '',
            ],
            figure: ReportFigure(
              currency: r.currency,
              count: r.count ?? 0,
              value: r.value,
            ),
          ),
      ],
      totals: [
        for (final t in w.totals ?? const <api.Figure>[])
          ReportFigure(
            currency: t.currency,
            count: t.count ?? 0,
            value: t.value,
          ),
      ],
      overlapping: w.overlapping ?? false,
      withoutAmount: w.withoutAmount ?? 0,
      truncated: w.truncated ?? false,
    );
  }
}

/// A report offered to somebody who has none yet.
class StartingPoint {
  const StartingPoint(this.name, this.question);

  final String name;
  final ReportQuestion question;
}

const _startingPoints = [
  StartingPoint(
    'Leads by source',
    ReportQuestion(
      module: 'leads',
      filters: {
        convertedFilter: ['true'],
      },
      groupBy: ['source'],
      display: 'bar',
    ),
  ),
  StartingPoint(
    'Deal amounts by stage',
    ReportQuestion(
      module: 'opportunities',
      groupBy: ['stage'],
      measure: 'sum',
      amountField: 'amount',
      display: 'bar',
    ),
  ),
  StartingPoint(
    'Open tickets by person and status',
    ReportQuestion(
      module: 'cases',
      filters: {
        'status': ['New', 'Assigned', 'Pending'],
      },
      groupBy: ['person', 'status'],
    ),
  ),
  StartingPoint(
    'Invoice totals by status',
    ReportQuestion(
      module: 'invoices',
      groupBy: ['status'],
      measure: 'sum',
      amountField: 'total_amount',
    ),
  ),
  StartingPoint(
    'Accounts by industry',
    ReportQuestion(module: 'accounts', groupBy: ['industry'], display: 'bar'),
  ),
  StartingPoint(
    'Contacts added each month',
    ReportQuestion(
      module: 'contacts',
      filters: {
        'is_active': ['true'],
      },
      groupBy: ['created_month'],
      display: 'bar',
    ),
  ),
];

/// The first three starting points on lists the org has on.
List<StartingPoint> startingPointsFor(List<ReportList> lists) => _startingPoints
    .where((p) => reportListFor(lists, p.question.module) != null)
    .take(3)
    .toList();

/// Why a report cannot be saved, or null when it can. The server checks the
/// same things; this saves a round trip.
String? reportProblem(String name, ReportQuestion q) {
  if (name.trim().isEmpty) return 'Give the report a name.';
  return questionProblem(q);
}

String? questionProblem(ReportQuestion q) {
  if (q.display != 'number' && q.groupBy.isEmpty) {
    return 'Choose what to group by.';
  }
  if (q.display == 'pie' && q.measure == 'average') {
    return 'A pie chart cannot show an average. Choose a total or a count.';
  }
  if (q.measure != 'count' && q.amountField.isEmpty) {
    return 'Choose which amount to use.';
  }
  return null;
}
