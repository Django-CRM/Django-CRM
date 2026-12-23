import { getForecast } from '#lib/server/v2/forecast.js';
import type { PageServerLoad } from './$types';

export const load: PageServerLoad = async ({ cookies, url }) => ({
  forecast: await getForecast({ cookies, url })
});
