import { beforeEach, describe, expect, it, vi } from 'vitest';

const apiRequest = vi.fn();
vi.mock('#lib/api-helpers.js', () => ({ apiRequest: (...a: any[]) => apiRequest(...a) }));

const { isRole, listTeam, saveTeam } = await import('./team.js');
const event = { cookies: { get: () => undefined } } as any;

beforeEach(() => {
  apiRequest.mockReset();
});

describe('listTeam', () => {
  it('asks for everybody and gives each team its members', async () => {
    const person = { id: 'p1', role: 'MANAGER', is_active: true, user_details: { id: 'u1' } };
    apiRequest.mockImplementation(async (url: string) =>
      url.startsWith('/teams/')
        ? { teams: [{ id: 't1', name: 'North', description: '', users: [person] }] }
        : { active_users: { active_users: [person] }, inactive_users: { inactive_users: [] } }
    );
    const page = await listTeam(event);
    if (page.forbidden) throw new Error('forbidden');
    expect(apiRequest.mock.calls.map(([url]) => url)).toEqual([
      '/users/?limit=1000',
      '/teams/?limit=1000'
    ]);
    expect(page.teams[0].member_ids).toEqual(['p1']);
    expect(page.active[0].teams).toEqual(['North']);
  });
});

describe('saveTeam', () => {
  const body = { name: 'North', users: ['p1'] };

  it('creates without an id and edits with one', async () => {
    await saveTeam(event, null, body);
    await saveTeam(event, 't1', { ...body, users: [] });
    expect(apiRequest.mock.calls.map(([url, o]) => [url, o])).toEqual([
      ['/teams/', { method: 'POST', body }],
      // An empty list, sent, is what empties a team.
      ['/teams/t1/', { method: 'PATCH', body: { name: 'North', users: [] } }]
    ]);
  });
});

it('knows the three roles and no other', () => {
  expect(['USER', 'MANAGER', 'ADMIN'].every(isRole)).toBe(true);
  expect(isRole('OWNER')).toBe(false);
});
