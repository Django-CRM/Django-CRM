import { fail } from '@sveltejs/kit';
import { apiStatus } from '#lib/api-errors.js';
import { readableError } from '#lib/server/v2/form-errors.js';
import {
  clearAdSpend,
  getOutcomes,
  importAdSpend,
  responseDays,
  RESPONSE_DAYS
} from '#lib/server/v2/leads.js';
import { viewerIsAdmin } from '#lib/server/v2/organization.js';
import type { Actions, PageServerLoad } from './$types';

/**
 * Won, lost and time to win per person. The API narrows the rows: an admin
 * gets every active member and a totals row, anyone else only themselves.
 * `isAdmin` only words the page.
 */
export const load: PageServerLoad = async ({ cookies, url }) => {
  const days = responseDays(url.searchParams.get('days'));
  const { since, measured_since, rows, totals, campaigns, currency } = await getOutcomes(
    { cookies },
    days
  );
  return {
    days,
    periods: RESPONSE_DAYS,
    since,
    measured_since,
    rows,
    totals,
    campaigns,
    currency,
    isAdmin: viewerIsAdmin(cookies)
  };
};

function refused(err: unknown, fallback: string) {
  const status = apiStatus(err);
  const code = status !== undefined && status >= 400 && status < 500 ? status : 400;
  return fail(code, { spendError: readableError(err, fallback) });
}

export const actions: Actions = {
  spend: async ({ cookies, request }) => {
    const file = (await request.formData()).get('file');
    if (!(file instanceof File) || !file.size) {
      return fail(400, { spendError: 'Choose a .csv or .xlsx file.' });
    }
    try {
      return { spendLoaded: await importAdSpend({ cookies }, file) };
    } catch (err) {
      return refused(err, 'Could not read that file.');
    }
  },
  clearSpend: async ({ cookies }) => {
    try {
      await clearAdSpend({ cookies });
    } catch (err) {
      return refused(err, 'Could not remove the ad spend.');
    }
    return { spendCleared: true };
  }
};
