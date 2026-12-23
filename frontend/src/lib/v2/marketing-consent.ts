/** Marketing consent on a lead or contact, worded as on the phone
 *  (`mobile/lib/services/marketing_consent.dart`). */
import { shortDate } from './format.js';

export const CONSENT_LABELS: Record<string, string> = {
  '': 'Not recorded',
  given: 'Given',
  withdrawn: 'Withdrawn'
};

/** The list filter's values: a URL cannot ask for a blank, so `none` does. */
export const CONSENT_FILTERS = ['given', 'withdrawn', 'none'];
export const consentLabel = (value: string) =>
  CONSENT_LABELS[value === 'none' ? '' : value] ?? value;

interface Consent {
  marketing_consent?: string;
  marketing_consent_at?: string | null;
  marketing_consent_source?: string;
}

/** Where and when it was learned, or '' when nothing is recorded. */
export function consentProof(record: Consent): string {
  if (!record.marketing_consent) return '';
  const date = record.marketing_consent_at ? shortDate(record.marketing_consent_at) : '';
  return [date, record.marketing_consent_source].filter(Boolean).join(' · ');
}

/** Drops the answer from `values` when the form did not change it, so a page
 *  left open cannot put back an answer that has changed since. */
export function keepUnchangedConsent(form: FormData, values: Record<string, unknown>): void {
  const before = form.get('marketing_consent_original');
  if (before !== null && before === form.get('marketing_consent')) delete values.marketing_consent;
}
