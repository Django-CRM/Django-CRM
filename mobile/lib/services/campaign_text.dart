/// The tags on the ad or campaign link that brought a person, in the web's
/// words (`frontend/src/lib/v2/campaigns.ts`).
const _labels = {
  'utm_campaign': 'Campaign',
  'utm_source': 'Campaign source',
  'utm_medium': 'Campaign medium',
  'utm_term': 'Campaign term',
  'utm_content': 'Campaign content',
  'gclid': 'Google click ID',
  'fbclid': 'Meta click ID',
  'msclkid': 'Microsoft click ID',
};

/// The tags a record has, labelled, the campaign first.
List<(String, String)> campaignRows(Map<String, String> tags) => [
  for (final MapEntry(:key, value: label) in _labels.entries)
    if ((tags[key] ?? '').isNotEmpty) (label, tags[key]!),
];
