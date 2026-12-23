import { describe, expect, it } from 'vitest';
import { campaignRows } from './campaigns.js';

describe('campaignRows', () => {
  it('labels the tags there are, the campaign first', () => {
    expect(campaignRows({ gclid: 'Cj0', utm_source: 'google', utm_campaign: 'Spring' })).toEqual([
      { key: 'utm_campaign', label: 'Campaign', value: 'Spring' },
      { key: 'utm_source', label: 'Campaign source', value: 'google' },
      { key: 'gclid', label: 'Google click ID', value: 'Cj0' }
    ]);
  });

  it('is empty for none, and for an API without them', () => {
    expect(campaignRows({})).toEqual([]);
    expect(campaignRows(undefined)).toEqual([]);
  });
});
