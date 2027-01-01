import { apiRequest } from '#lib/api-helpers.js';
import type { components } from '#lib/api-schema.js';
import type { RequestHandler } from './$types';

type Schemas = components['schemas'];

const path = (id: string) => `/cases/${encodeURIComponent(id)}/viewers/` as const;

/**
 * "I have this ticket open", sent every few seconds by `TicketViewers`, which
 * answers with who else does. A failure answers nobody: it is a hint beside the
 * ticket, and the page must go on working.
 */
export const POST: RequestHandler = async ({ params, request, cookies }) => {
  const said: unknown = await request.json().catch(() => null);
  const body: Schemas['CaseViewingRequest'] = {
    replying: (said as { replying?: unknown } | null)?.replying === true
  };
  try {
    const data: Schemas['CaseViewersResponse'] = await apiRequest(
      path(params.id),
      { method: 'POST', body, quietErrors: true },
      { cookies }
    );
    return Response.json({ viewers: data.viewers ?? [] });
  } catch {
    return Response.json({ viewers: [] });
  }
};

export const DELETE: RequestHandler = async ({ params, cookies }) => {
  await apiRequest(path(params.id), { method: 'DELETE', quietErrors: true }, { cookies }).catch(
    () => null
  );
  return new Response(null, { status: 204 });
};
