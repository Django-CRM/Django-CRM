/** The page a signed-out person asked for, kept through signing in. */
import { describe, expect, it, vi } from 'vitest';
import { rememberPage, takePage } from './after-login.js';

function kept(path: string, over: Record<string, unknown> = {}) {
  const set = vi.fn();
  rememberPage({
    url: new URL('http://app.test' + path),
    request: new Request('http://app.test/', { method: 'GET' }),
    route: { id: '/(app)/tasks/[id]' },
    cookies: { set },
    ...over
  } as any);
  return set.mock.calls[0]?.[1];
}

describe('rememberPage', () => {
  it('keeps an app page with its filters', () => {
    expect(kept('/tasks/1?view=late')).toBe('/tasks/1?view=late');
  });

  it('does not keep Today, a form post, a page outside the app or another site', () => {
    expect(kept('/')).toBeUndefined();
    expect(
      kept('/tasks/1', { request: new Request('http://app.test/', { method: 'POST' }) })
    ).toBeUndefined();
    expect(kept('/api/x', { route: { id: '/api/x' } })).toBeUndefined();
    expect(kept('/nowhere', { route: { id: null } })).toBeUndefined();
    expect(kept('//evil.test/a')).toBeUndefined();
    expect(kept('/tasks/' + 'a'.repeat(1000))).toBeUndefined();
  });
});

describe('takePage', () => {
  const take = (value?: string) => {
    const remove = vi.fn();
    return { page: takePage({ get: () => value, delete: remove } as any), remove };
  };

  it('gives the page once, and Today without one', () => {
    const { page, remove } = take('/tasks/1');
    expect(page).toBe('/tasks/1');
    expect(remove).toHaveBeenCalledWith('after_login', { path: '/' });
    expect(take().page).toBe('/');
  });

  it('never leaves the app', () => {
    for (const bad of ['//evil.test', '/\\evil.test', 'https://evil.test', 'javascript:1']) {
      expect(take(bad).page).toBe('/');
    }
  });
});
