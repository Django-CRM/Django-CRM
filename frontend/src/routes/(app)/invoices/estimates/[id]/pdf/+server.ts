import { error } from '@sveltejs/kit';
import * as env from '$app/env/public';
import { moduleOffDetail } from '#lib/server/v2/modules.js';
import type { RequestHandler } from './$types';

/**
 * Stream an estimate PDF from the API, as `invoices/[id]/pdf` does for an
 * invoice and for the same reason: the token is in a cookie the API never sees.
 */
export const GET: RequestHandler = async ({ params, cookies, fetch }) => {
  const token = cookies.get('jwt_access');
  if (!token) error(401, 'Not signed in.');

  const upstream = await fetch(
    `${env.PUBLIC_DJANGO_API_URL}/api/invoices/estimates/${encodeURIComponent(params.id)}/pdf/`,
    { headers: { Authorization: `Bearer ${token}` } }
  );
  if (!upstream.ok) {
    const moduleOff = await moduleOffDetail(upstream);
    if (moduleOff) return new Response(moduleOff, { status: 404 });
    if (upstream.status === 403 || upstream.status === 404) {
      error(404, 'That estimate does not exist, or you do not have access to it.');
    }
    error(502, 'Could not generate the PDF.');
  }

  return new Response(await upstream.arrayBuffer(), {
    headers: {
      'Content-Type': 'application/pdf',
      'Content-Disposition':
        upstream.headers.get('content-disposition') ?? 'inline; filename="estimate.pdf"'
    }
  });
};
