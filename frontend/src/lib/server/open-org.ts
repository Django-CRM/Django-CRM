import axios from 'axios';
import type { Cookies } from '@sveltejs/kit';
import * as publicEnv from '$app/env/public';
import { relayHeaders } from '#lib/server/relay.js';
import { setOrgCookie, setSessionCookies } from '#lib/server/session-cookies.js';
import type { components } from '#lib/api-schema.js';

type Schemas = components['schemas'];

/** Sign into one organization. Throws the API's refusal. */
export async function openOrg(
  event: { cookies: Cookies; request: Request; getClientAddress: () => string },
  orgId: string
) {
  // Sent so the backend retires the token being replaced; otherwise it stays
  // usable against the previous org until it expires.
  const refresh = event.cookies.get('jwt_refresh');
  const response = await axios.post<Schemas['OrgSwitchResponse']>(
    `${publicEnv.PUBLIC_DJANGO_API_URL}/api/auth/switch-org/`,
    (refresh
      ? { org_id: orgId, refresh }
      : { org_id: orgId }) satisfies Schemas['OrgSwitchRequestRequest'],
    {
      headers: {
        Authorization: `Bearer ${event.cookies.get('jwt_access')}`,
        'Content-Type': 'application/json',
        // The org-switch audit row records who switched.
        ...relayHeaders(event)
      }
    }
  );
  setSessionCookies(event.cookies, response.data);
  setOrgCookie(event.cookies, orgId);
}
