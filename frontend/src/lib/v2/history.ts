/** How a record's change history reads. */
import type { components } from '#lib/api-schema.js';
import { longDate } from './format.js';

export type HistoryEntry = components['schemas']['HistoryEntry'];
type Change = HistoryEntry['changes'][number];

/** Who or what made a change. */
export function changedBy({ actor, source, source_name }: HistoryEntry): string {
  const person = actor || 'Someone who has left';
  switch (source) {
    case 'automation':
      return `Automation: ${source_name}`;
    case 'import':
      return `${person}, by an import`;
    case 'bulk':
      return `${person}, in a bulk edit`;
    case 'api':
      return `${person}, through the API`;
    case 'system':
      return 'System';
    default:
      return person;
  }
}

/** One side of a change, "empty" when there was nothing. */
export function historyValue(type: Change['type'], value: unknown): string {
  if (type === 'boolean') return value ? 'Yes' : 'No';
  if (value === null || value === undefined || value === '') return 'empty';
  if (Array.isArray(value)) return value.join(', ') || 'empty';
  if (type === 'date') return longDate(String(value));
  return String(value);
}

/** "8 August 2026, 14:05", in the reader's own time zone. */
export function historyTime(iso: string): string {
  const time = new Intl.DateTimeFormat('en-GB', { hour: '2-digit', minute: '2-digit' });
  return `${longDate(iso)}, ${time.format(new Date(iso))}`;
}
