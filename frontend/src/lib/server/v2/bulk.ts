/**
 * The bulk bar's two form actions for leads, contacts, accounts, deals and
 * tasks. The API checks every record on its own, so these only forward.
 */
import { fail, type RequestEvent } from '@sveltejs/kit';
import { apiRequest, type FormBody } from '#lib/api-helpers.js';
import type { components } from '#lib/api-schema.js';
import { parseBulkForm } from './bulk-form.js';
import { readableError } from './form-errors.js';

type Schemas = components['schemas'];

/** Count a bulk `results` array by outcome status, for the summary banner. */
export function summarizeBulk(results: Schemas['BulkOutcome'][]) {
  const out: Record<string, number> = {};
  for (const r of results ?? []) out[r.status] = (out[r.status] ?? 0) + 1;
  return out;
}

/** Why the first refused record was refused: a sentence, or the first of its field errors. */
function refusalReason(results: Schemas['BulkOutcome'][]) {
  let reason: unknown = results.find((r) => r.detail)?.detail;
  while (reason && typeof reason === 'object') reason = Object.values(reason)[0];
  return typeof reason === 'string' ? reason : undefined;
}

const NOTHING_PICKED = 'Select at least one row.';

export function bulkActions(
  base: '/leads' | '/contacts' | '/accounts' | '/opportunities' | '/tasks'
) {
  return {
    bulkUpdate: async ({ request, cookies }: RequestEvent) => {
      const { ids, fields } = parseBulkForm(await request.formData());
      if (ids.length === 0) return fail(400, { message: NOTHING_PICKED });
      const body: FormBody<Schemas['BulkUpdateLeadsRequest']> = { ids, fields };
      try {
        const res: Schemas['BulkUpdateResult'] = await apiRequest(
          `${base}/bulk/update/`,
          { method: 'POST', body },
          { cookies }
        );
        return {
          ok: true,
          kind: 'update' as const,
          summary: summarizeBulk(res.results),
          reason: refusalReason(res.results)
        };
      } catch (err) {
        return fail(400, { message: readableError(err, 'Could not update these records.') });
      }
    },
    bulkDelete: async ({ request, cookies }: RequestEvent) => {
      const body: Schemas['BulkIdsRequest'] = {
        ids: (await request.formData()).getAll('ids').map(String)
      };
      if (body.ids.length === 0) return fail(400, { message: NOTHING_PICKED });
      try {
        const res: Schemas['BulkDeleteResult'] = await apiRequest(
          `${base}/bulk/delete/`,
          { method: 'POST', body },
          { cookies }
        );
        return {
          ok: true,
          kind: 'delete' as const,
          summary: summarizeBulk(res.results),
          reason: refusalReason(res.results)
        };
      } catch (err) {
        return fail(400, { message: readableError(err, 'Could not delete these records.') });
      }
    }
  };
}
