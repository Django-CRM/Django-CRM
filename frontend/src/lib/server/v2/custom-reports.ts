/**
 * Custom reports (#782), the server half: `/api/reports/` and the option lists
 * the builder's filters need. The API decides who may open, change and delete a
 * report and checks every filter against its list; nothing here gates.
 */
import { error, fail, redirect, type Cookies } from '@sveltejs/kit';
import { apiRequest } from '#lib/api-helpers.js';
import { apiErrorBody, apiStatus, firstMessage } from '#lib/api-errors.js';
import { UUID } from '#lib/v2/custom-objects.js';
import { pickFilters, viewHref, type Spec } from '#lib/v2/saved-views.js';
import {
  LIST_PAGE,
  builderParams,
  isReportModule,
  readDefinition,
  type Definition,
  type FilterOptions,
  type ReportData,
  type ReportList,
  type ReportModule
} from '#lib/v2/custom-reports.js';
import { FILTERS } from '#lib/v2/filters.js';
import { sourceFilterOptions } from '#lib/v2/lead-sources.js';
import { savedViewSpec } from './saved-views.js';
import { readableError } from './form-errors.js';
import { getOrgPeopleAndTeams, resolveMe } from './org-people.js';
import { getTags } from './tags.js';
import { getLeadSources } from './lead-sources.js';
import { listPipelines } from './deals.js';
import { listAccountsPicker } from './accounts.js';
import type { components } from '#lib/api-schema.js';

type Schemas = components['schemas'];
type Filters = Record<string, string[]>;
type Event = { cookies: Cookies };

const GONE = 'That report does not exist, or you cannot see it.';
const NO_DASHBOARD = 'That dashboard does not exist, or you cannot see it.';

export async function listCustomReports({ cookies }: Event) {
  const resp: Schemas['ReportListResponse'] = await apiRequest('/reports/', {}, { cookies });
  return resp.reports;
}

/** The lists this org has that a report can be made from. */
export async function reportOptions({ cookies }: Event): Promise<ReportList[]> {
  const resp: Schemas['ReportOptions'] = await apiRequest('/reports/options/', {}, { cookies });
  return resp.lists.filter((l) => isReportModule(l.module));
}

function checkId(id: string, gone = GONE) {
  if (!UUID.test(id)) error(404, gone);
  return id;
}

export async function getCustomReport({ cookies }: Event, id: string) {
  try {
    const report: Schemas['SavedReport'] = await apiRequest(
      `/reports/${checkId(id)}/`,
      { expectedStatuses: [404] },
      { cookies }
    );
    return report;
  } catch (err) {
    if (apiStatus(err) === 404) error(404, GONE);
    throw err;
  }
}

/** The figures, or the API's sentence saying why it would not work them out. */
type Figures = { figures: ReportData | null; refused: string | null };

async function figures(ask: () => Promise<ReportData>): Promise<Figures> {
  try {
    return { figures: await ask(), refused: null };
  } catch (err) {
    if (apiStatus(err) !== 400) throw err;
    return { figures: null, refused: sentence(err, 'These figures could not be worked out.') };
  }
}

/** The API writes each refusal as a whole sentence, so its field name is dropped. */
export function sentence(err: unknown, fallback: string): string {
  const body = apiErrorBody(err);
  const errors = body?.errors && typeof body.errors === 'object' ? body.errors : body;
  const first: unknown = errors && typeof errors === 'object' ? Object.values(errors)[0] : null;
  const text = firstMessage(first);
  return typeof text === 'string' && text.trim() ? text : readableError(err, fallback);
}

export const savedFigures = ({ cookies }: Event, id: string) =>
  figures(() =>
    apiRequest<ReportData>(
      `/reports/${checkId(id)}/data/`,
      { expectedStatuses: [400] },
      { cookies }
    )
  );

export const previewFigures = ({ cookies }: Event, def: Definition, filters: Filters) =>
  figures(() =>
    apiRequest<ReportData>(
      '/reports/preview/',
      {
        method: 'POST',
        body: { ...def, filters } satisfies Schemas['ReportDefinitionRequest'],
        expectedStatuses: [400]
      },
      { cookies }
    )
  );

/**
 * How the builder's URL maps onto a report's filters: the list page's own
 * mapping, less the sort order. Contacts show active ones unless `?inactive=1`,
 * a default their page applies outside its filters, so it is stated here the
 * way tickets state their open statuses.
 */
export function reportSpec(module: ReportModule): Spec {
  const spec = savedViewSpec(module, new URLSearchParams());
  const keys = spec.keys.filter((k) => k !== 'sort');
  // The leads list never shows these, so its page has no such filter to borrow.
  if (module === 'leads') keys.push('converted');
  if (module !== 'contacts') return { ...spec, keys, keep: [] };
  return {
    ...spec,
    keys: [...keys, 'is_active'],
    implicit: { key: 'is_active', values: ['true'], allParam: 'inactive' }
  };
}

/**
 * Filters set somewhere else (a date or a custom field, through the API or the
 * phone) that the web has no control for. They are kept, never dropped: a
 * report that quietly lost one would show different figures under its old name.
 */
export function keptFilters(module: ReportModule, filters: Filters): Filters {
  const { keys } = reportSpec(module);
  return Object.fromEntries(Object.entries(filters).filter(([key]) => !keys.includes(key)));
}

/** A saved report as a builder URL on `url`'s path. */
export function builderHref(url: URL, report: Definition & { filters: Filters }): string {
  if (!isReportModule(report.module)) error(404, GONE);
  const filtered = new URL(viewHref(url, report.filters, reportSpec(report.module)), url);
  for (const [key, value] of Object.entries(builderParams(report))) {
    filtered.searchParams.set(key, value);
  }
  return filtered.pathname + filtered.search;
}

/** The list a builder URL names, or the first the org has. */
export function pickList(lists: ReportList[], wanted: string | null): ReportList {
  const list = wanted ? lists.find((l) => l.module === wanted) : lists[0];
  if (!list) error(404, 'There is no such list to report on, or it is switched off.');
  return list;
}

/** What a builder URL asks for, in the API's terms. */
export function readBuilder(params: URLSearchParams, list: ReportList, kept: Filters = {}) {
  return {
    def: readDefinition(params, list),
    filters: { ...pickFilters(params, reportSpec(list.module as ReportModule)), ...kept }
  };
}

/** Only the option lists this list's filters use. */
export async function filterOptions(
  { cookies }: Event,
  module: ReportModule,
  viewerEmail: string | undefined
): Promise<FilterOptions & { meId: string | null }> {
  const types = FILTERS[LIST_PAGE[module]].fields.map((f) => f.type);
  const deals = module === 'opportunities';
  const [org, tags, accounts, sources, pipelines] = await Promise.all([
    getOrgPeopleAndTeams(cookies),
    types.includes('tag') ? getTags({ cookies }).catch(() => ({ tags: [] })) : { tags: [] },
    types.includes('account')
      ? listAccountsPicker({ cookies }).catch(() => ({ accounts: [] }))
      : { accounts: [] },
    types.includes('source') ? getLeadSources({ cookies }) : { sources: [], live: false },
    deals ? listPipelines(cookies).catch(() => []) : []
  ]);
  const stages = new Map<string, string>();
  for (const stage of pipelines.flatMap((p) => p.stages)) {
    if (!stages.has(stage.code)) stages.set(stage.code, stage.label);
  }
  return {
    people: org.people.map(({ id, name }) => ({ id, name })),
    meId: resolveMe(org.people, viewerEmail),
    tags: tags.tags.map(({ id, name }) => ({ id, name })),
    accounts: accounts.accounts,
    sources: deals && !sources.live ? [] : sourceFilterOptions(sources.sources),
    stages: [...stages].map(([id, name]) => ({ id, name })),
    pipelines: pipelines.map(({ id, name }) => ({ id, name }))
  };
}

/** The builder's whole `load`, for a new report and for one being changed. */
export async function loadBuilder(
  event: Event & { url: URL; locals: App.Locals },
  lists: ReportList[],
  list: ReportList,
  kept: Filters = {}
) {
  const { def, filters } = readBuilder(event.url.searchParams, list, kept);
  const [options, preview] = await Promise.all([
    filterOptions(event, list.module as ReportModule, event.locals.user?.email),
    previewFigures(event, def, filters)
  ]);
  return { lists, list, def, options, preview, kept: Object.keys(kept).length };
}

/** `name` and `is_shared` off the save form; the rest of the report is its URL. */
export function readSaveForm(form: FormData) {
  return {
    name: String(form.get('name') ?? '').trim(),
    is_shared: form.get('is_shared') === 'true'
  };
}

export async function createCustomReport(
  { cookies }: Event,
  body: Schemas['SavedReportRequest']
): Promise<Schemas['SavedReport']> {
  return await apiRequest('/reports/', { method: 'POST', body }, { cookies });
}

export async function updateCustomReport(
  { cookies }: Event,
  id: string,
  body: Schemas['PatchedSavedReportRequest']
): Promise<Schemas['SavedReport']> {
  return await apiRequest(`/reports/${checkId(id)}/`, { method: 'PATCH', body }, { cookies });
}

export async function deleteCustomReport({ cookies }: Event, id: string) {
  await apiRequest(`/reports/${checkId(id)}/`, { method: 'DELETE' }, { cookies });
}

/* ── dashboards: saved reports on one page ──────────────────────────────── */

export async function listDashboards({ cookies }: Event) {
  const resp: Schemas['ReportDashboardListResponse'] = await apiRequest(
    '/reports/dashboards/',
    {},
    { cookies }
  );
  return resp;
}

export async function getDashboard({ cookies }: Event, id: string) {
  try {
    const found: Schemas['ReportDashboard'] = await apiRequest(
      `/reports/dashboards/${checkId(id, NO_DASHBOARD)}/`,
      { expectedStatuses: [404] },
      { cookies }
    );
    return found;
  } catch (err) {
    if (apiStatus(err) === 404) error(404, NO_DASHBOARD);
    throw err;
  }
}

/**
 * A dashboard's figures, one report at a time and each as the person looking.
 * A report that fails says so in its own box; the others still show.
 */
export function dashboardFigures(event: Event, reports: Schemas['SavedReport'][]) {
  return Promise.all(
    reports.map((report) =>
      savedFigures(event, report.id).catch((err: unknown): Figures => {
        if (apiStatus(err) === 401) throw err;
        return { figures: null, refused: 'These figures could not be loaded. Try again.' };
      })
    )
  );
}

export function readDashboardForm(form: FormData) {
  return { ...readSaveForm(form), reports: form.getAll('report').map(String) };
}

export async function createDashboard(
  { cookies }: Event,
  body: Schemas['ReportDashboardWriteRequest']
): Promise<Schemas['ReportDashboard']> {
  return await apiRequest('/reports/dashboards/', { method: 'POST', body }, { cookies });
}

export async function updateDashboard(
  { cookies }: Event,
  id: string,
  body: Schemas['PatchedReportDashboardWriteRequest']
): Promise<Schemas['ReportDashboard']> {
  return await apiRequest(
    `/reports/dashboards/${checkId(id, NO_DASHBOARD)}/`,
    { method: 'PATCH', body },
    { cookies }
  );
}

export async function deleteDashboard({ cookies }: Event, id: string) {
  await apiRequest(
    `/reports/dashboards/${checkId(id, NO_DASHBOARD)}/`,
    { method: 'DELETE' },
    { cookies }
  );
}

/** Runs a delete, and says what the page should show. One already gone is done. */
export async function tryDelete(ask: () => Promise<void>, fallback: string) {
  try {
    await ask();
  } catch (err) {
    const status = apiStatus(err);
    if (!status) throw err;
    if (status !== 404) {
      return fail(status === 403 ? 403 : 400, { error: sentence(err, fallback) });
    }
  }
  redirect(303, '/reports');
}
