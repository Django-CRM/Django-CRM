import { listCustomReports, listDashboards, reportOptions } from '#lib/server/v2/custom-reports.js';
import { describeReport, fixedReports, startingPoints, whoSees } from '#lib/v2/custom-reports.js';
import { count, plural } from '#lib/v2/format.js';
import { getModules } from '#lib/server/v2/modules.js';
import { viewerIsAdmin } from '#lib/server/v2/organization.js';
import type { PageServerLoad } from './$types';

export const load: PageServerLoad = async (event) => {
  const [reports, { dashboards }, lists, answer] = await Promise.all([
    listCustomReports(event),
    listDashboards(event),
    reportOptions(event),
    getModules(event)
  ]);
  return {
    reports: reports.map((report) => {
      const list = lists.find((l) => l.module === report.module);
      return { ...report, about: list ? describeReport(report, list) : report.module };
    }),
    dashboards: dashboards.map((d) => ({
      title: d.name,
      href: `/reports/dashboards/${d.id}`,
      body: `${count(d.reports.length)} ${plural(d.reports.length, 'report', 'reports')} · ${whoSees(d)}`
    })),
    starting: startingPoints(lists),
    fixed: fixedReports(answer?.modules, viewerIsAdmin(event.cookies))
  };
};
