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
