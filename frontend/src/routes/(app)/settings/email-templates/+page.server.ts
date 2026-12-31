import { fail } from '@sveltejs/kit';
import {
  deleteEmailTemplate,
  listEmailTemplates,
  saveEmailTemplate
} from '#lib/server/v2/email-templates.js';
import { readableError } from '#lib/server/v2/form-errors.js';
import type { Actions, PageServerLoad } from './$types';

export const load: PageServerLoad = async ({ cookies }) => listEmailTemplates({ cookies });

const text = (form: FormData, name: string) => form.get(name)?.toString() ?? '';

export const actions: Actions = {
  save: async ({ cookies, request }) => {
    const form = await request.formData();
    try {
      await saveEmailTemplate({ cookies }, text(form, 'id'), {
        name: text(form, 'name'),
        subject: text(form, 'subject'),
        // A form submits CRLF, which would count twice against the limit.
        body: text(form, 'body').replace(/\r\n/g, '\n'),
        shared: text(form, 'shared') === 'true'
      });
    } catch (err) {
      return fail(400, { saveError: readableError(err, 'Could not save the template.') });
    }
    return { saved: true };
  },

  delete: async ({ cookies, request }) => {
    const form = await request.formData();
    try {
      await deleteEmailTemplate({ cookies }, text(form, 'id'));
    } catch (err) {
      return fail(400, { deleteError: readableError(err, 'Could not delete the template.') });
    }
    return { deleted: true };
  }
};
