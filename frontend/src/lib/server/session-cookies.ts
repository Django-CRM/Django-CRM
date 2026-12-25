import type { Cookies } from '@sveltejs/kit';

/** Keep the tokens a sign-in answered with, where only the server reads them. */
export function setSessionCookies(
  cookies: Cookies,
  tokens: { access_token: string; refresh_token: string }
) {
  const options = {
    path: '/',
    httpOnly: true,
    sameSite: 'lax',
    secure: process.env.NODE_ENV === 'production'
  } as const;
  cookies.set('jwt_access', tokens.access_token, { ...options, maxAge: 60 * 60 * 24 });
  cookies.set('jwt_refresh', tokens.refresh_token, { ...options, maxAge: 60 * 60 * 24 * 365 });
}

/** Lax, so a link in an email opens in the organization the person was using. */
export function setOrgCookie(cookies: Cookies, orgId: string) {
  cookies.set('org', orgId, { path: '/', sameSite: 'lax', maxAge: 60 * 60 * 24 * 365 });
}
