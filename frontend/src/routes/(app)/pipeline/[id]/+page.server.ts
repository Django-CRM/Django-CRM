import { fail, redirect } from '@sveltejs/kit';
import { addDealNote, deleteDeal, getDeal, moveDeal, setStageStep } from '#lib/server/v2/deals.js';
import { invoiceFromDeal } from '#lib/server/v2/invoices.js';
import { readableError } from '#lib/server/v2/form-errors.js';
import { apiErrorBody, apiStatus } from '#lib/api-errors.js';
import { loadRelated, relatedActions } from '#lib/server/v2/related-records.js';
import { loadRecordTasks, taskActions } from '#lib/server/v2/record-tasks.js';
import { commentAction } from '#lib/server/v2/record-notes.js';
import { getLeadSources } from '#lib/server/v2/lead-sources.js';
import {
  interactionActions,
  listInteractions,
  withInteractions
} from '#lib/server/v2/interactions.js';
import type { Actions, PageServerLoad } from './$types';

export const load: PageServerLoad = async (event) => {
  const [deal, related, { sources }, logged, tasks] = await Promise.all([
    getDeal(event, event.params.id),
    loadRelated(event, 'deal', event.params.id),
    getLeadSources(event),
    listInteractions(event, 'opportunity', event.params.id),
    loadRecordTasks(event, 'opportunity', event.params.id)
  ]);
  return {
    ...deal,
    activity: withInteractions(deal.activity, logged.interactions),
    interactions: {
      live: logged.state !== 'absent',
      failed: logged.state === 'failed',
      more: Math.max(0, logged.count - logged.interactions.length)
    },
    related,
    sources,
    tasks
  };
};

export const actions: Actions = {
  ...relatedActions('deal'),
  ...interactionActions('opportunity'),
  ...taskActions('opportunity'),
  comment: commentAction(addDealNote),
  /**
   * Move this deal to another stage of its own pipeline. The API holds the
   * rules (a won deal needs a value) and answers 404 for a deal that is not
   * this caller's to move.
   */
  stage: async ({ cookies, params, request }) => {
    const form = await request.formData();
    const columnId = form.get('stage')?.toString();
    // Asked for only when closing, so absent is fine and blank is not.
    const closedOn = form.get('closed_on')?.toString();
    if (!columnId) return fail(400, { stageError: 'Which stage? None was given.' });
    if (closedOn === '') return fail(400, { stageError: 'Say which day the deal closed.' });
    try {
      await moveDeal({ cookies }, params.id, { columnId, closedOn });
    } catch (err) {
      return fail(apiStatus(err) === 404 ? 404 : 400, {
        stageError: readableError(err, 'Could not move this deal.')
      });
    }
    return { moved: true };
  },
  /** Tick a step of the deal's stage or take it back: `done:<id>`, `undo:<id>`. */
  step: async ({ cookies, params, request }) => {
    const [act, step] = (await request.formData()).get('tick')?.toString().split(':') ?? [];
    if (!step || (act !== 'done' && act !== 'undo')) {
      return fail(400, { stepError: 'Which step? None was given.' });
    }
    try {
      await setStageStep({ cookies }, params.id, { step, done: act === 'done' });
    } catch (err) {
      return fail(apiStatus(err) === 404 ? 404 : 400, {
        stepError:
          apiStatus(err) === 404
            ? 'That step is gone, or the deal has moved. Reload to see where it is.'
            : readableError(err, 'Could not save that step.')
      });
    }
    return { stepped: true };
  },
  /**
   * Raise a Draft invoice from this deal and open it. The deal id is the
   * route's, never the body's, and the API decides the rest: a deal this
   * caller may not open is a 404, one not in a won stage or with no line items
   * is a 400 whose sentence is shown as written.
   */
  invoice: async ({ cookies, params }) => {
    let created;
    try {
      created = await invoiceFromDeal({ cookies }, params.id);
    } catch (err) {
      const message = apiErrorBody(err)?.message;
      return fail(apiStatus(err) === 404 ? 404 : 400, {
        error:
          (typeof message === 'string' && message) ||
          readableError(err, 'Could not raise an invoice from this deal.')
      });
    }
    redirect(303, created?.id ? `/invoices/${created.id}` : '/invoices');
  },
  /**
   * Delete this deal. The API applies the delete rule and answers 403 or 404
   * when it refuses; the page shows its sentence. On success the deal is gone,
   * so the list is where to land.
   */
  delete: async ({ cookies, params }) => {
    try {
      await deleteDeal({ cookies }, params.id);
    } catch (err) {
      const status = apiStatus(err);
      const code = status !== undefined && status >= 400 && status < 500 ? status : 400;
      return fail(code, { error: readableError(err, 'Could not delete this deal.') });
    }
    redirect(303, '/pipeline');
  }
};
