import { describe, expect, it } from 'vitest';
import { NEW_REMINDERS, reminderBody, reminderError, reminderSummary } from './reminders.js';

const with_ = (over: object) => ({ ...NEW_REMINDERS, ...over });

describe('payment reminders', () => {
  it.each([
    [{}, 'once, 3 days before the due date, and once, 7 days after it.'],
    [{ before: 0, after: 1 }, 'once, 1 day after the due date.'],
    [{ repeat: 'WEEKLY' }, 'once, 3 days before the due date, and every week from 7 days after it'],
    [{ repeat: 'WEEKLY', before: 14, after: 0 }, 'every week from 14 days before the due date.'],
    [{ enabled: false }, 'No reminders are sent.'],
    [{ before: 0, after: 0 }, 'No reminders are sent.']
  ])('says what %o sends', (over, text) => {
    expect(reminderSummary(with_(over))).toContain(text);
  });

  it('refuses days the API refuses, but only while switched on', () => {
    expect(reminderError(with_({ before: 0, after: 365 }))).toBe('');
    for (const before of [366, -1, 1.5, null]) {
      expect(reminderError(with_({ before }))).not.toBe('');
      expect(reminderError(with_({ before, enabled: false }))).toBe('');
    }
  });

  it('leaves the days alone when switched off', () => {
    expect(reminderBody(with_({ enabled: false, before: null }))).toEqual({
      reminder_enabled: false
    });
    expect(reminderBody(NEW_REMINDERS)).toEqual({
      reminder_enabled: true,
      reminder_days_before: 3,
      reminder_days_after: 7,
      reminder_frequency: 'ONCE'
    });
  });
});
