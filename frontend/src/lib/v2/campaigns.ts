/** The tags on the ad or campaign link that brought a person. */
const LABELS: Record<string, string> = {
  utm_campaign: 'Campaign',
  utm_source: 'Campaign source',
  utm_medium: 'Campaign medium',
  utm_term: 'Campaign term',
  utm_content: 'Campaign content',
  gclid: 'Google click ID',
  fbclid: 'Meta click ID',
  msclkid: 'Microsoft click ID'
};

/** The tags a record has, labelled, the campaign first. */
export function campaignRows(tags: Record<string, string> | null | undefined) {
  return Object.entries(LABELS)
    .filter(([key]) => tags?.[key])
    .map(([key, label]) => ({ key, label, value: tags?.[key] ?? '' }));
}
