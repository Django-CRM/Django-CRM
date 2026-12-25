/**
 * Lead sources: the org's editable list behind every source picker, and the
 * wiring of `/settings/lead-sources`.
 *
 * Any member reads `GET /leads/sources/`; adding, renaming, retiring and
 * ordering are admin-only, and the API decides. There is no delete: a retired
 * source stays on the records that carry it.
 *
 * An API older than this list answers 404. Pickers then fall back to the old
 * fixed list (`LEGACY_LEAD_SOURCES`, which that API validates against), and
 * the settings page says the feature is not available.
 */
import { error, type Cookies } from '@sveltejs/kit';
import { apiRequest } from '#lib/api-helpers.js';
import { apiErrorBody, apiStatus } from '#lib/api-errors.js';
import { rethrowModuleOff } from '#lib/server/v2/modules.js';
import { viewerIsAdmin } from '#lib/server/v2/organization.js';
import { LEGACY_LEAD_SOURCES, type LeadSource } from '#lib/v2/lead-sources.js';
import { UUID } from '#lib/v2/custom-objects.js';
import type { components } from '#lib/api-schema.js';

const NOT_AVAILABLE = 'Lead sources are not available here.';
const SOURCE_GONE = 'That source does not exist.';

type Event = { cookies: Cookies };
type Schemas = components['schemas'];

function shape(resp: Schemas['LeadSourceListResponse'] | null | undefined): LeadSource[] {
  const rows = Array.isArray(resp?.sources) ? resp.sources : [];
  return rows
    .filter((s) => s && typeof s.key === 'string')
    .map((s) => ({
      id: s.id ?? null,
      key: s.key,
      label: typeof s.label === 'string' && s.label ? s.label : s.key,
      is_active: s.is_active !== false,
      order: Number.isFinite(s.order) ? s.order : 0,
      reminder_minutes: s.reminder_minutes
    }))
    .sort((a, b) => a.order - b.order);
}

/**
 * The list for a picker, a filter or a label, retired sources included.
 * Never throws: `live` is false when the API has no list (404, and then the
 * old fixed list stands in) or could not be read (and then the list is empty,
 * so a form keeps a record's value rather than offering keys the API refuses).
 */
export async function getLeadSources({
  cookies
}: Event): Promise<{ sources: LeadSource[]; live: boolean }> {
  try {
    const resp: Schemas['LeadSourceListResponse'] = await apiRequest(
      '/leads/sources/',
      { quietErrors: true, expectedStatuses: [404] },
      { cookies }
    );
    return { sources: shape(resp), live: true };
  } catch (err) {
    if (apiStatus(err) === 404 && apiErrorBody(err)?.code !== 'module_off') {
      return { sources: LEGACY_LEAD_SOURCES, live: false };
    }
    return { sources: [], live: false };
  }
}

/** The settings page's list. A 404 is the page's answer: no such feature here. */
export async function listSourcesForSettings({
  cookies
}: Event): Promise<{ sources: LeadSource[]; canEdit: boolean }> {
  try {
    const resp: Schemas['LeadSourceListResponse'] = await apiRequest(
      '/leads/sources/',
      { expectedStatuses: [404] },
      { cookies }
    );
    // A display hint; every write is refused server-side to a member.
    return { sources: shape(resp), canEdit: viewerIsAdmin(cookies) };
  } catch (err) {
    rethrowModuleOff(err);
    if (apiStatus(err) === 404) error(404, NOT_AVAILABLE);
    throw err;
  }
}

/**
 * The settings hub's numbers: null when they cannot be read, false when the
 * API has no list, so the hub hides the row.
 */
export async function leadSourcesSummary({
  cookies
}: Event): Promise<{ active: number; count: number } | null | false> {
  try {
    const resp: Schemas['LeadSourceListResponse'] = await apiRequest(
      '/leads/sources/',
      { quietErrors: true, expectedStatuses: [404] },
      { cookies }
    );
    const sources = shape(resp);
    return { active: sources.filter((s) => s.is_active).length, count: sources.length };
  } catch (err) {
    return apiStatus(err) === 404 && apiErrorBody(err)?.code !== 'module_off' ? false : null;
  }
}

function checkId(id: string) {
  if (typeof id !== 'string' || !UUID.test(id)) error(404, SOURCE_GONE);
  return id;
}

/** The key is derived from the label server-side, so only the label is sent. */
export async function createLeadSource(
  { cookies }: Event,
  label: string
): Promise<Schemas['LeadSource']> {
  const clean = String(label ?? '').trim();
  if (!clean) throw new Error('A source needs a name.');
  return await apiRequest(
    '/leads/sources/',
    { method: 'POST', body: { label: clean } },
    { cookies }
  );
}

/**
 * Rename, retire or set the reminder time. The key never changes, because
 * records store it.
 */
export async function updateLeadSource(
  { cookies }: Event,
  id: string,
  values: { label?: string; is_active?: boolean; reminder_minutes?: number | null }
): Promise<Schemas['LeadSource']> {
  checkId(id);
  const body: Schemas['PatchedSourceUpdateRequest'] = {};
  if (values.label !== undefined) {
    body.label = String(values.label).trim();
    if (!body.label) throw new Error('A source needs a name.');
  }
  if (values.reminder_minutes !== undefined) {
    body.reminder_minutes = values.reminder_minutes as typeof body.reminder_minutes;
  }
  if (values.is_active !== undefined) body.is_active = values.is_active === true;
  return await apiRequest(`/leads/sources/${id}/`, { method: 'PATCH', body }, { cookies });
}

/** @param keys every key, in the new order */
export async function orderLeadSources(
  { cookies }: Event,
  keys: string[]
): Promise<Schemas['LeadSourceListResponse']> {
  return await apiRequest(
    '/leads/sources/order/',
    { method: 'POST', body: { keys: keys.map(String) } },
    { cookies }
  );
}
