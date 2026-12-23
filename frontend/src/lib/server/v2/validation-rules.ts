/** The validation rules API, behind `/settings/validation-rules`. Server-only. */
import { error, type Cookies } from '@sveltejs/kit';
import { apiRequest, type FormBody } from '#lib/api-helpers.js';
import { apiStatus } from '#lib/api-errors.js';
import { ruleBody } from '#lib/server/v2/automation.js';
import { checkId } from '#lib/server/v2/custom-objects.js';
import type { components } from '#lib/api-schema.js';

export const RULE_GONE = 'That rule does not exist, or you do not have access to it.';
// The hosted web app can run ahead of its API during a release.
export const NOT_AVAILABLE = 'Validation rules are not available here.';
const UNREADABLE = 'Could not read the rule.';

type Event = { cookies: Cookies };
type Schemas = components['schemas'];
type Rule = Schemas['ValidationRule'];

/** The org's rules, or null for a member, whom the API answers with a 403. */
export async function listValidationRules({ cookies }: Event): Promise<Rule[] | null> {
  try {
    const resp: Schemas['ValidationRuleListResponse'] = await apiRequest(
      '/automation/validation-rules/',
      { expectedStatuses: [403, 404] },
      { cookies }
    );
    return resp?.results ?? [];
  } catch (err) {
    if (apiStatus(err) === 403) return null;
    if (apiStatus(err) === 404) error(404, NOT_AVAILABLE);
    throw err;
  }
}

/**
 * The rules for the Settings row. Null when they cannot be read, so the row
 * shows without a count; false when the API has none, so the row is hidden.
 */
export async function validationSummary({ cookies }: Event): Promise<Rule[] | null | false> {
  try {
    const resp: Schemas['ValidationRuleListResponse'] = await apiRequest(
      '/automation/validation-rules/',
      { quietErrors: true },
      { cookies }
    );
    return resp?.results ?? [];
  } catch (err) {
    return apiStatus(err) === 404 ? false : null;
  }
}

export async function getValidationRule({ cookies }: Event, id: string): Promise<Rule> {
  checkId(id);
  try {
    return await apiRequest(
      `/automation/validation-rules/${id}/`,
      { expectedStatuses: [403, 404] },
      { cookies }
    );
  } catch (err) {
    if (apiStatus(err) === 404) error(404, RULE_GONE);
    throw err;
  }
}

export async function createValidationRule(
  { cookies }: Event,
  body: FormBody<Schemas['ValidationRuleRequest']>
): Promise<Rule> {
  return await apiRequest('/automation/validation-rules/', { method: 'POST', body }, { cookies });
}

export async function updateValidationRule(
  { cookies }: Event,
  id: string,
  body: FormBody<Schemas['PatchedValidationRuleRequest']>
): Promise<Rule> {
  checkId(id);
  return await apiRequest(
    `/automation/validation-rules/${id}/`,
    { method: 'PATCH', body },
    { cookies }
  );
}

export async function deleteValidationRule({ cookies }: Event, id: string) {
  checkId(id);
  await apiRequest(`/automation/validation-rules/${id}/`, { method: 'DELETE' }, { cookies });
}

/** The editor's `rule` field rebuilt key by key; the API validates the values. */
export function validationRuleFromForm(
  form: FormData,
  options: { create: boolean }
): FormBody<Schemas['ValidationRuleRequest']> {
  let parsed: Record<string, unknown>;
  try {
    parsed = JSON.parse(String(form.get('rule') ?? '')) as Record<string, unknown>;
  } catch {
    throw new Error(UNREADABLE);
  }
  // Rebuilds the parts both kinds of rule share, and refuses what is no object.
  const { name, match, conditions, object_key } = ruleBody(parsed, options);
  return {
    name,
    match,
    conditions,
    ...(options.create ? { object_key } : {}),
    message: parsed.message,
    field: parsed.field,
    is_active: parsed.is_active === true
  };
}
