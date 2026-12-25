import * as publicEnv from '$app/env/public';
import axios from 'axios';
import type { Cookies } from '@sveltejs/kit';
import { describeError } from '#lib/server/log-safe.js';
import type { components } from '#lib/api-schema.js';

type Schemas = components['schemas'];

/**
 * The orgs the signed-in person belongs to, or null when the API could not say.
 * The two must not look alike: somebody told they have no org makes another.
 */
export async function myOrgs(cookies: Pick<Cookies, 'get'>) {
  const jwtAccess = cookies.get('jwt_access');
  if (!jwtAccess) return null;
  try {
    const response = await axios.get<Schemas['UserDetail']>(
      `${publicEnv.PUBLIC_DJANGO_API_URL}/api/auth/me/`,
      { headers: { Authorization: `Bearer ${jwtAccess}` } }
    );
    return response.data.organizations.map(({ id, name, role }) => ({ id, name, role }));
  } catch (error) {
    // Never log the raw error: its axios `config.headers` carries the JWT.
    console.error('Error fetching organizations:', describeError(error));
    return null;
  }
}
