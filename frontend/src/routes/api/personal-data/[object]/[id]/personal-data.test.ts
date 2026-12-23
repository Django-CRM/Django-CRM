import { afterEach, describe, expect, it, vi } from 'vitest';
import { GET } from './+server.js';

const ID = '3f2b8c1e-5a4d-4e8b-9c3a-1d2e3f4a5b6c';

function ask(object: string, id = ID) {
  const event = {
    params: { object, id },
    cookies: { get: () => 'token' },
    request: new Request('http://localhost/')
  };
  return GET(event as unknown as Parameters<typeof GET>[0]);
}

afterEach(() => vi.unstubAllGlobals());

describe('personal data download', () => {
  it.each([
    ['contact', 'contacts'],
    ['lead', 'leads']
  ])('asks for a %s and keeps the reply out of caches', async (object, root) => {
    const upstream = vi.fn(async () => new Response('zip', { status: 200 }));
    vi.stubGlobal('fetch', upstream);
    const response = await ask(object);
    expect(String(upstream.mock.calls.at(0)?.at(0))).toMatch(
      new RegExp(`/api/${root}/${ID}/personal-data/$`)
    );
    expect(await response.text()).toBe('zip');
    expect(response.headers.get('Cache-Control')).toBe('private, no-store');
  });

  it('passes a refusal through', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => new Response('{}', { status: 403 }))
    );
    expect((await ask('contact')).status).toBe(403);
  });

  it.each(['account', 'constructor'])('knows no %s', async (object) => {
    const upstream = vi.fn();
    vi.stubGlobal('fetch', upstream);
    await expect(ask(object)).rejects.toMatchObject({ status: 404 });
    expect(upstream).not.toHaveBeenCalled();
  });
});
