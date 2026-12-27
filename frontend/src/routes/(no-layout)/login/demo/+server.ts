import axios from 'axios';
import { error, redirect } from '@sveltejs/kit';
import * as env from '$app/env/private';
import * as publicEnv from '$app/env/public';
import { demoLoginOn } from '#lib/server/demo-login.js';
import { describeError } from '#lib/server/log-safe.js';
import { setOrgCookie, setSessionCookies } from '#lib/server/session-cookies.js';
import type { components } from '#lib/api-schema.js';
import type { RequestHandler } from './$types';

/**
 * Open the demo account in one click. A GET, so a desktop shortcut can use it.
 * The API decides whether it is allowed (`common/views/demo_login_views.py`);
 * the check here only keeps the page from existing where it is not wanted.
 */
export const GET: RequestHandler = async ({ cookies }) => {
  if (!demoLoginOn(env)) error(404, 'Not found');

  let page: '/' | '/org' = '/org';
  try {
    const { data } = await axios.post<components['schemas']['MagicLinkVerifyCodeResponse']>(
      `${publicEnv.PUBLIC_DJANGO_API_URL}/api/auth/demo-login/`,
      {},
      { timeout: 10000 }
    );
    setSessionCookies(cookies, data);
    // Replaced either way: a stale choice would send this account to an
    // organization it is not in.
    if (data.current_org) {
      setOrgCookie(cookies, data.current_org.id);
      page = '/';
    } else {
      cookies.delete('org', { path: '/' });
    }
  } catch (failure) {
    console.error('Demo sign-in failed:', describeError(failure));
    redirect(303, '/login?demo=failed');
  }
  redirect(303, page);
};
