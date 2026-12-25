import type { Cookies } from '@sveltejs/kit';

const COOKIE = 'after_login';

type Visit = {
  url: URL;
  request: Request;
  route: { id: string | null };
  cookies: Pick<Cookies, 'set'>;
};

/** Keep the app page a signed-out person asked for, for `takePage` to open. */
export function rememberPage({ url, request, route, cookies }: Visit) {
  const page = url.pathname + url.search;
  if (request.method !== 'GET' || !route.id?.startsWith('/(app)')) return;
  if (page === '/' || page.length > 1000 || !isLocal(page)) return;
  cookies.set(COOKIE, page, {
    path: '/',
    httpOnly: true,
    sameSite: 'lax',
    secure: process.env.NODE_ENV === 'production',
    maxAge: 60 * 30
  });
}

/** Where to go once an organization is open: the remembered page, once, or Today. */
export function takePage(cookies: Pick<Cookies, 'get' | 'delete'>): string {
  const page = cookies.get(COOKIE);
  if (!page) return '/';
  cookies.delete(COOKIE, { path: '/' });
  return isLocal(page) ? page : '/';
}

/** A browser reads `//host` and `/\host` as another site. */
const isLocal = (page: string) => /^\/(?![/\\])/.test(page);
