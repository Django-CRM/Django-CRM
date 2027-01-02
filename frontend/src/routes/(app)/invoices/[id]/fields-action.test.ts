import { describe, it, expect, vi, beforeEach } from 'vitest';

const apiRequest = vi.fn();
vi.mock('#lib/api-helpers.js', () => ({
  apiRequest: (...a: any[]) => apiRequest(...a)
}));

const { actions } = (await import('./+page.server.js')) as any;

const cookies = { get: () => 'token' } as any;

function post() {
  const form = new FormData();
  form.append('cf__rendered', 'venue');
  form.append('cf_venue', 'Hall');
  return {
    cookies,
    params: { id: 'inv1' },
    request: new Request('http://x', { method: 'POST', body: form })
  };
}

describe('invoice ?/fields', () => {
  beforeEach(() => {
    apiRequest.mockReset();
  });

  it('fails readably, and writes nothing, when the definitions cannot be read', async () => {
    apiRequest.mockRejectedValue(new Error('down'));
    const result = await actions.fields(post());
    expect(result.status).toBe(503);
    expect(result.data.fieldsError).toMatch(/could not be read/);
    expect(apiRequest).toHaveBeenCalledTimes(1);
  });
});

describe('invoice ?/reminders', () => {
  const save = (values: Record<string, string>) => {
    const body = new FormData();
    for (const [key, value] of Object.entries(values)) body.append(key, value);
    const request = new Request('http://x', { method: 'POST', body });
    return actions.reminders({ cookies, params: { id: 'inv1' }, request });
  };

  beforeEach(() => {
    apiRequest.mockReset();
  });

  it('sends the four settings and nothing else', async () => {
    const result = await save({ enabled: 'true', before: '0', after: '14', repeat: 'WEEKLY' });
    expect(result).toEqual({ remindersSaved: true });
    expect(apiRequest.mock.calls[0].slice(0, 2)).toEqual([
      '/invoices/inv1/',
      {
        method: 'PUT',
        body: {
          reminder_enabled: true,
          reminder_days_before: 0,
          reminder_days_after: 14,
          reminder_frequency: 'WEEKLY'
        }
      }
    ]);
  });

  it('refuses an empty or impossible number of days before asking the API', async () => {
    for (const before of ['', '400', 'abc']) {
      const result = await save({ enabled: 'true', before, after: '7', repeat: 'ONCE' });
      expect(result.status).toBe(400);
    }
    expect(apiRequest).not.toHaveBeenCalled();
  });
});
