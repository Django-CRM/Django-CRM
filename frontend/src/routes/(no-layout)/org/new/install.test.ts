/**
 * Signup installs the chosen industry app on the new org, with the org-scoped
 * token minted for that one call, and a failed install never fails signup.
 */
import { beforeEach, describe, expect, it, vi } from 'vitest';

const apiRequest = vi.fn();
vi.mock('#lib/api-helpers.js', () => ({
  apiRequest: (...a: any[]) => apiRequest(...a)
}));
vi.mock('axios', () => ({ default: { post: vi.fn(), get: vi.fn() } }));

const axios = (await import('axios')).default;
const newOrg = await import('./+page.server.js');

function jar() {
  const store: Record<string, string> = { jwt_access: 'caller-token' };
  return {
    store,
    get: vi.fn((name: string) => store[name]),
    set: vi.fn((name: string, value: string) => {
      store[name] = value;
    }),
    delete: vi.fn((name: string) => {
      delete store[name];
    })
  };
}

const WELCOME = { status: 303, location: '/welcome' };

async function createOrg(fields: Record<string, string>, cookies = jar()) {
  const body = new FormData();
  body.set('org_name', 'Acme');
  for (const [k, v] of Object.entries(fields)) body.set(k, v);
  return newOrg.actions.default({
    request: new Request('http://app.test/org/new', { method: 'POST', body }),
    cookies,
    locals: { user: { id: 'u' } },
    getClientAddress: () => '198.51.100.7'
  } as any);
}

const failure = (status: number) => Object.assign(new Error('x'), { status, body: {} });

beforeEach(() => {
  apiRequest.mockReset();
  vi.mocked(axios.post).mockReset();
  vi.mocked(axios.post).mockImplementation(async (url) =>
    String(url).endsWith('/api/org/')
      ? { data: { org: { id: 'org-1' } } }
      : { data: { access_token: 'new-org-token' } }
  );
});

describe('installing the chosen app at signup', () => {
  it('installs it with sample records, as the new org', async () => {
    apiRequest.mockResolvedValue({ app: { id: 'real-estate', status: 'installed' } });
    const cookies = jar();
    await expect(createOrg({ vertical: 'real-estate' }, cookies)).rejects.toMatchObject(WELCOME);

    expect(apiRequest).toHaveBeenCalledTimes(1);
    const [path, options, locals] = apiRequest.mock.calls[0];
    expect(path).toBe('/apps/real-estate/install/');
    expect(options).toMatchObject({ method: 'POST', body: { sample_data: true } });
    expect(locals.cookies.get('jwt_access')).toBe('new-org-token');
    // The minted token is never written to the caller's session.
    expect(cookies.store.jwt_access).toBe('caller-token');
  });

  it('applies the pack the old way on an API without apps', async () => {
    apiRequest.mockRejectedValueOnce(failure(404)).mockResolvedValueOnce({ report: {} });
    await expect(createOrg({ vertical: 'real-estate' })).rejects.toMatchObject(WELCOME);
    expect(apiRequest.mock.calls.map((c) => c[0])).toEqual([
      '/apps/real-estate/install/',
      '/packs/real-estate/apply/'
    ]);
  });

  it('still creates the org when the install fails', async () => {
    const quiet = vi.spyOn(console, 'error').mockImplementation(() => {});
    apiRequest.mockRejectedValue(failure(500));
    await expect(createOrg({ vertical: 'real-estate' })).rejects.toMatchObject(WELCOME);
    expect(apiRequest.mock.calls.map((c) => c[0])).toEqual(['/apps/real-estate/install/']);
    quiet.mockRestore();
  });

  it('installs nothing when the org skips the choice', async () => {
    await expect(createOrg({ vertical: '' })).rejects.toMatchObject(WELCOME);
    expect(apiRequest).not.toHaveBeenCalled();
    expect(vi.mocked(axios.post).mock.calls.map((c) => c[0])).toEqual([
      expect.stringMatching(/\/api\/org\/$/)
    ]);
  });
});

describe('a refused organization', () => {
  const typed = { org_name: ' Smith & Sons ', timezone: 'Asia/Kolkata', vertical: 'real-estate' };
  const values = { org_name: 'Smith & Sons', timezone: 'Asia/Kolkata', vertical: 'real-estate' };

  it('comes back with what was typed and the reason beside the name', async () => {
    vi.mocked(axios.post).mockRejectedValue({
      response: { status: 400, data: { error: true, errors: { name: ['You already have it.'] } } }
    });
    const quiet = vi.spyOn(console, 'error').mockImplementation(() => {});
    expect(await createOrg(typed)).toEqual({
      status: 400,
      data: { nameError: 'You already have it.', error: undefined, values }
    });
    quiet.mockRestore();
  });

  it('does not blame the name when the API is down', async () => {
    vi.mocked(axios.post).mockRejectedValue(new Error('down'));
    const quiet = vi.spyOn(console, 'error').mockImplementation(() => {});
    expect(await createOrg(typed)).toMatchObject({
      status: 500,
      data: { nameError: undefined, error: expect.any(String), values }
    });
    quiet.mockRestore();
  });

  it('asks for a name when there is none', async () => {
    expect(await createOrg({ org_name: '  ' })).toMatchObject({
      status: 400,
      data: { nameError: 'Give your organisation a name.' }
    });
    expect(axios.post).not.toHaveBeenCalled();
  });
});
