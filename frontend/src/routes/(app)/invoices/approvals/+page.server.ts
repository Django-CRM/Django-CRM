import { fail } from '@sveltejs/kit';
import {
  listEstimateApprovals,
  approveEstimate,
  rejectEstimate,
  withdrawApproval
} from '#lib/server/v2/estimate-approvals.js';
import { readableError } from '#lib/server/v2/form-errors.js';
import type { Actions, PageServerLoad, RequestEvent } from './$types';

export const load: PageServerLoad = async ({ cookies }) => listEstimateApprovals({ cookies });

/** One decision. The API says who may make it; its sentence is shown. */
async function decide(
  event: RequestEvent,
  run: (id: string, form: FormData) => Promise<unknown>,
  fallback: string
) {
  const form = await event.request.formData();
  const id = form.get('id')?.toString();
  if (!id) return fail(400, { error: 'Which request? None was given.' });
  try {
    await run(id, form);
  } catch (err) {
    return fail(400, { error: readableError(err, fallback) });
  }
  return { done: true };
}

const text = (form: FormData, name: string) => form.get(name)?.toString().trim() ?? '';

export const actions: Actions = {
  approve: (event) =>
    decide(
      event,
      (id, form) => approveEstimate(event, id, text(form, 'note')),
      'Could not approve this estimate.'
    ),
  reject: (event) =>
    decide(
      event,
      (id, form) => rejectEstimate(event, id, text(form, 'reason')),
      'Could not reject this estimate.'
    ),
  cancel: (event) =>
    decide(event, (id) => withdrawApproval(event, id), 'Could not withdraw this request.')
};
