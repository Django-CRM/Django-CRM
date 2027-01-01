/**
 * Public Estimate Portal Page
 *
 * Public view for clients to see their estimate via token.
 * No authentication required.
 */

import { error, fail } from '@sveltejs/kit';
import { apiStatus } from '#lib/api-errors.js';
import * as env from '$app/env/public';
import { relayHeaders } from '#lib/server/relay.js';
import { readSignature } from '#lib/v2/signature.js';
import type { Actions, PageServerLoad } from './$types';
import type { components } from '#lib/api-schema.js';

// The Django API, reached server-to-server. Absolute (not a relative `/api/...`
// that only resolves behind a production reverse proxy) so the anonymous portal
// works the same in dev and prod. The CSAT loader takes the same approach.
const API_BASE_URL = `${env.PUBLIC_DJANGO_API_URL}/api`;

type Schemas = components['schemas'];

export const load: PageServerLoad = async ({ params, fetch }) => {
  const { token } = params;

  if (!token) {
    throw error(400, 'Estimate token is required');
  }

  try {
    // Fetch estimate from public API (no auth). The v2 portal renders the
    // Django shape directly (snake_case, template nested), so pass it through
    // rather than re-mapping to camelCase.
    const response = await fetch(`${API_BASE_URL}/public/estimate/${token}/`);

    if (!response.ok) {
      if (response.status === 404) {
        throw error(404, 'Estimate not found or link has expired');
      }
      throw error(response.status, 'Failed to load estimate');
    }

    const estimate = (await response.json()) as Schemas['PublicEstimate'];

    return { estimate, token };
  } catch (err) {
    if (apiStatus(err)) throw err;
    console.error('Error loading public estimate:', err);
    throw error(500, 'Failed to load estimate');
  }
};

export const actions: Actions = {
  accept: async ({ params, fetch, request, getClientAddress }) => {
    const { token } = params;

    // Accepting authorises the quote's price, so the server now requires the
    // acceptor to identify themselves. Collect their name and email, and pass
    // the user agent and the signed visitor address (`relayHeaders`) so the
    // acceptance record reflects the customer, not this SvelteKit server.
    const formData = await request.formData();
    const name = (formData.get('name') || '').toString().trim();
    // One of the two: the code sent to the estimate's address, or, when the
    // estimate asks for none, the email they type.
    const email = (formData.get('email') || '').toString().trim();
    const code = (formData.get('code') || '').toString().trim();
    const version = (formData.get('version') || '').toString();

    if (!name || !(email || code)) {
      return fail(400, {
        error: formData.has('code')
          ? 'Please enter your name and the code we emailed you.'
          : 'Please enter your name and email to accept this estimate.',
        values: { name, email }
      });
    }

    const signature = readSignature((formData.get('signature') || '').toString());
    if (!signature) {
      return fail(400, {
        error: 'Please sign to accept this estimate.',
        values: { name, email }
      });
    }

    try {
      const response = await fetch(`${API_BASE_URL}/public/estimate/${token}/accept/`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'User-Agent': request.headers.get('user-agent') || '',
          ...relayHeaders({ getClientAddress, request })
        },
        body: JSON.stringify({
          name,
          ...(email && { email }),
          ...(code && { code }),
          ...(version && { version }),
          signature
        } satisfies Schemas['PublicEstimateAcceptRequest'])
      });

      if (!response.ok) {
        const data = (await response.json().catch(() => ({}))) as { message?: string };
        return fail(response.status, {
          error: data.message || 'Failed to accept estimate',
          values: { name, email }
        });
      }

      return { success: true, action: 'accepted' };
    } catch (err) {
      console.error('Error accepting estimate:', err);
      return fail(500, { error: 'Failed to accept estimate' });
    }
  },

  /** Email a code to the estimate's own address, to confirm it before accepting. */
  code: async ({ params, fetch }) => {
    try {
      const response = await fetch(`${API_BASE_URL}/public/estimate/${params.token}/code/`, {
        method: 'POST'
      });
      if (!response.ok) {
        const data = (await response.json().catch(() => ({}))) as { message?: string };
        return fail(response.status, { error: data.message || 'Could not send the code.' });
      }
      return { success: true, action: 'code' };
    } catch (err) {
      console.error('Error sending the signing code:', err);
      return fail(500, { error: 'Could not send the code.' });
    }
  },

  decline: async ({ params, fetch }) => {
    const { token } = params;

    try {
      const response = await fetch(`${API_BASE_URL}/public/estimate/${token}/decline/`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json'
        }
      });

      if (!response.ok) {
        const data = (await response.json()) as { message?: string };
        return fail(response.status, { error: data.message || 'Failed to decline estimate' });
      }

      return { success: true, action: 'declined' };
    } catch (err) {
      console.error('Error declining estimate:', err);
      return fail(500, { error: 'Failed to decline estimate' });
    }
  }
};
