import type { Handle } from '@sveltejs/kit/hooks';

/** The largest form a page open to anybody takes. Signed-in pages take more. */
const PUBLIC_FORM_LIMIT = 512 * 1024;
const PUBLIC_PAGE = /^\/(login|portal|csat)(\/|$)/;

/**
 * Whether a field comes without its `=`. No browser sends one, and Node's
 * parser slows with the square of their number: 6 MB of them hold the whole
 * server for over a minute.
 */
const hasBareField = (body: string) => /(?:^|&)[^=&]+(?:&|$)/.test(body);

/** An id that would change which API address it is put into. */
const leavesItsPlace = (param: string | undefined) =>
  param !== undefined && (/[/\\?#%]/.test(param) || /^\.\.?$/.test(param));

/**
 * Turns away requests no page of ours makes, before anything parses them, and
 * sets the headers every page needs.
 */
export const guardRequest: Handle = async ({ event, resolve }) => {
  if (Object.values(event.params).some(leavesItsPlace)) {
    return new Response('Not found', { status: 404 });
  }

  const type = event.request.headers.get('content-type')?.toLowerCase() ?? '';
  if (type.includes('application/x-www-form-urlencoded')) {
    const body = await event.request.clone().text();
    if (PUBLIC_PAGE.test(event.url.pathname) && body.length > PUBLIC_FORM_LIMIT) {
      return new Response('Form too large', { status: 413 });
    }
    if (hasBareField(body)) return new Response('Malformed form', { status: 400 });
  }

  const response = await resolve(event);
  if (response.headers.get('content-type')?.includes('text/html')) {
    // SvelteKit sends its own policy (`csp` in vite.config.js) except on an error
    // page it could not render.
    if (!response.headers.has('Content-Security-Policy')) {
      response.headers.set('Content-Security-Policy', "script-src 'none'; frame-ancestors 'self'");
    }
    if (event.url.protocol === 'https:') {
      response.headers.set('Strict-Transport-Security', 'max-age=31536000');
    }
    response.headers.set('X-Content-Type-Options', 'nosniff');
    if (event.locals.user) response.headers.set('Cache-Control', 'private, no-store');
  }
  return response;
};
