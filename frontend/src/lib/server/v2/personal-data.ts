import { fail, type RequestEvent } from '@sveltejs/kit';
import { apiRequest } from '#lib/api-helpers.js';
import { apiStatus } from '#lib/api-errors.js';
import { readableError } from '#lib/server/v2/form-errors.js';
import type { components } from '#lib/api-schema.js';

type Schemas = components['schemas'];

/**
 * Erase the person a contact or lead page is about. The page stays up to say
 * what was kept, so this neither redirects nor reloads the record.
 */
export async function eraseAction(object: 'contact' | 'lead', event: RequestEvent) {
  const body: Schemas['PersonErasureRequest'] = {
    confirm: (await event.request.formData()).get('confirm')?.toString().trim() ?? ''
  };
  const id = encodeURIComponent(event.params.id ?? '');
  try {
    const resp: Schemas['PersonErasureResponse'] = await apiRequest(
      object === 'lead' ? `/leads/${id}/personal-data/` : `/contacts/${id}/personal-data/`,
      { method: 'POST', body },
      { cookies: event.cookies }
    );
    return { erased: resp.kept };
  } catch (err) {
    const status = apiStatus(err);
    const code = status !== undefined && status >= 400 && status < 500 ? status : 400;
    return fail(code, { eraseError: readableError(err, 'Could not erase this person.') });
  }
}
