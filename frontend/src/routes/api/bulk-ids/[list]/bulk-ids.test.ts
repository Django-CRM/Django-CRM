import { beforeEach, describe, expect, it, vi } from 'vitest';

const apiRequest = vi.fn();
vi.mock('#lib/api-helpers.js', () => ({ apiRequest: (...a: any[]) => apiRequest(...a) }));
vi.mock('#lib/server/v2/deals.js', async (original) => ({
  ...(await original<object>()),
  listPipelines: async () => [{ id: 'p1', is_default: true }]
}));

const { GET } = await import('./+server.js');

const ask = (list: string, query = '') =>
  GET({
    params: { list },
    url: new URL(`http://app.test/api/bulk-ids/${list}${query}`),
    cookies: { get: () => 'token' }
  } as any);

beforeEach(() => {
  apiRequest.mockReset();
  apiRequest.mockResolvedValue({ count: 1, ids: ['a'] });
});

/** What each page shows, so what "select all" may pick. */
describe.each([
  ['leads', '?search=ada&limit=25', '/leads/bulk/ids/?search=ada&open=true'],
  ['leads', '?unanswered=true', '/leads/bulk/ids/?unanswered=true&open=true'],
  ['contacts', '', '/contacts/bulk/ids/?is_active=true'],
  ['contacts', '?inactive=1', '/contacts/bulk/ids/?'],
  ['accounts', '?search=ada', '/accounts/bulk/ids/?search=ada&is_active=true'],
  ['deals', '?open=true&pipeline=p1', '/opportunities/bulk/ids/?open=true&pipeline=p1'],
  ['tasks', '?q=call', '/tasks/bulk/ids/?search=call&status=New&status=In+Progress'],
  ['tasks', '?all=1', '/tasks/bulk/ids/?'],
  ['tasks', '?status=Completed', '/tasks/bulk/ids/?status=Completed']
])('%s%s', (list, query, path) => {
  it(`asks for ${path}`, async () => {
    const res = await ask(list, query);
    expect(apiRequest.mock.calls[0][0]).toBe(path);
    expect(await res.json()).toEqual({ count: 1, ids: ['a'] });
  });
});

it('answers 404 for a list that has none, without asking the API', async () => {
  for (const list of ['tickets', 'constructor']) expect((await ask(list)).status).toBe(404);
  expect(apiRequest).not.toHaveBeenCalled();
});

it('passes on why the API refused', async () => {
  apiRequest.mockRejectedValue(new Error('nope'));
  const res = await ask('leads');
  expect(res.status).toBe(400);
  expect((await res.json()).error).toBeTruthy();
});
