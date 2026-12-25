/** Which screen somebody sees between signing in and having an organization. */
import { beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('#lib/api-helpers.js', () => ({ apiRequest: vi.fn(async () => ({})) }));
vi.mock('axios', () => ({ default: { post: vi.fn(), get: vi.fn() } }));

const axios = (await import('axios')).default;
const picker = await import('./+page.server.js');
const create = await import('./new/+page.server.js');

const jar: Record<string, string | undefined> = {};
const event = {
  cookies: { get: (name: string) => jar[name], set: vi.fn(), delete: vi.fn() },
  request: new Request('http://app.test/org'),
  getClientAddress: () => '198.51.100.7',
  locals: { user: { id: 'u' } }
} as any;
const acme = { id: '11111111-2222-3333-4444-555555555555', name: 'Acme', role: 'ADMIN' };
const beta = { ...acme, id: '21111111-2222-3333-4444-555555555555', name: 'Beta' };
const answer = (organizations: unknown[]) =>
  vi.mocked(axios.get).mockResolvedValue({ data: { organizations } });

beforeEach(() => {
  vi.mocked(axios.get).mockReset();
  vi.mocked(axios.post).mockReset();
  vi.mocked(axios.post).mockResolvedValue({ data: { access_token: 'a', refresh_token: 'r' } });
  event.cookies.set.mockClear();
  delete event.locals.org;
  Object.assign(jar, { jwt_access: 'token', after_login: undefined });
});

describe('the organization picker', () => {
  it('sends somebody with no organization straight to the form', async () => {
    answer([]);
    await expect(picker.load(event)).rejects.toMatchObject({ status: 303, location: '/org/new' });
  });

  it('lists the organizations of somebody who has them', async () => {
    answer([acme, beta]);
    expect(await picker.load(event)).toEqual({ orgs: [acme, beta], failed: false });
    expect(axios.post).not.toHaveBeenCalled();
  });

  it('opens the only organization of somebody who has just signed in', async () => {
    answer([acme]);
    await expect(picker.load(event)).rejects.toMatchObject({ status: 303, location: '/' });
    expect(vi.mocked(axios.post).mock.calls[0][1]).toEqual({ org_id: acme.id });
    expect(event.cookies.set).toHaveBeenCalledWith('org', acme.id, expect.anything());
  });

  it('goes on to the page they asked for before signing in', async () => {
    answer([acme]);
    jar.after_login = '/tasks/1';
    await expect(picker.load(event)).rejects.toMatchObject({ location: '/tasks/1' });
  });

  it('still shows the list to somebody already inside, and when opening fails', async () => {
    answer([acme]);
    event.locals.org = acme;
    expect(await picker.load(event)).toEqual({ orgs: [acme], failed: false });
    expect(axios.post).not.toHaveBeenCalled();
    delete event.locals.org;
    const quiet = vi.spyOn(console, 'error').mockImplementation(() => {});
    vi.mocked(axios.post).mockRejectedValue(new Error('down'));
    expect(await picker.load(event)).toEqual({ orgs: [acme], failed: false });
    expect(event.cookies.set).not.toHaveBeenCalled();
    quiet.mockRestore();
  });

  it('opens the one that was picked, on the page they asked for', async () => {
    jar.after_login = '/tasks/1';
    const body = new FormData();
    body.set('org_id', beta.id);
    const request = new Request('http://app.test/org', { method: 'POST', body });
    await expect(picker.actions.selectOrg({ ...event, request })).rejects.toMatchObject({
      status: 303,
      location: '/tasks/1'
    });
    expect(event.cookies.set).toHaveBeenCalledWith('org', beta.id, expect.anything());
  });

  it('does not take a failed answer for having none', async () => {
    const quiet = vi.spyOn(console, 'error').mockImplementation(() => {});
    vi.mocked(axios.get).mockRejectedValue(new Error('down'));
    expect(await picker.load(event)).toEqual({ orgs: [], failed: true });
    quiet.mockRestore();
  });
});

describe('the create form', () => {
  it('offers the way back only to somebody with an organization to go back to', async () => {
    answer([acme]);
    expect(await create.load(event)).toMatchObject({ hasOrgs: true });
    answer([]);
    expect(await create.load(event)).toMatchObject({ hasOrgs: false });
  });
});
