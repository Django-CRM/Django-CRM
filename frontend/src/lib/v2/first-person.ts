import { addDays } from './dates.js';

/**
 * Adding the first person by hand on `/welcome`, then choosing when to follow
 * up. The phone's welcome screen keeps the same rules in the same words
 * (`mobile/lib/data/models/first_person.dart`).
 */

export type PersonKind = 'contacts' | 'leads';

export const PERSON_FIELDS = ['first_name', 'last_name', 'email', 'phone'] as const;
export type PersonValues = Record<(typeof PERSON_FIELDS)[number], string>;

export const isPersonKind = (value: unknown): value is PersonKind =>
  value === 'contacts' || value === 'leads';

export const personName = (values: PersonValues) =>
  `${values.first_name.trim()} ${values.last_name.trim()}`.trim();

/** What stops this person being saved, in words, or null. The API decides. */
export function personProblem(kind: PersonKind, values: PersonValues): string | null {
  const first = values.first_name.trim();
  const last = values.last_name.trim();
  if (kind === 'contacts' && (!first || !last)) return 'A contact needs a first and a last name.';
  if (!first && !last) return 'Add a name first. First or last will do.';
  if (values.email.trim() && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(values.email.trim()))
    return 'That does not look like an email address.';
  if (values.phone.trim() && !/^[\d\s\-()+.]{7,25}$/.test(values.phone.trim()))
    return 'That does not look like a phone number.';
  return null;
}

/** The dates offered. A week is the last day the Today page lists ahead. */
export const followUpChoices = (today: string) => [
  { label: 'Tomorrow', date: addDays(today, 1) },
  { label: 'In 3 days', date: addDays(today, 3) },
  { label: 'Next week', date: addDays(today, 7) }
];
