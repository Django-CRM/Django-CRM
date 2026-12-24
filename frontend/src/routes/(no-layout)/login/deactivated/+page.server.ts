/**
 * A deactivated account: when it will be deleted, and the way back.
 *
 * Reached from a sign-in the API refused because the person is deleting their
 * account, and from the deletion itself, which carries no restore token.
 */
import axios from 'axios';
import { fail, redirect } from '@sveltejs/kit';
import * as publicEnv from '$app/env/public';
import { forgetDeactivated, readDeactivated } from '#lib/server/account-deletion.js';
import { relayHeaders } from '#lib/server/relay.js';
import { setSessionCookies } from '#lib/server/session-cookies.js';
import type { components } from '#lib/api-schema.js';
import type { Actions, PageServerLoad } from './$types';

type Schemas = components['schemas'];

const EXPIRED = 'This took too long. Sign in again to restore your account.';

export const load: PageServerLoad = async ({ cookies }) => {
  const account = readDeactivated(cookies);
  if (!account) redirect(307, '/login');
  return {
    delete_at: account.delete_at ?? null,
    can_restore: Boolean(account.restore_token)
  };
};

export const actions: Actions = {
  default: async ({ cookies, getClientAddress, request }) => {
    const restore_token = readDeactivated(cookies)?.restore_token;
    if (!restore_token) return fail(400, { error: EXPIRED });

    try {
      const response = await axios.post<Schemas['MagicLinkVerifyCodeResponse']>(
        `${publicEnv.PUBLIC_DJANGO_API_URL}/api/auth/account-restore/`,
        { restore_token } satisfies Schemas['AccountRestoreRequestRequest'],
        {
          headers: {
            'Content-Type': 'application/json',
            ...relayHeaders({ getClientAddress, request })
          },
          timeout: 10000
        }
      );
      setSessionCookies(cookies, response.data);
    } catch (error) {
      const said = (error as { response?: { data?: { error?: unknown } } }).response?.data?.error;
      return fail(400, {
        error: typeof said === 'string' ? said : 'Could not restore your account. Try again.'
      });
    }

    forgetDeactivated(cookies);
    redirect(303, '/org');
  }
};
