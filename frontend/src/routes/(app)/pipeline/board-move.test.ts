import { beforeEach, describe, expect, it, vi } from 'vitest';

const moveDeal = vi.hoisted(() => vi.fn());
vi.mock('#lib/server/v2/deals.js', async (importOriginal) => ({
  ...(await importOriginal<typeof import('#lib/server/v2/deals.js')>()),
  moveDeal
}));

const { actions } = await import('./+page.server.js');

const move = (values: Record<string, string>) => {
  const body = new FormData();
  for (const [key, value] of Object.entries(values)) body.set(key, value);
  return actions.move({ request: { formData: async () => body }, cookies: {} } as any) as any;
};

beforeEach(() => {
  moveDeal.mockReset();
});

describe('moving a card on the board', () => {
  it('answers with the steps of the stage the card landed in', async () => {
    moveDeal.mockResolvedValue({ opportunity: { steps_done: 0, steps_total: 2 } });
    expect(await move({ id: 'd1', column_id: 'PROPOSAL' })).toEqual({
      success: true,
      steps: { done: 0, total: 2 }
    });
    expect(moveDeal).toHaveBeenCalledWith({ cookies: {} }, 'd1', {
      columnId: 'PROPOSAL',
      aboveId: '',
      belowId: ''
    });
  });

  it('answers with no steps when that stage has none', async () => {
    moveDeal.mockResolvedValue({ opportunity: { steps_done: 0, steps_total: 0 } });
    expect((await move({ id: 'd1', column_id: 'NEGOTIATION' })).steps).toBeNull();
  });

  it('keeps the API reason when the move is refused', async () => {
    moveDeal.mockRejectedValue(
      Object.assign(new Error('Before Proposal, finish: Demo given.'), {
        status: 400,
        body: { error: true, message: 'Before Proposal, finish: Demo given.' }
      })
    );
    const result = await move({ id: 'd1', column_id: 'PROPOSAL' });
    expect(result.status).toBe(400);
    expect(result.data.error).toContain('Demo given');
  });
});
