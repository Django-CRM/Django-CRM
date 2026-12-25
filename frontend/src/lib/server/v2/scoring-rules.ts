/** The lead scoring rules API, behind `/settings/scoring-rules`. Server-only. */
import { error, type Cookies } from '@sveltejs/kit';
import { apiRequest, type FormBody } from '#lib/api-helpers.js';
import { apiStatus } from '#lib/api-errors.js';
import { ruleBody } from '#lib/server/v2/automation.js';
import { checkId } from '#lib/server/v2/custom-objects.js';
import type { components } from '#lib/api-schema.js';

export const RULE_GONE = 'That rule does not exist, or you do not have access to it.';
// The hosted web app can run ahead of its API during a release.
export const NOT_AVAILABLE = 'Lead scoring is not available here.';
const UNREADABLE = 'Could not read the rule.';

type Event = { cookies: Cookies };
type Schemas = components['schemas'];
type Rule = Schemas['ScoringRule'];

/**
 * The org's rules and the lead fields they may read, or null for a member,
 * whom the API answers with a 403.
 */
export async function listScoringRules({
  cookies
}: Event): Promise<Schemas['ScoringRuleListResponse'] | null> {
  try {
    const resp: Schemas['ScoringRuleListResponse'] = await apiRequest(
      '/automation/scoring-rules/',
      { expectedStatuses: [403, 404] },
      { cookies }
    );
    return { results: resp?.results ?? [], fields: resp?.fields ?? [] };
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
export async function scoringSummary({ cookies }: Event): Promise<Rule[] | null | false> {
  try {
    const resp: Schemas['ScoringRuleListResponse'] = await apiRequest(
      '/automation/scoring-rules/',
      { quietErrors: true },
      { cookies }
    );
    return resp?.results ?? [];
  } catch (err) {
    return apiStatus(err) === 404 ? false : null;
  }
}

export async function getScoringRule({ cookies }: Event, id: string): Promise<Rule> {
  checkId(id);
  try {
    return await apiRequest(
      `/automation/scoring-rules/${id}/`,
      { expectedStatuses: [403, 404] },
      { cookies }
    );
  } catch (err) {
    if (apiStatus(err) === 404) error(404, RULE_GONE);
    throw err;
  }
}

export async function createScoringRule(
  { cookies }: Event,
  body: FormBody<Schemas['ScoringRuleRequest']>
): Promise<Rule> {
  return await apiRequest('/automation/scoring-rules/', { method: 'POST', body }, { cookies });
}

export async function updateScoringRule(
  { cookies }: Event,
  id: string,
  body: FormBody<Schemas['PatchedScoringRuleRequest']>
): Promise<Rule> {
  checkId(id);
  return await apiRequest(
    `/automation/scoring-rules/${id}/`,
    { method: 'PATCH', body },
    { cookies }
  );
}

export async function deleteScoringRule({ cookies }: Event, id: string) {
  checkId(id);
  await apiRequest(`/automation/scoring-rules/${id}/`, { method: 'DELETE' }, { cookies });
}

/** The editor's `rule` field rebuilt key by key; the API validates the values. */
export function scoringRuleFromForm(form: FormData): FormBody<Schemas['ScoringRuleRequest']> {
  let parsed: Record<string, unknown>;
  try {
    parsed = JSON.parse(String(form.get('rule') ?? '')) as Record<string, unknown>;
  } catch {
    throw new Error(UNREADABLE);
  }
  // Rebuilds the parts every kind of rule shares, and refuses what is no object.
  const { name, match, conditions } = ruleBody(parsed, { create: false });
  return {
    name,
    match,
    conditions,
    points: parsed.points,
    is_active: parsed.is_active === true
  };
}
