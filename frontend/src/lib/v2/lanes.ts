/**
 * How the list pages sort rows into columns. Pure, so the rules are testable
 * away from the pages; "today" is always the org's day (`todayIn`).
 */

export type LaneTone = 'rust' | 'clay' | 'moss' | 'ink' | 'slate';
export type Lane<T> = { key: string; label: string; tone: LaneTone; rows: T[] };

/** Whole days from `iso` to `today`: positive is past, negative is to come. */
export function daysPast(iso: string | null | undefined, today: string): number | null {
  const at = Date.parse(`${String(iso ?? '').slice(0, 10)}T00:00:00Z`);
  if (Number.isNaN(at)) return null;
  return Math.round((Date.parse(`${today}T00:00:00Z`) - at) / 86400000);
}

/** "3d late", "today", "tomorrow", "in 5d". Short enough for one line of a lane. */
export function dueText(iso: string | null | undefined, today: string): string {
  const n = daysPast(iso, today);
  if (n === null) return 'no date';
  if (n > 0) return `${n}d late`;
  if (n === 0) return 'today';
  if (n === -1) return 'tomorrow';
  return `in ${-n}d`;
}

type LaneDef = Omit<Lane<never>, 'rows'>;

/** Rows into the lanes named by `defs`, in that order. Empty lanes are dropped. */
function sortInto<T>(rows: T[], defs: LaneDef[], keyOf: (row: T) => string): Lane<T>[] {
  return defs
    .map((def) => ({ ...def, rows: rows.filter((row) => keyOf(row) === def.key) }))
    .filter((lane) => lane.rows.length > 0);
}

/** Soonest first; a row with no date goes last. */
function byDue<T extends { due_date: string | null }>(rows: T[]): T[] {
  return [...rows].sort((a, b) => (a.due_date ?? '9999').localeCompare(b.due_date ?? '9999'));
}

export function taskLanes<T extends { due_date: string | null; is_done: boolean }>(
  tasks: T[],
  today: string
): Lane<T>[] {
  return sortInto(
    byDue(tasks),
    [
      { key: 'late', label: 'Overdue', tone: 'rust' },
      { key: 'week', label: 'Next 7 days', tone: 'clay' },
      { key: 'later', label: 'Later', tone: 'ink' },
      { key: 'none', label: 'No due date', tone: 'slate' },
      { key: 'done', label: 'Completed', tone: 'moss' }
    ],
    (task) => {
      if (task.is_done) return 'done';
      const n = daysPast(task.due_date, today);
      if (n === null) return 'none';
      if (n > 0) return 'late';
      return n > -7 ? 'week' : 'later';
    }
  );
}

export function invoiceLanes<T extends { due_date: string | null; status: string }>(
  invoices: T[],
  today: string
): Lane<T>[] {
  return sortInto(
    byDue(invoices),
    [
      { key: 'late', label: 'Past due', tone: 'rust' },
      { key: 'week', label: 'Due in 7 days', tone: 'clay' },
      { key: 'later', label: 'Due later', tone: 'ink' },
      { key: 'draft', label: 'Not sent yet', tone: 'slate' },
      { key: 'settled', label: 'Paid or cancelled', tone: 'moss' }
    ],
    (invoice) => {
      if (invoice.status === 'Paid' || invoice.status === 'Cancelled') return 'settled';
      if (invoice.status === 'Draft') return 'draft';
      const n = daysPast(invoice.due_date, today);
      if (n === null) return 'later';
      if (n > 0) return 'late';
      return n > -7 ? 'week' : 'later';
    }
  );
}

export function estimateLanes<T extends { status: string; converted_invoice: unknown }>(
  estimates: T[]
): Lane<T>[] {
  return sortInto(
    estimates,
    [
      { key: 'bill', label: 'Accepted, not billed', tone: 'clay' },
      { key: 'reply', label: 'Awaiting a reply', tone: 'ink' },
      { key: 'draft', label: 'Not sent yet', tone: 'slate' },
      { key: 'closed', label: 'Billed or closed', tone: 'moss' }
    ],
    (estimate) => {
      if (estimate.status === 'Draft') return 'draft';
      if (estimate.status === 'Sent' || estimate.status === 'Viewed') return 'reply';
      return estimate.status === 'Accepted' && !estimate.converted_invoice ? 'bill' : 'closed';
    }
  );
}

/**
 * Deals under their stage, in the order `codes` lists the stages. A stage the
 * list does not name follows at the end, so no deal is ever left out.
 */
export function stageGroups<T extends { stage: string; stage_label: string }>(
  deals: T[],
  codes: string[]
): { code: string; label: string; rows: T[] }[] {
  const groups: Record<string, { code: string; label: string; rows: T[] }> = {};
  for (const deal of deals) {
    groups[deal.stage] ??= { code: deal.stage, label: deal.stage_label, rows: [] };
    groups[deal.stage].rows.push(deal);
  }
  const place = (code: string) => (codes.includes(code) ? codes.indexOf(code) : codes.length);
  return Object.values(groups).sort((a, b) => place(a.code) - place(b.code));
}

export function scheduleLanes<
  T extends { is_active: boolean; next_generation_date: string | null }
>(schedules: T[], today: string): Lane<T>[] {
  return sortInto(
    schedules,
    [
      { key: 'now', label: 'Due now', tone: 'rust' },
      { key: 'week', label: 'Next 7 days', tone: 'clay' },
      { key: 'later', label: 'Later', tone: 'ink' },
      { key: 'paused', label: 'Paused', tone: 'slate' }
    ],
    (schedule) => {
      if (!schedule.is_active) return 'paused';
      const n = daysPast(schedule.next_generation_date, today);
      if (n === null) return 'later';
      if (n >= 0) return 'now';
      return n > -7 ? 'week' : 'later';
    }
  );
}
