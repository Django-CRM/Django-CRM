import { describe, expect, it } from 'vitest';

import { t } from '#lib/terminology.js';

describe('t', () => {
  it('returns the renamed term for a present key', () => {
    expect(t({ 'lead.plural': 'Enquiries' }, 'lead.plural', 'Leads')).toBe('Enquiries');
  });

  it('falls back when there is no map', () => {
    expect(t(null, 'lead.plural', 'Leads')).toBe('Leads');
    expect(t(undefined, 'lead.plural', 'Leads')).toBe('Leads');
  });

  it('falls back when the key is missing', () => {
    expect(t({}, 'lead.plural', 'Leads')).toBe('Leads');
    expect(t({ 'lead.singular': 'Enquiry' }, 'lead.plural', 'Leads')).toBe('Leads');
  });

  it('falls back on an empty string', () => {
    expect(t({ 'lead.plural': '' }, 'lead.plural', 'Leads')).toBe('Leads');
  });

  it('falls back on a value that is not a string', () => {
    for (const value of [null, 0, 1, true, ['Enquiries'], { text: 'Enquiries' }]) {
      const terminology = { 'lead.plural': value } as any;
      expect(t(terminology, 'lead.plural', 'Leads')).toBe('Leads');
    }
  });
});
