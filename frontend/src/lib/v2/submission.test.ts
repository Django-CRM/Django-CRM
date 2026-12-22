import { describe, expect, it, vi } from 'vitest';
import { beginSubmit } from './submission.js';

describe('beginSubmit', () => {
  it('cancels repeat submissions until the form update finishes', async () => {
    const state = { busy: false };
    const cancel = vi.fn();
    const finish = beginSubmit(state, cancel);
    expect(state.busy).toBe(true);
    expect(cancel).not.toHaveBeenCalled();

    const { promise, resolve } = Promise.withResolvers<void>();
    const updating = finish!({ update: () => promise });
    expect(beginSubmit(state, cancel)).toBeUndefined();
    expect(cancel).toHaveBeenCalledOnce();
    expect(state.busy).toBe(true);

    resolve();
    await updating;
    expect(state.busy).toBe(false);
  });

  it('allows a retry even when applying the response fails', async () => {
    const state = { busy: false };
    const cancel = vi.fn();
    const finish = beginSubmit(state, cancel);
    await expect(
      finish!({
        update: async () => {
          throw new Error('update failed');
        }
      })
    ).rejects.toThrow('update failed');
    expect(beginSubmit(state, cancel)).toBeDefined();
    expect(cancel).not.toHaveBeenCalled();
  });
});
