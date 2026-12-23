import type { components } from '#lib/api-schema.js';

type Schemas = components['schemas'];

const KINDS: [keyof Schemas['PersonErasureKept'], string, string][] = [
  ['tickets', 'emptied ticket', 'emptied tickets'],
  ['shared_tickets', 'ticket shared with other people', 'tickets shared with other people'],
  ['deals', 'deal', 'deals'],
  ['tasks', 'task', 'tasks'],
  ['invoices', 'invoice', 'invoices'],
  ['estimates', 'estimate', 'estimates'],
  ['recurring_invoices', 'recurring invoice', 'recurring invoices'],
  ['orders', 'order', 'orders']
];

/** What an erasure left behind. The phone's `keptText` uses the same words. */
export function keptText(kept: Schemas['PersonErasureKept']): string {
  const parts = KINDS.filter(([key]) => kept[key] > 0).map(
    ([key, one, many]) => `${kept[key]} ${kept[key] === 1 ? one : many}`
  );
  return parts.length ? `Kept: ${parts.join(', ')}.` : 'No linked records were left.';
}
