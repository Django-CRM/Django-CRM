import { redirect } from '@sveltejs/kit';
import { getCatalogue, refusedSave } from '#lib/server/v2/automation.js';
import { createValidationRule, validationRuleFromForm } from '#lib/server/v2/validation-rules.js';
import { apiStatus } from '#lib/api-errors.js';
import type { Actions, PageServerLoad } from './$types';

export const load: PageServerLoad = async ({ cookies }) => {
  try {
    return { catalogue: await getCatalogue({ cookies }) };
  } catch (err) {
    if (apiStatus(err) === 403) return { catalogue: null };
    throw err;
  }
};

export const actions: Actions = {
  async save(event) {
    const form = await event.request.formData();
    try {
      await createValidationRule(event, validationRuleFromForm(form, { create: true }));
    } catch (err) {
      return refusedSave(err);
    }
    redirect(303, '/settings/validation-rules');
  }
};
