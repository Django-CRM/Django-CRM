/** Which screen somebody sees between signing in and having an organization. */
import { beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('#lib/api-helpers.js', () => ({ apiRequest: vi.fn(async () => ({})) }));
vi.mock('axios', () => ({ default: { post: vi.fn(), get: vi.fn() } }));

const axios = (await import('axios')).default;
const picker = await import('./+page.server.js');
const create = await import('./new/+page.server.js');

const event = {
  cookies: { get: (name: string) => (name === 'jwt_access' ? 'token' : undefined) },
  locals: { user: { id: 'u' } }
} as any;
const acme = { id: 'org-1', name: 'Acme', role: 'ADMIN' };
const answer = (organizations: unknown[]) =>
  vi.mocked(axios.get).mockResolvedValue({ data: { organizations } });

beforeEach(() => {
  vi.mocked(axios.get).mockReset();
});

describe('the organization picker', () => {
  it('sends somebody with no organization straight to the form', async () => {
    answer([]);
    await expect(picker.load(event)).rejects.toMatchObject({ status: 303, location: '/org/new' });
  });

  it('lists the organizations of somebody who has them', async () => {
    answer([acme]);
    expect(await picker.load(event)).toEqual({ orgs: [acme], failed: false });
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
