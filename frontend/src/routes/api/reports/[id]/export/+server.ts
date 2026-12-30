/** A saved report's figures as CSV, streamed with the caller's token (`forwardCsvExport`). */
import { forwardCsvExport } from '#lib/server/v2/csv-export.js';
import { UUID } from '#lib/v2/custom-objects.js';
import type { RequestHandler } from './$types';

export const GET: RequestHandler = async (event) => {
  const { id } = event.params;
  if (!UUID.test(id)) return new Response('Not found', { status: 404 });
  return forwardCsvExport(event, `/reports/${id}/export/`, new URLSearchParams());
};
