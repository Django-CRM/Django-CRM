/**
 * Choose an organization. Somebody who has none goes straight to creating one.
 */

import * as publicEnv from '$app/env/public';
import { redirect, fail } from '@sveltejs/kit';
import axios from 'axios';
import { describeError } from '#lib/server/log-safe.js';
import { myOrgs } from '#lib/server/my-orgs.js';
import { relayHeaders } from '#lib/server/relay.js';
import type { components } from '#lib/api-schema.js';
import type { Actions, PageServerLoad } from './$types';

type Schemas = components['schemas'];

const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export const load: PageServerLoad = async ({ cookies }) => {
  const orgs = await myOrgs(cookies);
  if (orgs?.length === 0) redirect(303, '/org/new');
  return { orgs: orgs ?? [], failed: orgs === null };
};

export const actions: Actions = {
  selectOrg: async ({ request, cookies, getClientAddress }) => {
    const formData = await request.formData();
    const orgId = formData.get('org_id')?.toString();

    if (!orgId || !UUID_RE.test(orgId)) {
      return fail(400, { error: 'Invalid Organization ID' });
    }

    const jwtAccess = cookies.get('jwt_access');
    if (!jwtAccess) {
      throw redirect(307, '/login');
    }

    const apiUrl = publicEnv.PUBLIC_DJANGO_API_URL;
    // Sent so the backend retires the token we are about to replace below;
    // otherwise it stays usable against the previous org until it expires.
    const outgoingRefresh = cookies.get('jwt_refresh');

    try {
      // Call switch-org endpoint to get new tokens with org context
      const response = await axios.post<Schemas['OrgSwitchResponse']>(
        `${apiUrl}/api/auth/switch-org/`,
        (outgoingRefresh
          ? { org_id: orgId, refresh: outgoingRefresh }
          : { org_id: orgId }) satisfies Schemas['OrgSwitchRequestRequest'],
        {
          headers: {
            Authorization: `Bearer ${jwtAccess}`,
            'Content-Type': 'application/json',
            // The org-switch audit row records who switched.
            ...relayHeaders({ getClientAddress, request })
          }
        }
      );

      const { access_token, refresh_token } = response.data;

      // Update cookies with new tokens that have org context embedded
      cookies.set('jwt_access', access_token, {
        path: '/',
        httpOnly: true,
        sameSite: 'lax',
        secure: process.env.NODE_ENV === 'production',
        maxAge: 60 * 60 * 24 // 1 day
      });

      cookies.set('jwt_refresh', refresh_token, {
        path: '/',
        httpOnly: true,
        sameSite: 'lax',
        secure: process.env.NODE_ENV === 'production',
        maxAge: 60 * 60 * 24 * 365 // 1 year
      });

      // Set org cookie for reference
      cookies.set('org', orgId, {
        path: '/',
        sameSite: 'strict',
        maxAge: 60 * 60 * 24 * 365
      });

      // Redirect to app
      throw redirect(303, '/');
    } catch (error) {
      if ((error as { status?: unknown }).status === 303) {
        throw error; // Re-throw redirect
      }
      console.error('Org switch failed:', describeError(error));
      return fail(500, { error: 'Failed to switch organization' });
    }
  }
};
