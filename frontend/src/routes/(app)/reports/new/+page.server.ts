import { fail, redirect } from '@sveltejs/kit';
import { apiStatus } from '#lib/api-errors.js';
import {
  createCustomReport,
  loadBuilder,
  pickList,
  readBuilder,
  readSaveForm,
  reportOptions,
  sentence
} from '#lib/server/v2/custom-reports.js';
import type { Actions, PageServerLoad } from './$types';

export const load: PageServerLoad = async (event) => {
  const lists = await reportOptions(event);
  return await loadBuilder(event, lists, pickList(lists, event.url.searchParams.get('list')));
};

export const actions: Actions = {
  save: async (event) => {
    const values = readSaveForm(await event.request.formData());
    if (!values.name) return fail(400, { values, error: 'Give the report a name.' });
    const params = event.url.searchParams;
    const list = pickList(await reportOptions(event), params.get('list'));
    const { def, filters } = readBuilder(params, list);
    let id;
    try {
      ({ id } = await createCustomReport(event, { ...values, ...def, filters }));
    } catch (err) {
      if (apiStatus(err) !== 400) throw err;
      return fail(400, { values, error: sentence(err, 'Could not save this report.') });
    }
    redirect(303, `/reports/${id}`);
  }
};
