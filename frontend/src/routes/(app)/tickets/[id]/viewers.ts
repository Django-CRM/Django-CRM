/** Who else has this ticket open, in words. The phone says the same: `ticket_viewers_bar.dart`. */

import type { components } from '#lib/api-schema.js';

export type Viewer = components['schemas']['CaseViewer'];

function names(people: Viewer[]): string {
  const [first, second] = people.map((p) => p.name);
  if (people.length === 1) return first;
  if (people.length === 2) return `${first} and ${second}`;
  const more = people.length - 2;
  return `${first}, ${second} and ${more} ${more === 1 ? 'other' : 'others'}`;
}

/** "Ravi is replying", or nothing when nobody is. */
export function replyingText(viewers: Viewer[]): string {
  const people = viewers.filter((v) => v.replying);
  if (!people.length) return '';
  return `${names(people)} ${people.length === 1 ? 'is' : 'are'} replying`;
}

/** Everyone else here, those replying first. */
export function viewersText(viewers: Viewer[]): string {
  const replying = replyingText(viewers);
  const looking = viewers.filter((v) => !v.replying);
  if (!looking.length) return replying && `${replying} to this ticket.`;
  const also = `${names(looking)} ${looking.length === 1 ? 'is' : 'are'} also looking at this ticket.`;
  return replying ? `${replying}. ${also}` : also;
}
