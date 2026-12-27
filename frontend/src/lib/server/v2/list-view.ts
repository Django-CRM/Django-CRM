import type { Cookies } from '@sveltejs/kit';

/**
 * Which layout a list page draws: the one in `?view=`, else the one this
 * person last picked there, else the first in `views`.
 *
 * Only a name in `views` is ever stored or returned, so neither the URL nor a
 * tampered cookie can put anything else on the page.
 */
export function listView<T extends string>(
  { url, cookies }: { url: URL; cookies: Cookies },
  page: string,
  views: readonly [T, ...T[]]
): T {
  const known = (value: string | null | undefined) => views.find((v) => v === value);
  const asked = known(url.searchParams.get('view'));
  const name = `view_${page}`;
  const stored = known(cookies.get(name));
  if (asked && asked !== stored) {
    cookies.set(name, asked, { path: '/', sameSite: 'lax', maxAge: 60 * 60 * 24 * 365 });
  }
  return asked ?? stored ?? views[0];
}

/**
 * Up to a hundred rows, unless the URL names a limit. The lists have no pager,
 * so the API's page of 25 left the rest of a list unreachable.
 */
export function roomyPage(params: URLSearchParams) {
  if (!params.has('limit')) params.set('limit', '100');
  return params;
}
