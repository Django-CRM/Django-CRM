import { beforeEach, describe, expect, it, vi } from 'vitest';

const createAccount = vi.fn();
const createContact = vi.fn();
vi.mock('#lib/server/v2/accounts.js', () => ({
  createAccount: (...a: unknown[]) => createAccount(...a) as unknown
}));
vi.mock('#lib/server/v2/contacts.js', () => ({
  createContact: (...a: unknown[]) => createContact(...a) as unknown
}));
vi.mock('#lib/server/v2/leads.js', () => ({ myProfileId: () => Promise.resolve('me') }));

const { POST } = await import('./+server.js');

async function add(kind: string, body: unknown, signedIn = true) {
  const response = await POST({
    params: { kind },
    cookies: { get: () => (signedIn ? 'token' : undefined) },
    request: new Request('http://app.test/', { method: 'POST', body: JSON.stringify(body) })
  } as unknown as Parameters<typeof POST>[0]);
  return { status: response.status, body: (await response.json()) as Record<string, string> };
}

beforeEach(() => {
  createAccount.mockReset().mockResolvedValue({ id: 'a1' });
  createContact.mockReset().mockResolvedValue({ id: 'c1' });
});

describe('adding a record from inside a form', () => {
  it('makes an account of the caller, from its name alone', async () => {
    const answer = await add('account', { name: ' Acme ', org: 'other' });
    expect(answer).toEqual({ status: 200, body: { id: 'a1', name: 'Acme' } });
    expect(createAccount.mock.calls[0][1]).toEqual({ name: 'Acme', assigned_to: 'me' });
  });

  it('makes a contact on the chosen account', async () => {
    const sent = { first_name: 'Ravi', last_name: 'Rao', email: '', account: 'a1', role: 'ADMIN' };
    expect((await add('contact', sent)).body).toEqual({ id: 'c1', name: 'Ravi Rao' });
    expect(createContact.mock.calls[0][1]).toEqual({
      first_name: 'Ravi',
      last_name: 'Rao',
      email: '',
      account: 'a1',
      assigned_to: 'me'
    });
  });

  it.each([
    ['account', { name: '  ' }, true, 400],
    ['account', null, true, 400],
    ['contact', { first_name: 'Ravi' }, true, 400],
    ['lead', { name: 'x' }, true, 404],
    ['account', { name: 'Acme' }, false, 401]
  ])('refuses %s %j', async (kind, body, signedIn, status) => {
    expect((await add(kind, body, signedIn)).status).toBe(status);
    expect(createAccount).not.toHaveBeenCalled();
    expect(createContact).not.toHaveBeenCalled();
  });

  it('passes on why the API refused', async () => {
    createAccount.mockRejectedValue(new Error('name: That name is taken.'));
    const answer = await add('account', { name: 'Acme' });
    expect(answer).toEqual({ status: 400, body: { error: 'That name is taken.' } });
  });
});
