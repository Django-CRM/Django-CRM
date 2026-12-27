import { fail } from '@sveltejs/kit';
import {
  getEstimateApprovalRules,
  createEstimateRule,
  updateEstimateRule,
  setEstimateRuleActive,
  deleteEstimateRule,
  type RuleForm
} from '#lib/server/v2/estimate-approvals.js';
import { getOrgPeopleAndTeams } from '#lib/server/v2/org-people.js';
import { readableError } from '#lib/server/v2/form-errors.js';
import type { Actions, PageServerLoad } from './$types';

export const load: PageServerLoad = async ({ cookies }) => {
  const [rules, { people, options_failed }] = await Promise.all([
    getEstimateApprovalRules({ cookies }),
    getOrgPeopleAndTeams(cookies)
  ]);
  return { ...rules, people, options_failed };
};

const text = (form: FormData, name: string) => form.get(name)?.toString().trim() ?? '';

function readRule(form: FormData): RuleForm {
  const values: RuleForm = {
    name: text(form, 'name'),
    min_discount_percent: text(form, 'min_discount_percent'),
    min_total: text(form, 'min_total'),
    currency: text(form, 'currency'),
    approver_role: text(form, 'approver_role')
  };
  // The form says whether it could offer the people at all: with no list, an
  // empty selection is not a choice to have nobody.
  if (form.has('people_loaded')) {
    values.approver_ids = form.getAll('approver_ids').map(String);
  }
  return values;
}

export const actions: Actions = {
  async save(event) {
    const form = await event.request.formData();
    const id = text(form, 'id');
    try {
      if (id) await updateEstimateRule(event, id, readRule(form));
      else await createEstimateRule(event, readRule(form));
    } catch (err) {
      return fail(400, { saveError: readableError(err, 'Could not save the rule.') });
    }
    return { saved: true };
  },

  async active(event) {
    const form = await event.request.formData();
    try {
      await setEstimateRuleActive(event, text(form, 'id'), text(form, 'is_active') === 'true');
    } catch (err) {
      return fail(400, { rowError: readableError(err, 'Could not change the rule.') });
    }
    return { saved: true };
  },

  async remove(event) {
    const form = await event.request.formData();
    try {
      return await deleteEstimateRule(event, text(form, 'id'));
    } catch (err) {
      return fail(400, { rowError: readableError(err, 'Could not delete the rule.') });
    }
  }
};
