/**
 * The list a record was opened from, so its page can step to the next one.
 *
 * Paths only, never names, in this tab's `sessionStorage`: it goes with the tab,
 * and every page it points at still asks the API whether the reader may see it.
 */
export type RecordQueue = { label: string; back: string; hrefs: string[] };

const KEY = 'record_queue';

const isPath = (value: unknown): value is string =>
  typeof value === 'string' && /^\/(?![/\\])/.test(value);

/** A list of one or none has nowhere to step to, so the last real list stays. */
export function rememberQueue(queue: RecordQueue, store: Pick<Storage, 'setItem'>): void {
  if (queue.hrefs.length < 2) return;
  try {
    store.setItem(KEY, JSON.stringify(queue));
  } catch {
    // Full or blocked storage costs the stepper, never the list.
  }
}

export function readQueue(store: Pick<Storage, 'getItem'>): RecordQueue | null {
  try {
    const saved = JSON.parse(store.getItem(KEY) ?? 'null') as Partial<RecordQueue> | null;
    if (!saved || !isPath(saved.back) || !Array.isArray(saved.hrefs)) return null;
    return {
      label: String(saved.label ?? ''),
      back: saved.back,
      hrefs: saved.hrefs.filter(isPath)
    };
  } catch {
    return null;
  }
}

/** Where `pathname` sits in the list, or null when it was not opened from it. */
export function placeInQueue(queue: RecordQueue | null, pathname: string) {
  const at = queue?.hrefs.indexOf(pathname) ?? -1;
  if (!queue || at < 0) return null;
  return {
    label: queue.label,
    back: queue.back,
    number: at + 1,
    total: queue.hrefs.length,
    previous: queue.hrefs[at - 1] ?? null,
    next: queue.hrefs[at + 1] ?? null
  };
}
