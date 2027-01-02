import { describe, expect, it, vi } from 'vitest';
import { guardRequest } from './request-guard.js';

const FORM = 'application/x-www-form-urlencoded';

async function send({
  path = '/login',
  body,
  type = FORM,
  params = {},
  user,
  answer = 'text/html',
  policy,
  origin = 'http://app.test'
}: {
  path?: string;
  body?: string;
  type?: string;
  params?: Record<string, string>;
  user?: object;
  answer?: string;
  policy?: string;
  origin?: string;
}) {
  let seen: string | null = null;
  const request = new Request(`${origin}${path}`, {
    method: body === undefined ? 'GET' : 'POST',
    headers: body === undefined ? {} : { 'content-type': type },
    body
  });
  const event = { request, params, url: new URL(request.url), locals: { user } } as any;
  const resolve = vi.fn(async () => {
    seen = await request.text();
    return new Response('ok', {
      headers: { 'content-type': answer, ...(policy && { 'content-security-policy': policy }) }
    });
  });
  const response = await guardRequest({ event, resolve } as any);
  return { response, resolve, seen: () => seen };
}

describe('a form body', () => {
  it.each([
    ['one field', 'email=a%40b.co'],
    ['an empty value', 'email=&name=x'],
    ['an encoded = and &', 'note=a%3Db%26c'],
    ['a second = in the value', 'q=a=b'],
    ['nothing at all', '']
  ])('with %s reaches the page whole', async (_what, body) => {
    const { resolve, seen } = await send({ body });
    expect(resolve).toHaveBeenCalled();
    expect(seen()).toBe(body);
  });

  it.each(['a', 'a&b=1', 'b=1&a', 'b=1&a&c=2', '%61&'.repeat(3)])(
    'with a field no browser writes is refused: %s',
    async (body) => {
      const { response, resolve } = await send({ body });
      expect(response.status).toBe(400);
      expect(resolve).not.toHaveBeenCalled();
    }
  );

  it('of 6 MB of those fields is refused at once', async () => {
    const started = performance.now();
    const { response } = await send({ path: '/leads', body: 'a&'.repeat(3_000_000) });
    expect(response.status).toBe(400);
    expect(performance.now() - started).toBeLessThan(2000);
  });

  it('is refused whatever the case of its type', async () => {
    const { response } = await send({ body: 'a&', type: 'Application/X-WWW-Form-Urlencoded' });
    expect(response.status).toBe(400);
  });

  it('may be large only behind a sign-in', async () => {
    const body = `a=${'x'.repeat(600 * 1024)}`;
    expect((await send({ path: '/portal/estimate/t', body })).response.status).toBe(413);
    expect((await send({ path: '/tickets/articles', body })).response.status).toBe(200);
  });

  it('of another kind is left alone', async () => {
    const { response } = await send({ body: 'a&b', type: 'text/csv' });
    expect(response.status).toBe(200);
  });
});

describe('an id in the address', () => {
  it.each(['../../schema/?format=json&', 'a/b', 'a\\b', 'a?b', 'a#b', '%2e%2e', '..', '.'])(
    'that would leave its place is not found: %s',
    async (id) => {
      const { response, resolve } = await send({ params: { id } });
      expect(response.status).toBe(404);
      expect(resolve).not.toHaveBeenCalled();
    }
  );

  it.each(['0e1b-4f', 'reset-password', 'v1.2', 'a:b_c'])('may be %s', async (id) => {
    expect((await send({ params: { id } })).response.status).toBe(200);
  });
});

describe('the headers of a page', () => {
  it('keep it out of other sites, and a signed-in one out of caches', async () => {
    const open = (await send({})).response.headers;
    expect(open.get('content-security-policy')).toBe("script-src 'none'; frame-ancestors 'self'");
    expect(open.get('strict-transport-security')).toBeNull();
    expect(open.get('x-content-type-options')).toBe('nosniff');
    expect(open.get('cache-control')).toBeNull();
    const mine = (await send({ user: { id: 'u' } })).response.headers;
    expect(mine.get('cache-control')).toBe('private, no-store');
  });

  it('leave the policy SvelteKit wrote alone', async () => {
    const policy = "script-src 'self' 'nonce-abc'";
    const { response } = await send({ policy });
    expect(response.headers.get('content-security-policy')).toBe(policy);
  });

  it('keep the browser on https once it is there', async () => {
    const { response } = await send({ origin: 'https://app.test' });
    expect(response.headers.get('strict-transport-security')).toBe('max-age=31536000');
  });

  it('are left off a download', async () => {
    const { response } = await send({ user: { id: 'u' }, answer: 'application/pdf' });
    expect(response.headers.get('cache-control')).toBeNull();
  });
});
