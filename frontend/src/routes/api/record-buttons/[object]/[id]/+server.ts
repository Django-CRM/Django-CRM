import { recordButtons } from '#lib/server/v2/automation.js';
import type { RequestHandler } from './$types';

/** The buttons of the record a page shows, asked for by `RecordButtons`. */
export const GET: RequestHandler = async ({ params, cookies }) =>
  Response.json({ buttons: await recordButtons({ cookies }, params.object, params.id) });
