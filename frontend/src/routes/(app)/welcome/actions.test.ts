import { beforeEach, describe, expect, it, vi } from 'vitest';

const apiRequest = vi.fn();
vi.mock('#lib/api-helpers.js', () => ({ apiRequest: (...a: any[]) => apiRequest(...a) }));

const { actions } = await import('./+page.server.js');

const event = (fields: Record<string, string>) => {
  const body = new FormData();
  for (const [key, value] of Object.entries(fields)) body.set(key, value);
  return {
    request: new Request('http://test/welcome', { method: 'POST', body }),
    cookies: { get: () => 'token' }
  } as any;
};
const posts = () => apiRequest.mock.calls.filter(([, options]) => options?.method === 'POST');

beforeEach(() => {
  apiRequest.mockReset();
  apiRequest.mockImplementation(async (path: string) =>
    path === '/profile/' ? { user_obj: { id: 'me' } } : { id: 'new-id' }
  );
});

describe('adding the first person', () => {
  const ravi = { first_name: 'Ravi', last_name: 'Kumar', email: '', phone: '+91 98765 43210' };

  it.each(['contacts', 'leads'])('saves to %s, owned by whoever typed it', async (kind) => {
    const result = await actions.add(event({ kind, ...ravi }));
    expect(posts()).toHaveLength(1);
    expect(posts()[0][0]).toBe(`/${kind}/`);
    expect(posts()[0][1].body).toMatchObject({
      first_name: 'Ravi',
      last_name: 'Kumar',
      phone: '+91 98765 43210',
      assigned_to: ['me']
    });
    expect(result).toEqual({ person: { kind, id: 'new-id', name: 'Ravi Kumar' } });
  });

  it('sends nothing for a person with a problem, and keeps what was typed', async () => {
    const result = await actions.add(event({ kind: 'contacts', ...ravi, last_name: '' }));
    expect(posts()).toHaveLength(0);
    expect(result).toMatchObject({
      status: 400,
      data: { kind: 'contacts', values: { first_name: 'Ravi' } }
    });
  });

  it('sends nothing for a kind it does not know', async () => {
    const result = await actions.add(event({ kind: 'accounts', ...ravi }));
    expect(apiRequest).not.toHaveBeenCalled();
    expect(result).toMatchObject({ status: 400 });
  });

  it('shows the API refusal and keeps what was typed', async () => {
    apiRequest.mockImplementation(async (path: string) => {
      if (path === '/profile/') return { user_obj: { id: 'me' } };
      throw { status: 400, body: { errors: { phone: ['Phone is not valid.'] } } };
    });
    const result: any = await actions.add(event({ kind: 'leads', ...ravi }));
    expect(result.status).toBe(400);
    expect(result.data.error).toBeTruthy();
    expect(result.data.values.first_name).toBe('Ravi');
    expect(result.data.kind).toBe('leads');
  });
});

describe('choosing the follow-up', () => {
  const chosen = { kind: 'leads', id: 'l-1', name: 'Ravi Kumar', due_date: '2026-12-28' };

  it.each([
    ['leads', { lead: 'l-1' }],
    ['contacts', { contacts: ['l-1'] }]
  ])('writes a task of mine linked to the person in %s', async (kind, link) => {
    const result = await actions.followUp(event({ ...chosen, kind }));
    expect(posts()[0][0]).toBe('/tasks/');
    expect(posts()[0][1].body).toEqual({
      title: 'Follow up with Ravi Kumar',
      status: 'New',
      priority: 'Medium',
      due_date: '2026-12-28',
      assigned_to: ['me'],
      ...link
    });
    expect(result).toEqual({
      person: { kind, id: 'l-1', name: 'Ravi Kumar' },
      due: '2026-12-28'
    });
  });

  it('refuses a date that is not one, without a request', async () => {
    const result = await actions.followUp(event({ ...chosen, due_date: 'soon' }));
    expect(apiRequest).not.toHaveBeenCalled();
    expect(result).toMatchObject({ status: 400, data: { person: { id: 'l-1' } } });
  });

  it('keeps the person when the task is refused, so the choice can be made again', async () => {
    apiRequest.mockRejectedValue({ status: 400, body: { errors: {} } });
    const result = await actions.followUp(event(chosen));
    expect(result).toMatchObject({ status: 400, data: { person: { id: 'l-1' } } });
  });
});
