import { error, fail, redirect } from '@sveltejs/kit';
import { apiStatus } from '#lib/api-errors.js';
import {
  getDashboard,
  listCustomReports,
  listDashboards,
  readDashboardForm,
  sentence,
  updateDashboard
} from '#lib/server/v2/custom-reports.js';
import type { Actions, PageServerLoad } from './$types';

const NOT_YOURS = 'Only the person who made this dashboard can change it.';

export const load: PageServerLoad = async (event) => {
  const [dashboard, reports, { report_limit }] = await Promise.all([
    getDashboard(event, event.params.id),
    listCustomReports(event),
    listDashboards(event)
  ]);
  if (!dashboard.is_mine) error(403, NOT_YOURS);
  return { dashboard, reports, most: report_limit };
};

export const actions: Actions = {
  save: async (event) => {
    const values = readDashboardForm(await event.request.formData());
    try {
      await updateDashboard(event, event.params.id, values);
    } catch (err) {
      const status = apiStatus(err);
      if (status === 403) return fail(403, { values, error: NOT_YOURS });
      if (status !== 400) throw err;
      return fail(400, { values, error: sentence(err, 'Could not save this dashboard.') });
    }
    redirect(303, `/reports/dashboards/${event.params.id}`);
  }
};
