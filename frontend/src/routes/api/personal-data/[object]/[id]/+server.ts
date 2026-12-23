import { error } from '@sveltejs/kit';
import { streamDownload } from '#lib/server/v2/files.js';
import type { RequestHandler } from './$types';

const ROOTS: Record<string, string> = { contact: 'contacts', lead: 'leads' };

/** Everything held about one person, as a ZIP. The API refuses all but an admin. */
export const GET: RequestHandler = async (event) => {
  const root = Object.hasOwn(ROOTS, event.params.object) ? ROOTS[event.params.object] : null;
  if (!root) error(404, 'Not found');
  return streamDownload(event, `/${root}/${encodeURIComponent(event.params.id)}/personal-data/`);
};
