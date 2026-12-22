/** Sends a selection of any size to a bulk endpoint that takes 200 ids at a time. */

/** The API's `MAX_BULK_IDS`. */
export const BATCH_SIZE = 200;

export type BulkAnswer = {
  ok?: boolean;
  kind?: 'update' | 'delete';
  summary?: Record<string, number>;
  /** The first one the API gave for refusing a record. */
  reason?: string;
  /** Why the whole request was refused. */
  message?: string;
};

/** `left` are the ids not dealt with, because an earlier batch stopped the run. */
export type BulkOutcome = BulkAnswer & { left: string[] };

/**
 * One batch after another, so a big selection never holds a request open for
 * minutes. It stops at the first batch that fails: the ones before it are
 * saved, and carrying on would repeat the same refusal for each one after.
 */
export async function sendInBatches(
  ids: string[],
  send: (batch: string[]) => Promise<BulkAnswer>,
  onprogress: (done: number) => void = () => {}
): Promise<BulkOutcome> {
  const summary: Record<string, number> = {};
  let kind: BulkAnswer['kind'];
  let reason: string | undefined;

  for (let start = 0; start < ids.length; start += BATCH_SIZE) {
    const batch = ids.slice(start, start + BATCH_SIZE);
    const answer = await send(batch).catch((): BulkAnswer => ({
      message: `the connection failed, so the last ${batch.length} may have gone through.`
    }));
    if (!answer.ok) {
      const left = ids.slice(start);
      if (start === 0) return { ...answer, left };
      const why = answer.message ?? 'something went wrong.';
      reason = `Stopped with ${left.length} still selected: ${why}`;
      return { ok: true, kind, summary, reason, left };
    }
    kind = answer.kind;
    reason ??= answer.reason;
    for (const [status, n] of Object.entries(answer.summary ?? {})) {
      summary[status] = (summary[status] ?? 0) + n;
    }
    onprogress(start + batch.length);
  }
  return { ok: true, kind, summary, ...(reason ? { reason } : {}), left: [] };
}
