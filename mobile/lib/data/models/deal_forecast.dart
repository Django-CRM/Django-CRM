import '../api/schema.g.dart' as api;

/// One currency's figures: [expected] is what was won plus the open deals at
/// their probability, [bestCase] is won plus every open deal in full.
class ForecastMoney {
  const ForecastMoney({
    required this.currency,
    this.won = 0,
    this.expected = 0,
    this.bestCase = 0,
  });

  final String currency;
  final double won;
  final double expected;
  final double bestCase;
}

class ForecastFigures {
  const ForecastFigures({
    this.wonDeals = 0,
    this.openDeals = 0,
    this.money = const [],
  });

  factory ForecastFigures.fromApi(api.ForecastFigures? w) => ForecastFigures(
    wonDeals: w?.wonDeals ?? 0,
    openDeals: w?.openDeals ?? 0,
    money: [
      for (final m in w?.byCurrency ?? const <api.ForecastMoney>[])
        ForecastMoney(
          currency: m.currency ?? 'USD',
          won: double.tryParse(m.won ?? '') ?? 0,
          expected: double.tryParse(m.expected ?? '') ?? 0,
          bestCase: double.tryParse(m.bestCase ?? '') ?? 0,
        ),
    ],
  );

  final int wonDeals;
  final int openDeals;

  /// One entry per currency; two currencies are never added.
  final List<ForecastMoney> money;

  bool get isEmpty => wonDeals == 0 && openDeals == 0;
}

/// What the deals the caller may open should bring in, month by month.
class DealForecast {
  const DealForecast({
    required this.thisMonth,
    required this.months,
    required this.peopleMonth,
    this.overdue = const ForecastFigures(),
    this.noDate = const ForecastFigures(),
    this.people = const [],
  });

  factory DealForecast.fromJson(Map<String, dynamic> json) {
    final w = api.Forecast.fromJson(json);
    return DealForecast(
      thisMonth: w.thisMonth ?? '',
      months: [
        for (final m in w.months ?? const <api.ForecastMonth>[])
          (month: m.month ?? '', figures: ForecastFigures.fromApi(m.figures)),
      ],
      peopleMonth: w.peopleMonth ?? '',
      overdue: ForecastFigures.fromApi(w.overdue),
      noDate: ForecastFigures.fromApi(w.noDate),
      people: [
        for (final p in w.people ?? const <api.ForecastPerson>[])
          (name: p.user?.name, figures: ForecastFigures.fromApi(p.figures)),
      ],
    );
  }

  /// Months are the first of the month, `YYYY-MM-DD`.
  final String thisMonth;
  final List<({String month, ForecastFigures figures})> months;
  final String peopleMonth;

  /// Open deals whose month has passed, and open deals with no close date.
  /// Neither is counted in any month.
  final ForecastFigures overdue;
  final ForecastFigures noDate;

  /// [peopleMonth] split by assignee, for an admin. A null name is the deals
  /// nobody is assigned to.
  final List<({String? name, ForecastFigures figures})> people;

  bool get isEmpty =>
      overdue.isEmpty &&
      noDate.isEmpty &&
      months.every((m) => m.figures.isEmpty);
}
