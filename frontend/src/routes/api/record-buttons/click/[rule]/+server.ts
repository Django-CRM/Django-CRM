import { clickButton } from '#lib/server/v2/automation.js';
import type { RequestHandler } from './$types';

/** Clicks one button. `error` is what to tell the person, null when it is done. */
export const POST: RequestHandler = async ({ params, request, cookies }) => {
  const body: unknown = await request.json().catch(() => null);
  const { record, answer } = (body ?? {}) as { record?: unknown; answer?: unknown };
  if (typeof record !== 'string' || typeof answer !== 'string') {
    return Response.json({ error: 'Could not run this. Try again.' }, { status: 400 });
  }
  return Response.json({ error: await clickButton({ cookies }, params.rule, record, answer) });
};
