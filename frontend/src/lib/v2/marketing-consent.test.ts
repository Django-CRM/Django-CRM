import { describe, expect, it } from 'vitest';
import { consentProof, keepUnchangedConsent } from './marketing-consent.js';

describe('consentProof', () => {
  it('says when and where', () => {
    expect(
      consentProof({
        marketing_consent: 'given',
        marketing_consent_at: '2026-12-23T09:00:00Z',
        marketing_consent_source: 'Web form: Contact us'
      })
    ).toMatch(/23 Dec.* · Web form: Contact us$/);
  });

  it('is empty when nothing is recorded, and leaves out what is missing', () => {
    expect(consentProof({ marketing_consent: '', marketing_consent_source: 'x' })).toBe('');
    expect(consentProof({ marketing_consent: 'given', marketing_consent_source: 'x' })).toBe('x');
  });
});

describe('keepUnchangedConsent', () => {
  const sent = (now: string, before?: string) => {
    const form = new FormData();
    form.set('marketing_consent', now);
    if (before !== undefined) form.set('marketing_consent_original', before);
    const values: Record<string, unknown> = { marketing_consent: now, city: 'Pune' };
    keepUnchangedConsent(form, values);
    return values;
  };

  it('sends only a changed answer', () => {
    expect(sent('given', 'given')).toEqual({ city: 'Pune' });
    expect(sent('', '')).toEqual({ city: 'Pune' });
    expect(sent('withdrawn', 'given').marketing_consent).toBe('withdrawn');
    expect(sent('', 'given').marketing_consent).toBe('');
  });

  it('always sends the answer of a new record', () => {
    expect(sent('given').marketing_consent).toBe('given');
  });
});
