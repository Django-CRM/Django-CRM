/**
 * Addresses that are themselves the credential: whoever holds an invoice,
 * estimate, survey or meeting link opens it without signing in, and a sign-in
 * link signs its holder in. None of them may reach analytics or Sentry.
 * `app.html` keeps its own copy of TOKEN_PAGE, which runs before any module.
 */
const TOKEN_PAGE = /\/(login\/verify|portal\/(invoice|estimate)|csat|book\/change)(\/|$)/;

const TOKEN_IN_PATH =
  /(\/(?:(?:portal|public)\/(?:invoice|estimate|csat)|csat|book\/change|public\/(?:booking\/manage|calendar|(?:daily-)?email\/unsubscribe))\/)[^/?#\s"'[]+/g;
const TOKEN_IN_QUERY = /((?:^|[?&])(?:token|code|state|key)=)[^&#\s"']+/gi;

export const isTokenPage = (pathname: string) => TOKEN_PAGE.test(pathname);

/** `value` with every such token cut from it, walking lists and objects. */
export function redactTokens<T>(value: T): T {
  if (typeof value === 'string') {
    return value
      .replace(TOKEN_IN_PATH, '$1[Filtered]')
      .replace(TOKEN_IN_QUERY, '$1[Filtered]') as T;
  }
  if (Array.isArray(value)) return value.map(redactTokens) as T;
  if (value && typeof value === 'object') {
    return Object.fromEntries(
      Object.entries(value).map(([key, item]) => [
        key,
        // Sentry's own working data: never sent, and it holds cycles.
        key === 'sdkProcessingMetadata' ? item : redactTokens(item)
      ])
    ) as T;
  }
  return value;
}
