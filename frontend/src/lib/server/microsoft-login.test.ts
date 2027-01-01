/**
 * Microsoft sign-in on the login page (#905 slice 1): the button appears only
 * when the frontend has a client ID and the API says its half is configured,
 * and Microsoft's redirect back is told apart from Google's by the state
 * cookie it matches. Route module imported by path, as in
 * relay-callers.test.ts.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('axios', () => ({ default: { post: vi.fn(), get: vi.fn() } }));

const axios = (await import('axios')).default;
const { setMicrosoftClientId, setGoogleLoginDomain } =
  await import('../../../test/stubs/app-env-private.js');
const login = await import('../../routes/(no-layout)/login/+page.server.js');

function jar(initial: Record<string, string> = {}) {
  const store: Record<string, string> = { ...initial };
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

function loadLogin(url: string, cookies: ReturnType<typeof jar>) {
  return login.load({
    url: new URL(url),
    request: new Request(url),
    cookies,
    locals: {},
    getClientAddress: () => '198.51.100.7'
  } as any);
}

beforeEach(() => {
  vi.mocked(axios.get).mockReset();
  vi.mocked(axios.post).mockReset();
  vi.mocked(axios.post).mockResolvedValue({
    data: { access_token: 'a', refresh_token: 'r', user: { id: 'u', email: 'p@example.com' } }
  });
  setMicrosoftClientId('microsoft-client-id');
  setGoogleLoginDomain('http://localhost:5181');
});

afterEach(() => {
  setMicrosoftClientId(undefined);
  setGoogleLoginDomain(undefined);
});

describe('the Microsoft button', () => {
  it('shows when the API has the client ID and secret', async () => {
    vi.mocked(axios.get).mockResolvedValue({ data: { google: false, microsoft: true } });
    const cookies = jar();

    const data: any = await loadLogin('http://app.test/login', cookies);

    expect(data.microsoft_url).toContain(
      'https://login.microsoftonline.com/common/oauth2/v2.0/authorize?'
    );
    const params = new URL(data.microsoft_url).searchParams;
    expect(params.get('client_id')).toBe('microsoft-client-id');
    expect(params.get('redirect_uri')).toBe('http://localhost:5181/login');
    expect(params.get('scope')).toBe('openid profile email');
    expect(params.get('code_challenge_method')).toBe('S256');
    // State and nonce are bound to this visitor through cookies.
    expect(params.get('state')).toBe(cookies.store['microsoft_oauth_state']);
    expect(params.get('nonce')).toBe(cookies.store['microsoft_oauth_nonce']);
    expect(cookies.store['microsoft_oauth_code_verifier']).toBeTruthy();
  });

  it('stays hidden when the API half is not configured', async () => {
    vi.mocked(axios.get).mockResolvedValue({ data: { google: true, microsoft: false } });

    const data: any = await loadLogin('http://app.test/login', jar());

    expect(data.microsoft_url).toBeNull();
  });

  it('stays hidden when the API cannot be asked', async () => {
    vi.mocked(axios.get).mockRejectedValue(new Error('down'));

    const data: any = await loadLogin('http://app.test/login', jar());

    expect(data.microsoft_url).toBeNull();
  });

  it('stays hidden without a frontend client ID, without asking the API', async () => {
    setMicrosoftClientId(undefined);

    const data: any = await loadLogin('http://app.test/login', jar());

    expect(data.microsoft_url).toBeNull();
    expect(axios.get).not.toHaveBeenCalled();
  });
});

describe("Microsoft's redirect back", () => {
  it('exchanges the code with the nonce from its own cookie', async () => {
    const cookies = jar({
      microsoft_oauth_state: 'ms-state',
      microsoft_oauth_code_verifier: 'ms-verifier',
      microsoft_oauth_nonce: 'ms-nonce',
      oauth_state: 'google-state',
      oauth_code_verifier: 'google-verifier'
    });

    await expect(
      loadLogin('http://app.test/login?code=authcode&state=ms-state', cookies)
    ).rejects.toMatchObject({ status: 307, location: '/org' });

    expect(axios.post).toHaveBeenCalledWith(
      expect.stringContaining('/api/auth/microsoft/callback/'),
      {
        code: 'authcode',
        code_verifier: 'ms-verifier',
        redirect_uri: 'http://localhost:5181/login',
        nonce: 'ms-nonce'
      },
      expect.anything()
    );
    expect(cookies.store['jwt_access']).toBe('a');
    // One-time cookies are cleared for both providers.
    expect(cookies.store['microsoft_oauth_state']).toBeUndefined();
    expect(cookies.store['oauth_state']).toBeUndefined();
  });

  it('refuses a state that matches neither provider', async () => {
    const cookies = jar({
      microsoft_oauth_state: 'ms-state',
      microsoft_oauth_code_verifier: 'ms-verifier',
      microsoft_oauth_nonce: 'ms-nonce'
    });

    await expect(
      loadLogin('http://app.test/login?code=authcode&state=forged', cookies)
    ).rejects.toMatchObject({ status: 307, location: '/login?error=state_mismatch' });

    expect(axios.post).not.toHaveBeenCalled();
  });
});
