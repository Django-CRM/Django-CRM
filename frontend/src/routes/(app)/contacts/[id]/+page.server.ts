import { fail, redirect } from '@sveltejs/kit';
import {
  addContactNote,
  deleteContact,
  getContact,
  unblockEmail
} from '#lib/server/v2/contacts.js';
import { readableError } from '#lib/server/v2/form-errors.js';
import { apiStatus } from '#lib/api-errors.js';
import { eraseAction } from '#lib/server/v2/personal-data.js';
import { loadRelated, relatedActions } from '#lib/server/v2/related-records.js';
import { recordDuplicates } from '#lib/server/v2/duplicates.js';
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
  const [contact, duplicates, related, { sources }, logged, emailTemplates] = await Promise.all([
    getContact({ cookies }, params.id),
    recordDuplicates({ cookies }, 'contacts', params.id),
    loadRelated({ cookies }, 'contact', params.id),
    getLeadSources({ cookies }),
    listInteractions({ cookies }, 'contact', params.id),
    templatesFor({ cookies }, 'contact', params.id)
  ]);
  return {
    ...contact,
    activity: withInteractions(contact.activity, logged.interactions),
    interactions: {
      live: logged.state !== 'absent',
      failed: logged.state === 'failed',
      more: Math.max(0, logged.count - logged.interactions.length)
    },
    duplicates,
    related,
    sources,
    emailTemplates,
    isAdmin: viewerIsAdmin(cookies)
  };
};

export const actions: Actions = {
  ...relatedActions('contact'),
  ...interactionActions('contact'),
  /**
   * Log a note against the contact, with an optional file. The body carries only
   * the note text and the file; who wrote it and which org it belongs to are
   * derived server-side from the JWT (see `addContactNote`), never from the form.
   *
   * A contact accepts a file on its own, unlike a lead, `ContactDetailView.post`
   * saves the attachment in a separate block from the comment, so this refuses
   * only the empty case: nothing typed and nothing picked. The DRF view enforces
   * the same access as reading the contact, so this action cannot post to a
   * contact the caller could not open.
   */
  note: async ({ cookies, params, request }) => {
    const form = await request.formData();
    const comment = form.get('comment')?.toString().trim() ?? '';

    const picked = form.get('attachment');
    const file =
      picked && typeof picked === 'object' && 'size' in picked && picked.size > 0 ? picked : null;

    if (!comment && !file) {
      return fail(400, { message: 'Write a note or attach a file before you save.' });
    }

    try {
      await addContactNote({ cookies }, params.id, comment, file);
    } catch (err) {
      const message = (err as { message?: unknown } | null | undefined)?.message;
      return fail(400, { message: String(message ?? 'Could not save that note.') });
    }

    return { noted: true };
  },
  /**
   * Delete this contact. The API applies the delete rule and answers 403 or 404
   * when it refuses; the page shows its sentence. On success the contact is
   * gone, so the list is where to land.
   */
  delete: async ({ cookies, params }) => {
    try {
      await deleteContact({ cookies }, params.id);
    } catch (err) {
      const status = apiStatus(err);
      const code = status !== undefined && status >= 400 && status < 500 ? status : 400;
      return fail(code, { deleteError: readableError(err, 'Could not delete this contact.') });
    }
    redirect(303, '/contacts');
  },
  unblockEmail: async ({ cookies, params }) => {
    try {
      await unblockEmail({ cookies }, params.id);
    } catch (err) {
      return fail(400, { unblockError: readableError(err, 'Could not unblock this address.') });
    }
    return { unblocked: true };
  },
  erase: (event) => eraseAction('contact', event)
};
