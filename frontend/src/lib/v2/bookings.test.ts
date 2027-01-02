import { describe, expect, it } from 'vitest';
import { daysOf, dayLabel, pagePayload, timeLabel, whenLabel, WEEK } from './bookings.js';

describe('daysOf', () => {
  const starts = ['2027-01-05T03:30:00Z', '2027-01-05T18:00:00Z', '2027-01-05T19:00:00Z'];

  it('puts each time under its day in the chosen zone', () => {
    expect(daysOf(starts, 'Asia/Kolkata').map((d) => [d.key, d.starts.length])).toEqual([
      ['2027-01-05', 2],
      ['2027-01-06', 1]
    ]);
    expect(daysOf(starts, 'America/New_York').map((d) => [d.key, d.starts.length])).toEqual([
      ['2027-01-04', 1],
      ['2027-01-05', 2]
    ]);
  });

  it('has no days when nothing is free', () => {
    expect(daysOf([], 'UTC')).toEqual([]);
  });
});

describe('labels', () => {
  const at = '2027-01-05T19:00:00Z';
  it('reads in the chosen zone', () => {
    expect(timeLabel(at, 'Asia/Kolkata')).toBe('12:30 AM');
    expect(dayLabel(at, 'Asia/Kolkata')).toBe('Wed, 6 Jan');
    expect(whenLabel(at, 'America/New_York')).toBe('Tuesday, 5 January 2027 at 2:00 PM');
  });
});

describe('pagePayload', () => {
  const form = (entries: Record<string, string>) => {
    const data = new FormData();
    for (const [key, value] of Object.entries(entries)) data.set(key, value);
    return data;
  };

  it('sends every setting, and a day only when it is ticked', () => {
    const body = pagePayload(
      form({
        is_active: 'on',
        duration_minutes: '45',
        timezone: 'Asia/Kolkata',
        notice_hours: '4',
        days_ahead: '30',
        gap_minutes: '10',
        message: ' Hi ',
        location: 'Phone',
        day_0: 'on',
        open_0: '09:00',
        close_0: '17:00',
        open_1: '09:00',
        close_1: '17:00'
      })
    );
    expect(body).toMatchObject({
      is_active: true,
      duration_minutes: 45,
      gap_minutes: 10,
      message: 'Hi'
    });
    expect(body.hours).toHaveLength(WEEK.length);
    expect(body.hours[0]).toEqual({ open: '09:00', close: '17:00' });
    expect(body.hours[1]).toEqual({ open: null, close: null });
  });

  it('touches the calendar only when asked', () => {
    expect(pagePayload(form({ calendar_url: '  ' }))).not.toHaveProperty('calendar_url');
    expect(pagePayload(form({ calendar_url: ' https://x/a ' })).calendar_url).toBe('https://x/a');
    expect(pagePayload(form({ remove_calendar: 'on', calendar_url: '' })).calendar_url).toBe('');
  });
});
