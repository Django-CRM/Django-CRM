/**
 * What the "your account is deactivated" page shows, carried in a short-lived
 * cookie: a restore token signs its holder in, so it never goes in a URL.
 */
import type { Cookies } from '@sveltejs/kit';
import type { components } from '#lib/api-schema.js';

type DeletionPending = components['schemas']['DeletionPending'];

export type Deactivated = { delete_at?: string; restore_token?: string };

export const DEACTIVATED_PAGE = '/login/deactivated';
const COOKIE = 'account_deactivated';
// As long as the API accepts the token.
const MAX_AGE = 15 * 60;

/** The deactivated account in a refused sign-in (an axios error), if it was one. */
export function deactivatedFrom(error: unknown): Deactivated | null {
  const response = (error as { response?: { status?: number; data?: Partial<DeletionPending> } })
    ?.response;
  if (response?.status !== 403 || response.data?.code !== 'account_deletion_pending') return null;
  const { delete_at, restore_token } = response.data;
  return { delete_at, restore_token };
}

export function rememberDeactivated(cookies: Cookies, account: Deactivated) {
  cookies.set(COOKIE, JSON.stringify(account), {
    path: DEACTIVATED_PAGE,
    httpOnly: true,
    sameSite: 'lax',
    secure: process.env.NODE_ENV === 'production',
    maxAge: MAX_AGE
  });
}

export function readDeactivated(cookies: Cookies): Deactivated | null {
  try {
    const account: unknown = JSON.parse(cookies.get(COOKIE) ?? 'null');
    if (!account || typeof account !== 'object') return null;
    const { delete_at, restore_token } = account as Record<string, unknown>;
    return {
      delete_at: typeof delete_at === 'string' ? delete_at : undefined,
      restore_token: typeof restore_token === 'string' ? restore_token : undefined
    };
  } catch {
    return null;
  }
}

export function forgetDeactivated(cookies: Cookies) {
  cookies.delete(COOKIE, { path: DEACTIVATED_PAGE });
}
