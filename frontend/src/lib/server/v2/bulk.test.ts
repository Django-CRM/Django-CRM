import { beforeEach, describe, expect, it, vi } from 'vitest';

const apiRequest = vi.fn();
vi.mock('#lib/api-helpers.js', () => ({
  apiRequest: (...a: any[]) => apiRequest(...a)
}));

const pages = {
  '/leads': await import('../../../routes/(app)/leads/+page.server.js'),
  '/contacts': await import('../../../routes/(app)/contacts/+page.server.js'),
  '/accounts': await import('../../../routes/(app)/accounts/+page.server.js'),
  '/opportunities': await import('../../../routes/(app)/pipeline/+page.server.js'),
  '/tasks': await import('../../../routes/(app)/tasks/+page.server.js')
};

function event(entries: [string, string][]) {
  const body = new FormData();
  for (const [key, value] of entries) body.append(key, value);
  return {
    request: new Request('http://test/list', { method: 'POST', body }),
    cookies: { get: () => 'token' }
  } as any;
}

beforeEach(() => apiRequest.mockReset());

describe.each(Object.entries(pages))('%s bulk actions', (base, { actions }) => {
  it('sends a tag change as a list and reports each outcome', async () => {
    apiRequest.mockResolvedValueOnce({
      results: [
        { id: 'a', status: 'updated' },
        { id: 'b', status: 'invalid', detail: { amount: ['It has no amount.'] } }
      ]
    });
    const result = await actions.bulkUpdate(
      event([
        ['ids', 'a'],
        ['ids', 'b'],
        ['field', 'add_tags'],
        ['value', 't1'],
        ['value', 't2']
      ])
    );
    expect(apiRequest.mock.calls[0].slice(0, 2)).toEqual([
      `${base}/bulk/update/`,
      { method: 'POST', body: { ids: ['a', 'b'], fields: { add_tags: ['t1', 't2'] } } }
    ]);
    expect(result).toEqual({
      ok: true,
      kind: 'update',
      summary: { updated: 1, invalid: 1 },
      reason: 'It has no amount.'
    });
  });

  it('deletes by id', async () => {
    apiRequest.mockResolvedValueOnce({ results: [{ id: 'a', status: 'deleted' }] });
    const result = await actions.bulkDelete(event([['ids', 'a']]));
    expect(apiRequest.mock.calls[0].slice(0, 2)).toEqual([
      `${base}/bulk/delete/`,
      { method: 'POST', body: { ids: ['a'] } }
    ]);
    expect(result).toMatchObject({ ok: true, kind: 'delete', summary: { deleted: 1 } });
  });

  it('asks for a row before calling the API', async () => {
    for (const run of [actions.bulkUpdate, actions.bulkDelete]) {
      expect(await run(event([['field', 'status']]))).toMatchObject({ status: 400 });
    }
    expect(apiRequest).not.toHaveBeenCalled();
  });

  it('returns the API sentence when the batch is refused', async () => {
    const errors = 'No such tag.';
    for (const run of [actions.bulkUpdate, actions.bulkDelete]) {
      apiRequest.mockRejectedValueOnce(
        Object.assign(new Error(`errors: ${errors}`), {
          status: 400,
          body: { error: true, errors }
        })
      );
      expect(await run(event([['ids', 'a']]))).toMatchObject({
        status: 400,
        data: { message: errors }
      });
    }
  });
});
