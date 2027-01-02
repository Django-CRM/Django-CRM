/** Booking links on screen, browser-safe. */
import type { components } from '#lib/enterprise-api-schema.js';

type Schemas = components['schemas'];

export const WEEK = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
export const DURATIONS: Schemas['BookingPageRequest']['duration_minutes'][] = [
  15, 20, 30, 45, 60, 90, 120
];
export const GAPS: Schemas['BookingPageRequest']['gap_minutes'][] = [0, 5, 10, 15, 30, 60];
export const NOTICE: [number, string][] = [
  [0, 'None'],
  [1, '1 hour'],
  [2, '2 hours'],
  [4, '4 hours'],
  [12, '12 hours'],
  [24, '1 day'],
  [48, '2 days'],
  [168, '1 week']
];
export const DAYS_AHEAD: [number, string][] = [
  [7, '1 week'],
  [14, '2 weeks'],
  [30, '30 days'],
  [60, '60 days']
];

const cache = new Map<string, Intl.DateTimeFormat>();
function format(zone: string, name: string, options: Intl.DateTimeFormatOptions, locale: string) {
  const key = `${zone}|${name}`;
  let found = cache.get(key);
  if (!found)
    cache.set(key, (found = new Intl.DateTimeFormat(locale, { timeZone: zone, ...options })));
  return found;
}

// A narrow no-break space stands before AM in newer browsers only.
const plain = (text: string) => text.replace(/\u202f/g, ' ');

export const timeLabel = (at: string, zone: string) =>
  plain(format(zone, 'time', { hour: 'numeric', minute: '2-digit' }, 'en-US').format(new Date(at)));

export const dayLabel = (at: string, zone: string) =>
  format(zone, 'day', { weekday: 'short', day: 'numeric', month: 'short' }, 'en-GB')
    .format(new Date(at))
    .replace(/^(\w+) /, '$1, ');

export function whenLabel(at: string, zone: string) {
  const date = new Date(at);
  const part = (name: 'weekday' | 'rest') =>
    format(
      zone,
      name,
      name === 'weekday' ? { weekday: 'long' } : { day: 'numeric', month: 'long', year: 'numeric' },
      'en-GB'
    ).format(date);
  return `${part('weekday')}, ${part('rest')} at ${timeLabel(at, zone)}`;
}

/** The free times under their day in `zone`, in order. */
export function daysOf(starts: string[], zone: string): { key: string; starts: string[] }[] {
  const days = new Map<string, string[]>();
  const iso = format(zone, 'iso', { year: 'numeric', month: '2-digit', day: '2-digit' }, 'en-CA');
  for (const at of starts) {
    const key = iso.format(new Date(at));
    const day = days.get(key);
    if (day) day.push(at);
    else days.set(key, [at]);
  }
  return [...days].map(([key, list]) => ({ key, starts: list }));
}

/** The settings form as the API takes it. The calendar address is left out
 *  unless a new one was typed or the old one is to go, which keeps the stored one. */
export function pagePayload(form: FormData): Schemas['BookingPageRequest'] {
  const text = (name: string) => String(form.get(name) ?? '').trim();
  const address = text('calendar_url');
  return {
    is_active: form.has('is_active'),
    duration_minutes: Number(text('duration_minutes')) as (typeof DURATIONS)[number],
    hours: WEEK.map((_, n) =>
      form.has(`day_${n}`)
        ? { open: text(`open_${n}`), close: text(`close_${n}`) }
        : { open: null, close: null }
    ),
    timezone: text('timezone'),
    notice_hours: Number(text('notice_hours')),
    days_ahead: Number(text('days_ahead')),
    gap_minutes: Number(text('gap_minutes')) as (typeof GAPS)[number],
    message: text('message'),
    location: text('location'),
    ...(form.has('remove_calendar')
      ? { calendar_url: '' }
      : address
        ? { calendar_url: address }
        : {})
  };
}
