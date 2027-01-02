/**
 * An invoice's payment reminder settings, as the daily job reads them
 * (`process_payment_reminders` in `backend/invoices/tasks.py`).
 */
import { plural } from '#lib/v2/format.js';

export type Reminders = {
  enabled: boolean;
  /** Days before the due date; 0 is none. Null while the box is empty. */
  before: number | null;
  /** Days after it, likewise. */
  after: number | null;
  repeat: string;
};

/** The model's own defaults. */
export const NEW_REMINDERS: Reminders = { enabled: true, before: 3, after: 7, repeat: 'ONCE' };

export const REMINDER_REPEAT = [
  { value: 'ONCE', label: 'Once' },
  { value: 'WEEKLY', label: 'Every week until paid' }
];

const validDays = (n: number | null) => n !== null && Number.isInteger(n) && n >= 0 && n <= 365;

export function reminderError(r: Reminders): string {
  return !r.enabled || (validDays(r.before) && validDays(r.after))
    ? ''
    : 'Days must be whole numbers from 0 to 365.';
}

/** What the customer will get, in a sentence. */
export function reminderSummary(r: Reminders): string {
  const before = r.before ?? 0;
  const after = r.after ?? 0;
  if (!r.enabled || (!before && !after)) return 'No reminders are sent.';
  const weekly = r.repeat !== 'ONCE';
  const days = (n: number) => `${n} ${plural(n, 'day', 'days')}`;
  const parts: string[] = [];
  if (before) {
    parts.push(
      weekly && before > 7
        ? `every week from ${days(before)} before the due date`
        : `once, ${days(before)} before the due date`
    );
  }
  if (after) {
    const when = before ? 'after it' : 'after the due date';
    parts.push(
      weekly
        ? `every week from ${days(after)} ${when} until it is paid`
        : `once, ${days(after)} ${when}`
    );
  }
  return `The customer is emailed ${parts.join(', and ')}.`;
}

/** The API's fields. Switched off, the days stay as they were. */
export function reminderBody(r: Reminders) {
  if (!r.enabled) return { reminder_enabled: false };
  return {
    reminder_enabled: true,
    reminder_days_before: r.before ?? 0,
    reminder_days_after: r.after ?? 0,
    reminder_frequency: r.repeat as 'ONCE' | 'WEEKLY'
  };
}
