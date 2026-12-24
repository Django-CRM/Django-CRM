import { beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('axios', () => ({ default: { post: vi.fn() } }));
const apiRequest = vi.fn();
vi.mock('#lib/api-helpers.js', () => ({ apiRequest: (...a: any[]) => apiRequest(...a) }));

const axios = (await import('axios')).default;
const verify = await import('./(no-layout)/login/verify/+page.server.js');
const login = await import('./(no-layout)/login/+page.server.js');
const deactivated = await import('./(no-layout)/login/deactivated/+page.server.js');
const remove = await import('./(no-layout)/account/delete/+page.server.js');

const getClientAddress = () => '198.51.100.7';
const DELETE_AT = '2027-01-23T10:00:00+00:00';

function jar(start: Record<string, string> = {}) {
  const held = new Map(Object.entries(start));
  return {
    held,
    get: (name: string) => held.get(name),
    set: vi.fn((name: string, value: string, _options?: any) => void held.set(name, value)),
    delete: vi.fn((name: string) => void held.delete(name))
  };
}

const pending = (extra: object) => ({
  response: { status: 403, data: { error: 'no', code: 'account_deletion_pending', ...extra } }
});

function post(path: string, cookies: any, body = new FormData()): any {
  const url = new URL(`http://app.test${path}`);
  return {
    url,
    cookies,
    getClientAddress,
    locals: {},
    request: new Request(url, { method: 'POST', body })
  };
}

const remembered = (cookies: any) => JSON.parse(cookies.held.get('account_deactivated') ?? 'null');

beforeEach(() => {
  vi.mocked(axios.post).mockReset();
  apiRequest.mockReset();
});

describe('signing in while the account is deactivated', () => {
  it('goes to the restore page from an emailed link, the token in a cookie', async () => {
    vi.mocked(axios.post).mockRejectedValue(pending({ delete_at: DELETE_AT, restore_token: 'r' }));
    const cookies = jar();
    const thrown = await (verify.actions.default as any)(
      post('/login/verify?token=t', cookies)
    ).catch((e: any) => e);
    expect(thrown).toMatchObject({ status: 303, location: '/login/deactivated' });
    expect(remembered(cookies)).toEqual({ delete_at: DELETE_AT, restore_token: 'r' });
    expect(cookies.set.mock.calls[0][2]).toMatchObject({
      httpOnly: true,
      path: '/login/deactivated'
    });
    expect(cookies.held.has('jwt_access')).toBe(false);
  });

  it('goes to the restore page from Google', async () => {
    vi.mocked(axios.post).mockRejectedValue(pending({ delete_at: DELETE_AT, restore_token: 'r' }));
    const cookies = jar({ oauth_state: 's', oauth_code_verifier: 'v' });
    const event = post('/login?code=c&state=s', cookies);
    const thrown = await (login.load as any)(event).catch((e: any) => e);
    expect(thrown).toMatchObject({ status: 307, location: '/login/deactivated' });
    expect(remembered(cookies).restore_token).toBe('r');
  });

  it('leaves an account somebody else disabled on the plain error', async () => {
    vi.mocked(axios.post).mockRejectedValue({
      response: { status: 403, data: { error: 'This account is disabled.' } }
    });
    const cookies = jar();
    const result = await (verify.actions.default as any)(post('/login/verify?token=t', cookies));
    expect(result.data.error).toBe('This account is disabled.');
    expect(remembered(cookies)).toBeNull();
  });
});

describe('the deactivated page', () => {
  it('never hands the token to the browser', async () => {
    const cookies = jar({
      account_deactivated: JSON.stringify({ delete_at: DELETE_AT, restore_token: 'r' })
    });
    expect(await (deactivated.load as any)({ cookies })).toEqual({
      delete_at: DELETE_AT,
      can_restore: true
    });
  });

  it.each([{}, { account_deactivated: 'not json' }])(
    'sends anybody else to sign in',
    async (held) => {
      const thrown = await (deactivated.load as any)({ cookies: jar(held as any) }).catch(
        (e: any) => e
      );
      expect(thrown).toMatchObject({ location: '/login' });
    }
  );

  it('restores, signs in and forgets the token', async () => {
    vi.mocked(axios.post).mockResolvedValue({ data: { access_token: 'a', refresh_token: 'b' } });
    const cookies = jar({ account_deactivated: JSON.stringify({ restore_token: 'r' }) });
    const thrown = await (deactivated.actions.default as any)(
      post('/login/deactivated', cookies)
    ).catch((e: any) => e);
    expect(thrown).toMatchObject({ status: 303, location: '/org' });
    expect(vi.mocked(axios.post).mock.calls[0][1]).toEqual({ restore_token: 'r' });
    expect(Object.fromEntries(cookies.held)).toEqual({ jwt_access: 'a', jwt_refresh: 'b' });
  });

  it('says why a restore was refused', async () => {
    vi.mocked(axios.post).mockRejectedValue({
      response: { status: 400, data: { error: 'The 30 days are over.' } }
    });
    const cookies = jar({ account_deactivated: JSON.stringify({ restore_token: 'r' }) });
    const result = await (deactivated.actions.default as any)(post('/login/deactivated', cookies));
    expect(result.data.error).toBe('The 30 days are over.');
    expect(cookies.held.has('jwt_access')).toBe(false);
  });

  it('asks for a new sign-in without a token', async () => {
    const result = await (deactivated.actions.default as any)(post('/login/deactivated', jar()));
    expect(result.status).toBe(400);
    expect(axios.post).not.toHaveBeenCalled();
  });
});

describe('deleting the account', () => {
  const session = () => jar({ jwt_access: 'a', jwt_refresh: 'b', org: 'o' });

  it('sends every named organisation, signs out and shows the date', async () => {
    apiRequest.mockResolvedValue({ delete_at: DELETE_AT });
    const cookies = session();
    const body = new FormData();
    body.set('confirm', ' DELETE ');
    body.append('delete_org_ids', 'one');
    body.append('delete_org_ids', 'two');
    const thrown = await (remove.actions.default as any)(
      post('/account/delete', cookies, body)
    ).catch((e: any) => e);
    expect(apiRequest.mock.calls[0][1].body).toEqual({
      confirm: 'DELETE',
      delete_org_ids: ['one', 'two']
    });
    expect(thrown).toMatchObject({ status: 303, location: '/login/deactivated' });
    expect([...cookies.held.keys()]).toEqual(['account_deactivated']);
    expect(remembered(cookies)).toEqual({ delete_at: DELETE_AT });
  });

  it.each([
    [409, { error: 'You are the only admin of Acme.' }, 'You are the only admin of Acme.'],
    [400, { confirm: ['Type DELETE to confirm.'] }, 'Type DELETE to confirm.'],
    [500, {}, 'Could not delete your account. Try again.']
  ])('keeps the session and explains a %i', async (status, refusal, said) => {
    apiRequest.mockRejectedValue({ status, body: refusal });
    const cookies = session();
    const result = await (remove.actions.default as any)(post('/account/delete', cookies));
    expect(result).toMatchObject({ status, data: { error: said } });
    expect(cookies.held.has('jwt_access')).toBe(true);
  });

  it('shows why the account cannot be deleted here', async () => {
    apiRequest.mockRejectedValue({ status: 403, body: { error: 'This account runs the server.' } });
    const data = await (remove.load as any)({ cookies: session(), locals: {} });
    expect(data).toMatchObject({ plan: null, refused: 'This account runs the server.' });
  });
});
