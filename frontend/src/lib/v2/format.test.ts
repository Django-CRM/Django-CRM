import { describe, it, expect, beforeAll, afterAll } from 'vitest';
import {
  shortDate,
  longDate,
  daysSince,
  daysUntil,
  relativeDays,
  relativeTime,
  hoursMinutes,
  sumByCurrency,
  runTime,
  plural
} from '#lib/v2/format.js';

/**
 * A date and an instant are not the same kind of value, and the API sends both.
 *
 * `created_at` is an instant: an ISO timestamp with an offset, and rendering it
 * in the reader's timezone is exactly right. `due_date`, `close_date`, and
 * every analytics bucket label are calendar dates with no time and no zone.
 * `new Date('2026-08-07')` reads those as UTC midnight, so a browser west of
 * UTC prints the day before: a ticket-volume bar the API labelled the 7th sits
 * under the 6th, and a task due Friday reads as due Thursday.
 *
 * These run pinned to New York, because in a UTC or an Indian test process the
 * bug is invisible: the shift only shows up in zones behind UTC.
 */
const REAL_TZ = process.env.TZ;

beforeAll(() => {
  process.env.TZ = 'America/New_York';
});

afterAll(() => {
  process.env.TZ = REAL_TZ;
});

describe('the test timezone', () => {
  it('is behind UTC, or none of the rest of this file discriminates', () => {
    expect(new Date('2026-08-07T00:00:00Z').getDate()).toBe(6);
  });
});

describe('a date with no time is a calendar day', () => {
  it('shortDate prints the day it was given', () => {
    expect(shortDate('2026-08-07', new Date('2026-08-07T12:00:00'))).toBe('7 Aug');
  });

  it('longDate prints the day it was given', () => {
    expect(longDate('2026-08-07')).toBe('7 August 2026');
  });

  it('a date earlier in the year still carries the year', () => {
    expect(shortDate('2023-01-01', new Date('2026-08-07T12:00:00'))).toBe('1 Jan 2023');
  });

  it('today is today, not yesterday', () => {
    expect(relativeDays('2026-08-07', new Date('2026-08-07T12:00:00'))).toBe('today');
  });

  it('and the day before is yesterday', () => {
    expect(relativeDays('2026-08-06', new Date('2026-08-07T12:00:00'))).toBe('yesterday');
  });

  it('daysSince counts from local midnight', () => {
    expect(daysSince('2026-08-07', new Date('2026-08-07T23:00:00'))).toBe(0);
  });
});

describe('days until a date', () => {
  it('counts the day itself as today, late into the evening and west of UTC', () => {
    expect(daysUntil('2026-08-07', new Date('2026-08-07T23:30:00-04:00'))).toBe(0);
    expect(daysUntil('2026-08-07', new Date('2026-08-08T00:30:00-04:00'))).toBe(-1);
    expect(daysUntil('2026-08-07', new Date('2026-08-06T09:00:00-04:00'))).toBe(1);
    // Across the autumn clock change, a 25 hour day.
    expect(daysUntil('2026-11-02', new Date('2026-10-31T12:00:00-04:00'))).toBe(2);
    expect(daysUntil(null)).toBeNull();
  });
});

describe('a timestamp is an instant and keeps its zone', () => {
  it('an offset in the string is honoured, not overridden', () => {
    // 02:00 UTC on the 7th is 22:00 on the 6th in New York, and a reader in
    // New York should see the 6th. This is the half a naive "always treat it
    // as local" fix would break.
    expect(shortDate('2026-08-07T02:00:00Z', new Date('2026-08-07T12:00:00'))).toBe('6 Aug');
  });

  it('relativeTime still measures hours, not days', () => {
    expect(relativeTime('2026-08-07T09:00:00Z', new Date('2026-08-07T12:00:00Z'))).toBe(
      '3 hours ago'
    );
  });
});

describe('a duration reads in hours', () => {
  it('splits minutes into hours and minutes', () => {
    expect(hoursMinutes(108)).toBe('1h 48m');
    expect(hoursMinutes(120)).toBe('2h 0m');
  });

  it('keeps a short entry in minutes rather than printing 0h', () => {
    expect(hoursMinutes(12)).toBe('12m');
    expect(hoursMinutes(0)).toBe('0m');
  });

  it('never renders a negative or a NaN duration', () => {
    // A running timer's elapsed minutes are a subtraction, and a clock that
    // disagrees with the server can make it come out below zero.
    expect(hoursMinutes(-5)).toBe('0m');
    expect(hoursMinutes(null)).toBe('0m');
    expect(hoursMinutes('not a number')).toBe('0m');
  });
});

describe('nothing to render', () => {
  it('null and an unparseable string both give the placeholder', () => {
    expect(shortDate(null)).toBe('—');
    expect(shortDate('not a date')).toBe('—');
    expect(longDate(undefined)).toBe('—');
    expect(daysSince('')).toBe(null);
  });
});

describe('amounts are added up per currency, never across', () => {
  it('keeps each currency on its own, ordered by code', () => {
    const rows = [
      { amount: 100, currency: 'USD' },
      { amount: 300, currency: 'EUR' },
      { amount: 50, currency: 'USD' }
    ];
    expect(sumByCurrency(rows)).toEqual([
      { currency: 'EUR', amount: 300 },
      { currency: 'USD', amount: 150 }
    ]);
  });

  it('reads the named field and drops a currency that comes to zero', () => {
    const rows = [
      { total_amount: 20, currency: 'GBP' },
      { total_amount: 0, currency: 'INR' }
    ];
    expect(sumByCurrency(rows, 'total_amount')).toEqual([{ currency: 'GBP', amount: 20 }]);
    expect(sumByCurrency([])).toEqual([]);
  });
});

describe('runTime', () => {
  const now = new Date('2026-10-22T05:00:00Z');
  const kolkata = (iso: string) => runTime(iso, 'Asia/Kolkata', now);

  it('formats run times in the org timezone', () => {
    expect(kolkata('2026-10-22T05:12:00Z')).toBe('Today 10:42');
    expect(kolkata('2026-10-21T12:33:00Z')).toBe('Yesterday 18:03');
    expect(kolkata('2026-09-21T12:33:00Z')).toBe('21 Sep 18:03');
    expect(kolkata('2025-10-21T12:33:00Z')).toBe('21 Oct 2025 18:03');
  });

  it('counts a UTC instant just after Kolkata midnight as that Kolkata day', () => {
    // 2026-10-21T18:45Z is 00:15 on the 22nd in Kolkata, still "Today".
    expect(kolkata('2026-10-21T18:45:00Z')).toBe('Today 00:15');
    // 2026-10-21T18:15Z is 23:45 on the 21st in Kolkata.
    expect(kolkata('2026-10-21T18:15:00Z')).toBe('Yesterday 23:45');
  });

  it('answers the neighbours placeholder for nothing', () => {
    expect(runTime(null, 'Asia/Kolkata', now)).toBe(shortDate(null));
  });

  it('falls back to UTC for a timezone it does not know', () => {
    expect(runTime('2026-10-22T05:12:00Z', 'Not/AZone', now)).toBe('Today 05:12');
    expect(runTime('2026-10-22T05:12:00Z', '', now)).toBe('Today 05:12');
  });
});

describe('plural picks the word for a number', () => {
  it('uses the plural for 0', () => {
    expect(plural(0, 'person', 'people')).toBe('people');
  });
  it('uses the singular for 1', () => {
    expect(plural(1, 'person', 'people')).toBe('person');
  });
  it('uses the plural for 2', () => {
    expect(plural(2, 'person', 'people')).toBe('people');
  });
  it('reads a count the API sent as a string, and treats a missing one as 0', () => {
    expect(plural('1', 'member', 'members')).toBe('member');
    expect(plural(null, 'member', 'members')).toBe('members');
  });
});
