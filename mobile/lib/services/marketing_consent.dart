import 'package:intl/intl.dart';

/// Whether a lead or contact agreed to marketing, in the web's words
/// (`frontend/src/lib/v2/marketing-consent.ts`).
class MarketingConsent {
  const MarketingConsent({this.value = '', this.at, this.source = ''});

  /// Null from an API that does not keep it.
  static MarketingConsent? read(String? value, String? at, String? source) =>
      value == null
      ? null
      : MarketingConsent(
          value: value,
          at: DateTime.tryParse(at ?? ''),
          source: source ?? '',
        );

  static const labels = {
    '': 'Not recorded',
    'given': 'Given',
    'withdrawn': 'Withdrawn',
  };

  /// The list filter's values: `none` asks for the blank.
  static String filterLabel(String value) =>
      labels[value == 'none' ? '' : value] ?? value;

  final String value;
  final DateTime? at;
  final String source;

  /// The answer, then when and where it was learned.
  String get text {
    final proof = [
      if (at != null) DateFormat('d MMM yyyy').format(at!.toLocal()),
      if (source.isNotEmpty) source,
    ].join(' · ');
    final label = labels[value] ?? value;
    return value.isEmpty || proof.isEmpty ? label : '$label\n$proof';
  }
}
