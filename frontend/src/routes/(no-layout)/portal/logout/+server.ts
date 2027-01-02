import { redirect } from '@sveltejs/kit';
import { ORG_COOKIE, clearSession, loginPath } from '#lib/server/portal.js';
import type { RequestHandler } from './$types';

/** Sign a customer out of the portal. A POST, so no link or preload can do it. */
export const POST: RequestHandler = ({ cookies }) => {
  const org = cookies.get(ORG_COOKIE);
  clearSession(cookies);
  redirect(303, loginPath(org));
};
