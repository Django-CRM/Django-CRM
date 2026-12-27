import { describe, it, expect, vi, beforeEach, afterEach, type MockInstance } from 'vitest';

vi.mock('$app/env/public', () => ({ PUBLIC_DJANGO_API_URL: 'http://api.test' }));

const { apiRequest } = await import('#lib/api-helpers.js');
const cookies = { get: () => 'token' } as any;

function answer(status: number, body: any) {
  vi.stubGlobal(
    'fetch',
    vi.fn().mockResolvedValue({
      ok: false,
      status,
      statusText: 'x',
      json: async () => body
    })
  );
}

describe('apiRequest expectedStatuses', () => {
  let logged: MockInstance;
  beforeEach(() => {
    logged = vi.spyOn(console, 'error').mockImplementation(() => {});
  });
  afterEach(() => {
    vi.unstubAllGlobals();
    logged.mockRestore();
  });

  it('throws an expected status with its status and body, and logs nothing', async () => {
    answer(404, { detail: 'Not found.' });
    await expect(
      apiRequest('/objects/', { quietErrors: true, expectedStatuses: [404] }, { cookies })
    ).rejects.toMatchObject({ status: 404, body: { detail: 'Not found.' } });
    expect(logged).not.toHaveBeenCalled();
  });

  it('logs nothing for an expected status without quietErrors either', async () => {
    answer(404, {});
    await expect(
      apiRequest('/objects/', { expectedStatuses: [404] }, { cookies })
    ).rejects.toMatchObject({ status: 404 });
    expect(logged).not.toHaveBeenCalled();
  });

  it('still logs a status that is not expected', async () => {
    answer(500, { detail: 'boom' });
    await expect(
      apiRequest('/objects/', { quietErrors: true, expectedStatuses: [404] }, { cookies })
    ).rejects.toMatchObject({ status: 500 });
    expect(logged).toHaveBeenCalled();
  });

  it('is unchanged without the option', async () => {
    answer(404, {});
    await expect(apiRequest('/objects/', { quietErrors: true }, { cookies })).rejects.toMatchObject(
      { status: 404 }
    );
    expect(logged).toHaveBeenCalled();
  });
});

describe('apiRequest and a switched-off module', () => {
  let logged: MockInstance;
  beforeEach(() => {
    logged = vi.spyOn(console, 'error').mockImplementation(() => {});
  });
  afterEach(() => {
    vi.unstubAllGlobals();
    logged.mockRestore();
  });

  const refusal = {
    detail: 'Tickets is switched off for this organization.',
    code: 'module_off',
    module: 'tickets'
  };

  it('throws a module_off refusal with its body and logs nothing', async () => {
    for (const options of [{}, { quietErrors: true }]) {
      answer(404, refusal);
      await expect(apiRequest('/cases/', options, { cookies })).rejects.toMatchObject({
        status: 404,
        body: refusal
      });
    }
    expect(logged).not.toHaveBeenCalled();
  });

  it('still logs any other 404', async () => {
    answer(404, { detail: 'Not found.', code: 'not_found' });
    await expect(apiRequest('/cases/x/', {}, { cookies })).rejects.toMatchObject({ status: 404 });
    expect(logged).toHaveBeenCalled();
  });
});

describe('apiRequest when the connection does not open', () => {
  const failed = (syscall: string) =>
    new TypeError('fetch failed', { cause: Object.assign(new Error('x'), { syscall }) });
  let logged: MockInstance;
  beforeEach(() => {
    logged = vi.spyOn(console, 'error').mockImplementation(() => {});
  });
  afterEach(() => {
    vi.unstubAllGlobals();
    logged.mockRestore();
  });

  it('tries once more, since nothing was sent', async () => {
    const fetched = vi
      .fn()
      .mockRejectedValueOnce(failed('connect'))
      .mockResolvedValue({ ok: true, status: 200, json: async () => ({ done: true }) });
    vi.stubGlobal('fetch', fetched);
    await expect(apiRequest('/x/', { method: 'POST', body: {} }, { cookies })).resolves.toEqual({
      done: true
    });
    expect(fetched).toHaveBeenCalledTimes(2);
  });

  it('gives up after the second failure', async () => {
    const fetched = vi.fn().mockRejectedValue(failed('connect'));
    vi.stubGlobal('fetch', fetched);
    await expect(apiRequest('/x/', {}, { cookies })).rejects.toThrow('fetch failed');
    expect(fetched).toHaveBeenCalledTimes(2);
  });

  it('never repeats a request that may have arrived', async () => {
    const fetched = vi.fn().mockRejectedValue(failed('read'));
    vi.stubGlobal('fetch', fetched);
    await expect(apiRequest('/x/', { method: 'POST', body: {} }, { cookies })).rejects.toThrow();
    expect(fetched).toHaveBeenCalledTimes(1);
  });
});
