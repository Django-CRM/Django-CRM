import { describe, expect, it, vi } from 'vitest';
import { BATCH_SIZE, sendInBatches, type BulkAnswer } from './bulk-batches.js';

const many = (n: number) => Array.from({ length: n }, (_, i) => `id${i}`);
const updated = (n: number, more = {}): BulkAnswer => ({
  ok: true,
  kind: 'update',
  summary: { updated: n },
  ...more
});

describe('sendInBatches', () => {
  it('sends one small selection once', async () => {
    const send = vi.fn(async (ids: string[]) => updated(ids.length));
    expect(await sendInBatches(many(3), send)).toEqual({ ...updated(3), left: [] });
    expect(send).toHaveBeenCalledTimes(1);
  });

  it('sends every id exactly once, a full batch at a time, and adds up the answers', async () => {
    const sent: string[][] = [];
    const progress: number[] = [];
    const out = await sendInBatches(
      many(BATCH_SIZE * 2 + 1),
      async (ids) => {
        sent.push(ids);
        return sent.length === 2
          ? {
              ...updated(BATCH_SIZE - 1),
              summary: { updated: BATCH_SIZE - 1, invalid: 1 },
              reason: 'It needs a name.'
            }
          : updated(ids.length);
      },
      (done) => progress.push(done)
    );
    expect(sent.map((ids) => ids.length)).toEqual([BATCH_SIZE, BATCH_SIZE, 1]);
    expect(sent.flat()).toEqual(many(BATCH_SIZE * 2 + 1));
    expect(progress).toEqual([BATCH_SIZE, BATCH_SIZE * 2, BATCH_SIZE * 2 + 1]);
    expect(out).toEqual({
      ok: true,
      kind: 'update',
      summary: { updated: BATCH_SIZE * 2, invalid: 1 },
      reason: 'It needs a name.',
      left: []
    });
  });

  it('gives back a refusal of the first batch as it is, with everything left', async () => {
    const send = vi.fn(async () => ({ message: 'No such tag.' }));
    const ids = many(BATCH_SIZE + 1);
    expect(await sendInBatches(ids, send)).toEqual({ message: 'No such tag.', left: ids });
    expect(send).toHaveBeenCalledTimes(1);
  });

  it('stops at a later failure and says what was done and what was not', async () => {
    const ids = many(BATCH_SIZE * 3);
    const send = vi
      .fn()
      .mockResolvedValueOnce(updated(BATCH_SIZE))
      .mockRejectedValueOnce(new Error('offline'));
    const out = await sendInBatches(ids, send);
    expect(send).toHaveBeenCalledTimes(2);
    expect(out.summary).toEqual({ updated: BATCH_SIZE });
    expect(out.left).toEqual(ids.slice(BATCH_SIZE));
    expect(out.reason).toBe(
      `Stopped with ${BATCH_SIZE * 2} still selected: the connection failed, so the last ${BATCH_SIZE} may have gone through.`
    );
  });
});
