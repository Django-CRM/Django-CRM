import { error, fail } from '@sveltejs/kit';
import { apiRequest } from '#lib/api-helpers.js';
import { apiStatus } from '#lib/api-errors.js';
import { readableError } from '#lib/server/v2/form-errors.js';
import type { components } from '#lib/api-schema.js';
import type { Actions, PageServerLoad } from './$types';

type State = components['schemas']['EmailLogAddressResponse'];

const ENDPOINT = '/profile/email-log/';

/** Your own email log address. Self-scoped by the API, so no role check. */
export const load: PageServerLoad = async ({ cookies, locals }) => {
  try {
    const log: State = await apiRequest(ENDPOINT, { expectedStatuses: [404] }, { cookies });
    return { log, email: locals.user?.email ?? '' };
  } catch (err) {
    // The hosted web app can run ahead of its API during a release.
    if (apiStatus(err) === 404) error(404, 'The email log is not available here.');
    throw err;
  }
};

export const actions: Actions = {
  /** Make the address, or replace it. */
  create: async ({ cookies }) => {
    try {
      await apiRequest(ENDPOINT, { method: 'POST' }, { cookies });
    } catch (err) {
      return fail(400, { error: readableError(err, 'Could not make the address.') });
    }
    return { created: true };
  },

  remove: async ({ cookies }) => {
    try {
      await apiRequest(ENDPOINT, { method: 'DELETE' }, { cookies });
    } catch (err) {
      return fail(400, { error: readableError(err, 'Could not turn the address off.') });
    }
    return { removed: true };
  }
};
