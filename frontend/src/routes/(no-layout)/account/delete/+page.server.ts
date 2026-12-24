/**
 * Delete your own account. Outside the app's shell, like `/org`, so somebody
 * who belongs to no organisation can still reach it.
 */
import { fail, redirect } from '@sveltejs/kit';
import { apiRequest } from '#lib/api-helpers.js';
import { apiErrorBody, apiStatus, firstMessage } from '#lib/api-errors.js';
import { DEACTIVATED_PAGE, rememberDeactivated } from '#lib/server/account-deletion.js';
import { relayHeaders } from '#lib/server/relay.js';
import type { components } from '#lib/api-schema.js';
import type { Actions, PageServerLoad } from './$types';

type Schemas = components['schemas'];

const ENDPOINT = '/auth/account-deletion/';

export const load: PageServerLoad = async ({ cookies, locals }) => {
  try {
    const plan: Schemas['AccountDeletionPlan'] = await apiRequest(
      ENDPOINT,
      { expectedStatuses: [403] },
      { cookies }
    );
    return { plan, current_org_id: locals.org?.id ?? null, refused: null };
  } catch (err) {
    const said = apiErrorBody(err)?.error;
    if (apiStatus(err) !== 403 || typeof said !== 'string') throw err;
    return { plan: null, current_org_id: null, refused: said };
  }
};

export const actions: Actions = {
  default: async ({ cookies, request, getClientAddress, locals }) => {
    const form = await request.formData();
    const body: Schemas['AccountDeletionRequestRequest'] = {
      confirm: String(form.get('confirm') ?? '').trim(),
      delete_org_ids: form.getAll('delete_org_ids').map(String)
    };

    let answer: Schemas['AccountDeletionResponse'];
    try {
      answer = await apiRequest(
        ENDPOINT,
        {
          method: 'POST',
          body,
          // The security log records who asked.
          headers: relayHeaders({ getClientAddress, request }),
          expectedStatuses: [400, 403, 409]
        },
        { cookies }
      );
    } catch (err) {
      const refusal = apiErrorBody(err);
      const said = refusal?.error ?? firstMessage(refusal?.confirm);
      return fail(apiStatus(err) ?? 500, {
        error: typeof said === 'string' ? said : 'Could not delete your account. Try again.'
      });
    }

    for (const name of ['jwt_access', 'jwt_refresh', 'org']) cookies.delete(name, { path: '/' });
    delete locals.user;
    delete locals.org;
    rememberDeactivated(cookies, { delete_at: answer.delete_at });
    redirect(303, DEACTIVATED_PAGE);
  }
};
