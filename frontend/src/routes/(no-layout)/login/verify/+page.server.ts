/**
 * Magic Link Verification Page
 *
 * Opening the emailed link only renders a "Continue" button. The token is
 * spent by the form POST that button submits, never by the GET (or HEAD) that
 * opens the page: mail scanners such as Microsoft Defender Safe Links fetch
 * every link in an incoming message, and when the GET spent the token the
 * scanner signed in and took the session, leaving the person's own click with
 * "Link expired or invalid". Scanners fetch links; they do not press buttons.
 * The button is a plain form submit, not a script that submits on load,
 * because some scanners run the page's JavaScript.
 *
 * On success the action sets the JWT cookies and redirects to /org.
 */

import axios from 'axios';
import { fail, redirect } from '@sveltejs/kit';
import * as publicEnv from '$app/env/public';
import {
  DEACTIVATED_PAGE,
  deactivatedFrom,
  rememberDeactivated
} from '#lib/server/account-deletion.js';
import { relayHeaders } from '#lib/server/relay.js';
import { setSessionCookies } from '#lib/server/session-cookies.js';
import type { components } from '#lib/api-schema.js';
import type { Actions, PageServerLoad } from './$types';

type Schemas = components['schemas'];

const MISSING = 'Missing verification token.';

export const load: PageServerLoad = async ({ url }) => {
  if (!url.searchParams.get('token')) {
    return { error: MISSING };
  }
  return {};
};

export const actions: Actions = {
  // The form has no `action` attribute, so it posts back to the link itself,
  // query string included, and the token is read from the same place the GET saw it.
  default: async ({ url, cookies, getClientAddress, request }) => {
    const token = url.searchParams.get('token');
    if (!token) {
      return fail(400, { error: MISSING });
    }

    try {
      const response = await axios.post<Schemas['MagicLinkVerifyResponse']>(
        `${publicEnv.PUBLIC_DJANGO_API_URL}/api/auth/magic-link/verify/`,
        { token } satisfies Schemas['MagicLinkVerifyRequest'],
        {
          // The sign-in audit row records who signed in; see `#lib/server/relay.js`.
          headers: {
            'Content-Type': 'application/json',
            ...relayHeaders({ getClientAddress, request })
          },
          timeout: 10000
        }
      );

      setSessionCookies(cookies, response.data);
    } catch (error) {
      const deactivated = deactivatedFrom(error);
      if (deactivated) {
        rememberDeactivated(cookies, deactivated);
        redirect(303, DEACTIVATED_PAGE);
      }
      const failure = error as { response?: { data?: { error?: unknown } } };
      return fail(400, { error: failure.response?.data?.error || 'Verification failed' });
    }

    // Success - redirect to org selection (same as Google OAuth)
    redirect(303, '/org');
  }
};
