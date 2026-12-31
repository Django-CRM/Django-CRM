import { fail, redirect } from '@sveltejs/kit';
import { addLeadNote, convertLead, deleteLead, getLead } from '#lib/server/v2/leads.js';
import { readableError } from '#lib/server/v2/form-errors.js';
import { apiStatus } from '#lib/api-errors.js';
import { eraseAction } from '#lib/server/v2/personal-data.js';
import { loadRelated, relatedActions } from '#lib/server/v2/related-records.js';
import { loadRecordTasks, taskActions } from '#lib/server/v2/record-tasks.js';
import { getLeadSources } from '#lib/server/v2/lead-sources.js';
import { viewerIsAdmin } from '#lib/server/v2/organization.js';
import {
  interactionActions,
  listInteractions,
  withInteractions
} from '#lib/server/v2/interactions.js';
import { templatesFor } from '#lib/server/v2/email-templates.js';
import type { Actions, PageServerLoad } from './$types';

export const load: PageServerLoad = async ({ cookies, params }) => {
  const [lead, related, { sources }, logged, tasks, emailTemplates] = await Promise.all([
    getLead({ cookies }, params.id),
    loadRelated({ cookies }, 'lead', params.id),
    getLeadSources({ cookies }),
    listInteractions({ cookies }, 'lead', params.id),
    loadRecordTasks({ cookies }, 'lead', params.id),
    templatesFor({ cookies }, 'lead', params.id)
  ]);
  return {
    ...lead,
    activity: withInteractions(lead.activity, logged.interactions),
    interactions: {
      live: logged.state !== 'absent',
      failed: logged.state === 'failed',
      more: Math.max(0, logged.count - logged.interactions.length)
    },
    related,
    sources,
    tasks,
    emailTemplates,
    isAdmin: viewerIsAdmin(cookies)
  };
};

export const actions: Actions = {
  ...relatedActions('lead'),
  ...interactionActions('lead'),
  ...taskActions('lead'),
  /**
   * Log a note against the lead. The body carries only the note text; who
   * wrote it and which org it belongs to are derived server-side from the JWT
   * (see `addLeadNote`), never from the form. An empty note is refused here so
   * the API is not asked to store a blank comment, and the DRF view enforces
   * the same access as reading the lead. This action cannot post to a lead the
   * caller could not open.
   */
  note: async ({ cookies, params, request }) => {
    const form = await request.formData();
    const comment = form.get('comment')?.toString().trim() ?? '';

    const picked = form.get('attachment');
    const file =
      picked && typeof picked === 'object' && 'size' in picked && picked.size > 0 ? picked : null;

    // A note is required, and a file only rides with one. The API drops an
    // attachment posted without a comment (see `addLeadNote`), so refusing it
    // here turns a silent no-op into a message somebody can act on.
    if (!comment) {
      return fail(400, {
        message: file
          ? 'Add a note to save alongside the file.'
          : 'Write something before you save the note.'
      });
    }

    try {
      await addLeadNote({ cookies }, params.id, comment, file);
    } catch (err) {
      const message = (err as { message?: unknown } | null | undefined)?.message;
      return fail(400, { message: String(message ?? 'Could not save that note.') });
    }

    return { noted: true };
  },

  /**
   * Convert this lead. The backend owns every rule: ownership, the one-way-door
   * check, and the email requirement. This action adds no rule of its own, it
   * only turns the API's rejection into a readable line for the page.
   */
  convert: async ({ cookies, params }) => {
    try {
      const result = await convertLead({ cookies }, params.id);
      return {
        converted: true,
        account_id: result?.account_id ?? null,
        contact_id: result?.contact_id ?? null,
        opportunity_id: result?.opportunity_id ?? null
      };
    } catch (err) {
      // A lead this profile may not open is a 404, the same as a missing one.
      return fail(apiStatus(err) === 404 ? 404 : 400, {
        error: readableError(err, 'Could not convert this lead.')
      });
    }
  },
  /**
   * Delete this lead. The API applies the delete rule and answers 403 or 404
   * when it refuses; the page shows its sentence. On success the lead is
   * gone, so the list is where to land.
   */
  delete: async ({ cookies, params }) => {
    try {
      await deleteLead({ cookies }, params.id);
    } catch (err) {
      const status = apiStatus(err);
      const code = status !== undefined && status >= 400 && status < 500 ? status : 400;
      return fail(code, { deleteError: readableError(err, 'Could not delete this lead.') });
    }
    redirect(303, '/leads');
  },
  erase: (event) => eraseAction('lead', event)
};
