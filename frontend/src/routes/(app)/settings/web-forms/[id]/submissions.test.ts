import { describe, it, expect, vi, beforeEach } from 'vitest';

const apiRequest = vi.fn();
let admin = true;
vi.mock('#lib/api-helpers.js', () => ({
  apiRequest: (...a: any[]) => apiRequest(...a)
}));
vi.mock('#lib/server/v2/organization.js', () => ({ viewerIsAdmin: () => admin }));

const { load } = await import('./+page.server.js');

function run() {
  return load({ params: { id: 'f1' }, cookies: { get: () => 'token' } } as any) as Promise<any>;
}

function askedForSubmissions() {
  return apiRequest.mock.calls.some(([url]) => String(url).includes('/submissions/'));
}

describe('web form submissions are for admins', () => {
  beforeEach(() => {
    apiRequest.mockReset();
    apiRequest.mockImplementation(async (url: string) =>
      url.includes('/submissions/') ? { results: [{ id: 's1' }], count: 1 } : {}
    );
  });

  it('loads them for an admin', async () => {
    admin = true;
    expect((await run()).submissions).toEqual([{ id: 's1' }]);
    expect(askedForSubmissions()).toBe(true);
  });

  it('does not ask for them for a member', async () => {
    admin = false;
    const data = await run();
    expect(data.submissions).toEqual([]);
    expect(data.canManage).toBe(false);
    expect(askedForSubmissions()).toBe(false);
  });
});
