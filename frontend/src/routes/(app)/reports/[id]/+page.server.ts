import { error, fail, redirect } from '@sveltejs/kit';
import { apiStatus } from '#lib/api-errors.js';
import {
  builderHref,
  deleteCustomReport,
  filterOptions,
  getCustomReport,
  keptFilters,
  reportOptions,
  savedFigures,
  sentence
} from '#lib/server/v2/custom-reports.js';
import { describeReport, filterWords, isReportModule } from '#lib/v2/custom-reports.js';
import type { Actions, PageServerLoad } from './$types';

export const load: PageServerLoad = async (event) => {
  const { params, url, locals } = event;
  const report = await getCustomReport(event, params.id);
  const { module } = report;
  if (!isReportModule(module)) error(404, 'This report is on a list this page cannot show.');
  const filtered = Object.keys(report.filters).length > 0;
  const [figures, lists, options] = await Promise.all([
    savedFigures(event, params.id),
    reportOptions(event),
    filtered ? filterOptions(event, module, locals.user?.email) : null
  ]);
  const list = lists.find((l) => l.module === module);
  return {
    report,
    about: list ? describeReport(report, list) : '',
    ...figures,
    filters: options
      ? filterWords(module, new URL(builderHref(url, report), url), report.filters, options)
      : [],
    kept: Object.keys(keptFilters(module, report.filters)).length
  };
};

export const actions: Actions = {
  delete: async (event) => {
    try {
      await deleteCustomReport(event, event.params.id);
    } catch (err) {
      const status = apiStatus(err);
      if (!status) throw err;
      // Already gone is what was asked for.
      if (status !== 404) {
        return fail(status === 403 ? 403 : 400, {
          error: sentence(err, 'Could not delete this report.')
        });
      }
    }
    redirect(303, '/reports');
  }
};
