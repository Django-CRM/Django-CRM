import { describe, expect, it, vi } from 'vitest';
import { actions } from './+page.server.js';

const TYPED = JSON.stringify({ kind: 'typed' });

async function run(
  action: 'accept' | 'code',
  values: Record<string, string>,
  reply: { status: number; body: unknown } = { status: 200, body: { error: false } }
) {
  const body = new FormData();
  for (const [key, value] of Object.entries(values)) body.set(key, value);
  const fetch = vi.fn(async (_url: string, _init: RequestInit) =>
    Response.json(reply.body, { status: reply.status })
  );
  const event = {
    params: { token: 'tok' },
    request: new Request('http://localhost/', { method: 'POST', body }),
    getClientAddress: () => '203.0.113.9',
    fetch
  };
  const result = (await actions[action](event as any)) as any;
  return { result, fetch };
}

const sent = (fetch: ReturnType<typeof vi.fn>) => JSON.parse(fetch.mock.calls[0][1].body);

describe('accepting an estimate', () => {
  it('sends the code and the version read, and no email', async () => {
    const values = { name: 'Dana', code: '123456', version: 'v1', signature: TYPED };
    const { result, fetch } = await run('accept', values);
    expect(result).toMatchObject({ success: true, action: 'accepted' });
    expect(sent(fetch)).toEqual({
      name: 'Dana',
      code: '123456',
      version: 'v1',
      signature: { kind: 'typed' }
    });
  });

  it('sends the typed email when no code is asked for', async () => {
    const values = { name: 'Dana', email: 'dana@buyer.example', signature: TYPED };
    const { fetch } = await run('accept', values);
    expect(sent(fetch)).toMatchObject({ email: 'dana@buyer.example' });
    expect(sent(fetch)).not.toHaveProperty('code');
  });

  it('asks for the code before calling the API', async () => {
    const { result, fetch } = await run('accept', { name: 'Dana', code: '', signature: TYPED });
    expect(result.status).toBe(400);
    expect(result.data.error).toContain('code');
    expect(fetch).not.toHaveBeenCalled();
  });

  it('passes on that the estimate changed', async () => {
    const values = { name: 'Dana', code: '123456', signature: TYPED };
    const changed = await run('accept', values, { status: 409, body: { message: 'Changed.' } });
    expect(changed.result).toMatchObject({ status: 409, data: { error: 'Changed.' } });
  });
});

describe('asking for a code', () => {
  it('posts to the estimate and passes a refusal on', async () => {
    const { result, fetch } = await run('code', {});
    expect(fetch.mock.calls[0][0]).toMatch(/\/public\/estimate\/tok\/code\/$/);
    expect(result).toEqual({ success: true, action: 'code' });
    const refused = await run('code', {}, { status: 429, body: { message: 'Too many.' } });
    expect(refused.result).toMatchObject({ status: 429, data: { error: 'Too many.' } });
  });
});
