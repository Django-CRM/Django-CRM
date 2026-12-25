/**
 * Saving a task keeps the people already on it (#1038). A member's people list
 * holds admins only, and the API replaces every assignee with what is sent.
 */
import { beforeEach, describe, expect, it, vi } from 'vitest';

const apiRequest = vi.fn();
vi.mock('#lib/api-helpers.js', () => ({
  apiRequest: (...a: any[]) => apiRequest(...a)
}));
vi.mock('#lib/server/v2/modules.js', () => ({
  getModules: async () => ({ canEdit: false, modules: [] }),
  rethrowModuleOff: () => {}
}));
vi.mock('#lib/server/v2/related-records.js', () => ({
  loadRelated: async () => null,
  relatedActions: () => ({})
}));

const detail = await import('./[id]/+page.server.js');
const edit = await import('./[id]/edit/+page.server.js');
const create = await import('./new/+page.server.js');

const person = (id: string) => ({ id, user_details: { name: id, email: `${id}@x.test` } });
const event = (body?: FormData) =>
  ({
    cookies: { get: () => 'token' },
    params: { id: 't1' },
    locals: {},
    url: new URL('http://x/tasks/t1/edit'),
    request: { formData: async () => body }
  }) as any;

/** Save the edit form with `chosen` selected, over a task that had `original`. */
async function save(chosen: string[], original: string[], extra: [string, string][] = []) {
  const form = new FormData();
  form.set('title', 'Call');
  for (const id of chosen) form.append('assigned_to', id);
  for (const id of original) form.append('assigned_to_original', id);
  for (const [name, value] of extra) form.append(name, value);
  await (edit.actions as any).save(event(form)).catch(() => {});
  return apiRequest.mock.calls.find(([, o]) => o?.method === 'PATCH')?.[1].body;
}

beforeEach(() => {
  apiRequest.mockReset().mockImplementation(async (url: string) =>
    url.startsWith('/tasks/t1/')
      ? {
          task_obj: { id: 't1', title: 'Call', assigned_to: ['boss', 'me', 'peer'].map(person) },
          users: [person('boss')]
        }
      : { users: [{ id: 'boss', user__email: 'boss@x.test' }] }
  );
});

describe('the people offered on a task', () => {
  it('includes everyone already on it, once, on its page', async () => {
    const data = (await detail.load(event())) as any;
    expect(data.owners.map((p: any) => p.id).sort()).toEqual(['boss', 'me', 'peer']);
  });

  it('includes everyone already on it, once, on the edit form', async () => {
    const data = (await edit.load(event())) as any;
    expect(data.owners.map((p: any) => p.id).sort()).toEqual(['boss', 'me', 'peer']);
  });
});

describe('saving the edit form', () => {
  it('leaves the assignees out when nobody changed them', async () => {
    const body = await save(['peer', 'boss'], ['boss', 'peer']);
    expect(body.title).toBe('Call');
    expect(body).not.toHaveProperty('assigned_to');
  });

  it('sends the whole list when somebody was added or removed', async () => {
    expect((await save(['boss'], ['boss', 'peer'])).assigned_to).toEqual(['boss']);
    apiRequest.mockClear();
    expect((await save(['boss', 'peer'], ['boss'])).assigned_to).toEqual(['boss', 'peer']);
  });

  it('can still clear everyone', async () => {
    expect((await save([], ['boss'])).assigned_to).toEqual([]);
  });
});

describe('the people a task is about', () => {
  it('goes with a new task', async () => {
    const form = new FormData();
    form.set('title', 'Call');
    form.append('contacts', 'c1');
    form.append('contacts', 'c2');
    await (create.actions as any).create(event(form)).catch(() => {});
    const [, sent] = apiRequest.mock.calls.find(([, o]) => o?.method === 'POST') as any[];
    expect(sent.body.contacts).toEqual(['c1', 'c2']);
  });

  it('is sent on an edit only when it changed, and can be cleared', async () => {
    const was: [string, string] = ['contacts_original', 'c1'];
    expect(await save([], [], [was, ['contacts', 'c1']])).not.toHaveProperty('contacts');
    apiRequest.mockClear();
    expect((await save([], [], [was])).contacts).toEqual([]);
    apiRequest.mockClear();
    expect((await save([], [], [was, ['contacts', 'c1'], ['contacts', 'c2']])).contacts).toEqual([
      'c1',
      'c2'
    ]);
  });
});
