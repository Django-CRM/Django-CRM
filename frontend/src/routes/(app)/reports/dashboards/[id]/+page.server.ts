import {
  dashboardFigures,
  deleteDashboard,
  getDashboard,
  reportOptions,
  tryDelete
} from '#lib/server/v2/custom-reports.js';
import { describeReport } from '#lib/v2/custom-reports.js';
import type { Actions, PageServerLoad } from './$types';

export const load: PageServerLoad = async (event) => {
  const [dashboard, lists] = await Promise.all([
    getDashboard(event, event.params.id),
    reportOptions(event)
  ]);
  const figures = await dashboardFigures(event, dashboard.reports);
  return {
    dashboard,
    boxes: dashboard.reports.map((report, i) => {
      const list = lists.find((l) => l.module === report.module);
      return { report, about: list ? describeReport(report, list) : '', ...figures[i] };
    })
  };
};

export const actions: Actions = {
  delete: (event) =>
    tryDelete(() => deleteDashboard(event, event.params.id), 'Could not delete this dashboard.')
};
