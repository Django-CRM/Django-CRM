import { beforeEach, describe, expect, it, vi } from 'vitest';

const kitEnhance = vi.fn();
vi.mock('$app/forms', () => ({ enhance: (...a: any[]) => kitEnhance(...a) }));

const { enhance } = await import('./enhance.js');

/** Submits the form as SvelteKit would, and returns its `update` double. */
async function submitWith(submit?: any) {
  const update = vi.fn();
  enhance({} as HTMLFormElement, submit);
  const after = await kitEnhance.mock.calls[0][1]({ formData: 'data' });
  await after({ result: { type: 'success' }, update });
  return update;
}

beforeEach(() => kitEnhance.mockReset());

describe('enhance', () => {
  it('stays on the page when the form gives no callback', async () => {
    expect(await submitWith()).toHaveBeenCalledWith({ navigate: false });
    kitEnhance.mockReset();
    expect(await submitWith(() => {})).toHaveBeenCalledWith({ navigate: false });
  });

  it("stays on the page through a callback's own update, keeping its options", async () => {
    const seen = vi.fn();
    const update = await submitWith((input: any) => async (outcome: any) => {
      seen(input.formData, outcome.result.type);
      await outcome.update({ reset: false });
    });
    expect(seen).toHaveBeenCalledWith('data', 'success');
    expect(update).toHaveBeenCalledWith({ navigate: false, reset: false });
  });

  it('leaves it to a callback that never updates', async () => {
    expect(await submitWith(() => async () => {})).not.toHaveBeenCalled();
  });

  it('brings the message into view when the save is refused, and only then', async () => {
    const scrollIntoView = vi.fn();
    const querySelector = vi.fn(() => ({ scrollIntoView }));
    const outcome = (type: string) => ({ result: { type }, update: vi.fn() });
    enhance({ querySelector } as any);
    const after = await kitEnhance.mock.calls[0][1]({});
    await after(outcome('success'));
    expect(scrollIntoView).not.toHaveBeenCalled();
    await after(outcome('failure'));
    expect(querySelector).toHaveBeenCalledWith('.v2-next');
    expect(scrollIntoView).toHaveBeenCalledOnce();
  });
});
