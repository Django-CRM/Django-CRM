import { error, fail, redirect } from '@sveltejs/kit';
import { getCatalogue, refusedSave } from '#lib/server/v2/automation.js';
import {
  deleteScoringRule,
  getScoringRule,
  listScoringRules,
  updateScoringRule,
  scoringRuleFromForm,
  RULE_GONE
} from '#lib/server/v2/scoring-rules.js';
import { readableError } from '#lib/server/v2/form-errors.js';
import { apiStatus } from '#lib/api-errors.js';
import { UUID } from '#lib/v2/custom-objects.js';
import type { Actions, PageServerLoad } from './$types';

export const load: PageServerLoad = async (event) => {
  const { id } = event.params;
  if (!UUID.test(id)) error(404, RULE_GONE);
  try {
    // The rule first, so a member is refused once.
    const rule = await getScoringRule(event, id);
    const [catalogue, listed] = await Promise.all([getCatalogue(event), listScoringRules(event)]);
    return { rule, catalogue, fields: listed?.fields ?? [] };
  } catch (err) {
    if (apiStatus(err) === 403) return { rule: null, catalogue: null, fields: [] };
    throw err;
  }
};

export const actions: Actions = {
  async save(event) {
    const { id } = event.params;
    if (!UUID.test(id)) return fail(400, { save: { general: RULE_GONE, rows: {} } });
    const form = await event.request.formData();
    try {
      await updateScoringRule(event, id, scoringRuleFromForm(form));
    } catch (err) {
      return refusedSave(err);
    }
    return { saved: true };
  },

  async remove(event) {
    const { id } = event.params;
    if (!UUID.test(id)) return fail(400, { remove: { general: RULE_GONE } });
    try {
      await deleteScoringRule(event, id);
    } catch (err) {
      return fail(400, { remove: { general: readableError(err, 'Could not delete the rule.') } });
    }
    redirect(303, '/settings/scoring-rules');
  }
};
