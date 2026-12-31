import { fail, redirect } from '@sveltejs/kit';
import { apiStatus } from '#lib/api-errors.js';
import {
  createDashboard,
  listCustomReports,
  listDashboards,
  readDashboardForm,
  sentence
} from '#lib/server/v2/custom-reports.js';
import type { Actions, PageServerLoad } from './$types';

export const load: PageServerLoad = async (event) => {
  const [reports, { report_limit }] = await Promise.all([
    listCustomReports(event),
    listDashboards(event)
  ]);
  return { reports, most: report_limit };
};

export const actions: Actions = {
  save: async (event) => {
    const values = readDashboardForm(await event.request.formData());
    let id;
    try {
      ({ id } = await createDashboard(event, values));
    } catch (err) {
      if (apiStatus(err) !== 400) throw err;
      return fail(400, { values, error: sentence(err, 'Could not save this dashboard.') });
    }
    redirect(303, `/reports/dashboards/${id}`);
  }
};
