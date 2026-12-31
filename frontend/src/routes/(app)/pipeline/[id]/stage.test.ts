import { beforeEach, describe, expect, it, vi } from 'vitest';

const moveDeal = vi.hoisted(() => vi.fn());
const setStageStep = vi.hoisted(() => vi.fn());
vi.mock('#lib/server/v2/deals.js', () => ({
  moveDeal,
  setStageStep,
  addDealNote: vi.fn(),
  deleteDeal: vi.fn(),
  getDeal: vi.fn()
}));

const { actions } = await import('./+page.server.js');

const move = (values: Record<string, string>) => {
  const body = new FormData();
  for (const [key, value] of Object.entries(values)) body.set(key, value);
  return actions.stage({
    request: { formData: async () => body },
    cookies: {},
    params: { id: 'd1' }
  } as any) as any;
};

beforeEach(() => {
  moveDeal.mockReset();
});

describe('moving a deal from its own page', () => {
  it('moves the deal in the URL, whatever id the form carries', async () => {
    expect(await move({ stage: 'PROPOSAL', id: 'other' })).toEqual({ moved: true });
    expect(moveDeal).toHaveBeenCalledWith({ cookies: {} }, 'd1', { columnId: 'PROPOSAL' });
  });
  it('saves the day a deal was won with the move', async () => {
    await move({ stage: 'CLOSED_WON', closed_on: '2026-12-27' });
    expect(moveDeal).toHaveBeenCalledWith({ cookies: {} }, 'd1', {
      columnId: 'CLOSED_WON',
      closedOn: '2026-12-27'
    });
  });
  it('refuses to close on a blank date without asking the API', async () => {
    const result = await move({ stage: 'CLOSED_WON', closed_on: '' });
    expect(result.status).toBe(400);
    expect(moveDeal).not.toHaveBeenCalled();
  });
  it('refuses a submit with no stage without asking the API', async () => {
    expect((await move({})).status).toBe(400);
    expect(moveDeal).not.toHaveBeenCalled();
  });
  it('shows the API reason when a won deal has no value', async () => {
    const reason = 'A won deal has to record what it was worth.';
    moveDeal.mockRejectedValue(
      Object.assign(new Error(`amount: ${reason}`), {
        status: 400,
        body: { error: true, errors: { amount: reason } }
      })
    );
    const result = await move({ stage: 'CLOSED_WON' });
    expect(result.status).toBe(400);
    expect(result.data.stageError).toContain('A won deal has to record what it was worth.');
  });
  it('keeps a 404 for a deal the caller may not move', async () => {
    moveDeal.mockRejectedValue({ status: 404 });
    expect((await move({ stage: 'PROPOSAL' })).status).toBe(404);
  });
});

describe('ticking a step of the stage', () => {
  const step = (tick?: string) => {
    const body = new FormData();
    if (tick !== undefined) body.set('tick', tick);
    return actions.step({
      request: { formData: async () => body },
      cookies: {},
      params: { id: 'd1' }
    } as any) as any;
  };
  beforeEach(() => {
    setStageStep.mockReset();
  });

  it('ticks and unticks on the deal in the URL', async () => {
    expect(await step('done:s1')).toEqual({ stepped: true });
    await step('undo:s1');
    expect(setStageStep.mock.calls.map((c) => c.slice(1))).toEqual([
      ['d1', { step: 's1', done: true }],
      ['d1', { step: 's1', done: false }]
    ]);
  });
  it.each([undefined, '', 'done:', 'other:s1'])('refuses %s without asking the API', async (v) => {
    expect((await step(v)).status).toBe(400);
    expect(setStageStep).not.toHaveBeenCalled();
  });
  it('says the deal may have moved when the step is not in its stage', async () => {
    setStageStep.mockRejectedValue({ status: 404 });
    const result = await step('done:s1');
    expect(result.status).toBe(404);
    expect(result.data.stepError).toContain('Reload');
  });
});
