import { recordHistory } from '#lib/server/v2/history.js';
import type { RequestHandler } from './$types';

/** A page of a record's change history, asked for by `RecordHistory`. */
export const GET: RequestHandler = async ({ params, url, cookies }) =>
  Response.json(
    await recordHistory({ cookies }, params.object, params.id, {
      field: url.searchParams.get('field') ?? '',
      offset: Number(url.searchParams.get('offset')) || 0
    })
  );
