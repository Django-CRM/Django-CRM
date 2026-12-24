import { redirect } from '@sveltejs/kit';
import { getCatalogue, refusedSave } from '#lib/server/v2/automation.js';
import {
  createScoringRule,
  listScoringRules,
  scoringRuleFromForm
} from '#lib/server/v2/scoring-rules.js';
import type { Actions, PageServerLoad } from './$types';

export const load: PageServerLoad = async ({ cookies }) => {
  // The rules first, so a member is refused once.
  const listed = await listScoringRules({ cookies });
  if (!listed) return { catalogue: null, fields: [] };
  return { catalogue: await getCatalogue({ cookies }), fields: listed.fields };
};

export const actions: Actions = {
  async save(event) {
    const form = await event.request.formData();
    try {
      await createScoringRule(event, scoringRuleFromForm(form));
    } catch (err) {
      return refusedSave(err);
    }
    redirect(303, '/settings/scoring-rules');
  }
};
