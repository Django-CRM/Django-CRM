import { error, fail, redirect } from '@sveltejs/kit';
import { apiStatus } from '#lib/api-errors.js';
import {
  builderHref,
  getCustomReport,
  keptFilters,
  loadBuilder,
  pickList,
  readBuilder,
  readSaveForm,
  reportOptions,
  sentence,
  updateCustomReport
} from '#lib/server/v2/custom-reports.js';
import type { ReportModule } from '#lib/v2/custom-reports.js';
import type { Actions, PageServerLoad } from './$types';

const NOT_YOURS = 'Only the person who made this report can change it.';

/** With no `list` in the URL the page was just opened, so the report fills it in. */
export const load: PageServerLoad = async (event) => {
  const report = await getCustomReport(event, event.params.id);
  if (!report.is_mine) error(403, NOT_YOURS);
  if (!event.url.searchParams.has('list')) redirect(307, builderHref(event.url, report));
  const lists = await reportOptions(event);
  // A report cannot move to another list, whatever the URL says.
  const list = pickList(lists, report.module);
  const kept = keptFilters(report.module as ReportModule, report.filters);
  return { report, ...(await loadBuilder(event, lists, list, kept)) };
};

export const actions: Actions = {
  save: async (event) => {
    const values = readSaveForm(await event.request.formData());
    if (!values.name) return fail(400, { values, error: 'Give the report a name.' });
    const report = await getCustomReport(event, event.params.id);
    const params = event.url.searchParams;
    // Without the builder's settings this would save defaults over the report.
    if (!params.has('list')) redirect(303, builderHref(event.url, report));
    const list = pickList(await reportOptions(event), report.module);
    const kept = keptFilters(report.module as ReportModule, report.filters);
    const { def, filters } = readBuilder(params, list, kept);
    try {
      await updateCustomReport(event, report.id, { ...values, ...def, filters });
    } catch (err) {
      const status = apiStatus(err);
      if (status === 403) return fail(403, { values, error: NOT_YOURS });
      if (status !== 400) throw err;
      return fail(400, { values, error: sentence(err, 'Could not save this report.') });
    }
    redirect(303, `/reports/${report.id}`);
  }
};
