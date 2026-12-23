import { beforeEach, describe, expect, it, vi } from 'vitest';

const apiRequest = vi.fn();
vi.mock('#lib/api-helpers.js', () => ({
  apiRequest: (...args: unknown[]) => apiRequest(...args)
}));

const { eraseAction } = await import('#lib/server/v2/personal-data.js');

const cookies = {} as never;
function event(confirm: string) {
  const body = new FormData();
  body.set('confirm', confirm);
  return {
    cookies,
    params: { id: 'a1' },
    request: new Request('http://t/', { method: 'POST', body })
  } as never;
}

describe('eraseAction', () => {
  beforeEach(() => apiRequest.mockReset());

  it.each([
    ['contact', '/contacts/a1/personal-data/'],
    ['lead', '/leads/a1/personal-data/']
  ] as const)('erases a %s and passes on what was kept', async (object, url) => {
    apiRequest.mockResolvedValueOnce({ error: false, kept: { invoices: 2 } });
    expect(await eraseAction(object, event(' ERASE '))).toEqual({ erased: { invoices: 2 } });
    expect(apiRequest).toHaveBeenCalledWith(
      url,
      { method: 'POST', body: { confirm: 'ERASE' } },
      { cookies }
    );
  });

  it('shows why the API refused', async () => {
    apiRequest.mockRejectedValueOnce(
      Object.assign(new Error('x'), {
        status: 400,
        body: { error: true, message: 'Stop it first.' }
      })
    );
    const out = (await eraseAction('lead', event('ERASE'))) as {
      status: number;
      data: { eraseError: string };
    };
    expect(out.status).toBe(400);
    expect(out.data.eraseError).toBe('Stop it first.');
  });
});
