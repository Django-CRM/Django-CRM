import { listCustomReports, reportOptions } from '#lib/server/v2/custom-reports.js';
import { describeReport, fixedReports, startingPoints } from '#lib/v2/custom-reports.js';
import { getModules } from '#lib/server/v2/modules.js';
import { viewerIsAdmin } from '#lib/server/v2/organization.js';
import type { PageServerLoad } from './$types';

export const load: PageServerLoad = async (event) => {
  const [reports, lists, answer] = await Promise.all([
    listCustomReports(event),
    reportOptions(event),
    getModules(event)
  ]);
  return {
    reports: reports.map((report) => {
      const list = lists.find((l) => l.module === report.module);
      return { ...report, about: list ? describeReport(report, list) : report.module };
    }),
    starting: startingPoints(lists),
    fixed: fixedReports(answer?.modules, viewerIsAdmin(event.cookies))
  };
};
