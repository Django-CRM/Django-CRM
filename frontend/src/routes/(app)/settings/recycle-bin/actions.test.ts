import { beforeEach, describe, expect, it, vi } from 'vitest';

const { apiRequest } = vi.hoisted(() => ({ apiRequest: vi.fn() }));
vi.mock('#lib/api-helpers.js', () => ({ apiRequest }));

import { actions, load } from './+page.server.js';

const ID = '11111111-1111-4111-8111-111111111111';

function event(id: string, url = 'http://x/settings/recycle-bin'): any {
  const form = new FormData();
  form.set('id', id);
  return { cookies: {}, url: new URL(url), request: { formData: async () => form } };
}

const refuse = (status: number, body: object = {}) => {
  apiRequest.mockRejectedValueOnce(Object.assign(new Error('refused'), { status, body }));
};

beforeEach(() => {
  apiRequest.mockReset();
});

describe('the recycle bin page', () => {
  it('reads one page, from the offset in the address', async () => {
    apiRequest.mockResolvedValue({ count: 0, days: 30, results: [] });
    await load(event(ID, 'http://x/settings/recycle-bin?offset=25'));
    await load(event(ID, 'http://x/settings/recycle-bin?offset=-4x'));
    expect(apiRequest.mock.calls.map((call) => call[0])).toEqual([
      '/recycle-bin/?limit=25&offset=25',
      '/recycle-bin/?limit=25&offset=0'
    ]);
  });

  it('says so where the API has no bin yet', async () => {
    refuse(404);
    expect(await load(event(ID))).toMatchObject({ bin: null });
  });

  it('restores and links to the record', async () => {
    apiRequest.mockResolvedValueOnce({ object_key: 'deal', record_id: ID, links_lost: true });
    expect(await actions.restore(event(ID))).toEqual({
      restored: { path: `/pipeline/${ID}`, linksLost: true }
    });
    expect(apiRequest.mock.calls[0][0]).toBe(`/recycle-bin/${ID}/restore/`);
  });

  it('shows why a restore was refused', async () => {
    refuse(409, { error: true, errors: 'Another lead now uses the same email address.' });
    expect(await actions.restore(event(ID))).toMatchObject({
      status: 400,
      data: { error: 'Another lead now uses the same email address.' }
    });
    refuse(404);
    expect(await actions.restore(event(ID))).toMatchObject({
      data: { error: 'This is no longer in the recycle bin.' }
    });
  });

  it('deletes for good', async () => {
    apiRequest.mockResolvedValueOnce(null);
    expect(await actions.remove(event(ID))).toEqual({ removed: true });
    expect(apiRequest.mock.calls[0][1].method).toBe('DELETE');
  });

  it('sends nothing for a malformed id', async () => {
    expect(await actions.restore(event('../leads'))).toMatchObject({ status: 400 });
    expect(await actions.remove(event(''))).toMatchObject({ status: 400 });
    expect(apiRequest).not.toHaveBeenCalled();
  });
});
