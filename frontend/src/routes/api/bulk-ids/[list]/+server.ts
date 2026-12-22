import { apiRequest } from '#lib/api-helpers.js';
import type { components } from '#lib/api-schema.js';
import { listPipelines } from '#lib/server/v2/deals.js';
import { readableError } from '#lib/server/v2/form-errors.js';
import {
  accountListQuery,
  contactListQuery,
  dealListQuery,
  leadListQuery,
  taskListQuery
} from '#lib/server/v2/list-queries.js';
import type { RequestEvent, RequestHandler } from './$types';

/** The query, with what the page leaves out of its rows said outright. */
function narrowed(params: URLSearchParams, name: string, values: string[]) {
  for (const value of values) params.append(name, value);
  return params;
}

/** A list page: its API module, and the query its own URL stands for. */
type List = {
  base: '/leads' | '/accounts' | '/contacts' | '/opportunities' | '/tasks';
  query: (event: RequestEvent) => URLSearchParams | Promise<URLSearchParams>;
};
const LISTS = new Map<string, List>([
  // These two pages read one half of what the API lists: open, and active.
  ['leads', { base: '/leads', query: ({ url }) => narrowed(leadListQuery(url), 'open', ['true']) }],
  [
    'accounts',
    {
      base: '/accounts',
      query: ({ url }) => narrowed(accountListQuery(url), 'is_active', ['true'])
    }
  ],
  ['contacts', { base: '/contacts', query: ({ url }) => contactListQuery(url) }],
  [
    'deals',
    {
      base: '/opportunities',
      query: async ({ url, cookies }) => dealListQuery(url, await listPipelines(cookies)).params
    }
  ],
  [
    'tasks',
    {
      base: '/tasks',
      query: ({ url }) => {
        const params = taskListQuery(url);
        const openOnly = !params.has('status') && url.searchParams.get('all') !== '1';
        return openOnly ? narrowed(params, 'status', ['New', 'In Progress']) : params;
      }
    }
  ]
]);

/**
 * "Select all" on a list page: the ids of every record its filters match. The
 * page is in the browser and the access token is an httpOnly cookie, so the
 * question is proxied through here.
 */
export const GET: RequestHandler = async (event) => {
  const list = LISTS.get(event.params.list);
  if (!list) return Response.json({ error: 'No such list.' }, { status: 404 });
  try {
    const params = await list.query(event);
    params.delete('limit');
    const matching: components['schemas']['BulkMatchingIds'] = await apiRequest(
      `${list.base}/bulk/ids/?${params}`,
      {},
      { cookies: event.cookies }
    );
    return Response.json(matching);
  } catch (err) {
    return Response.json(
      { error: readableError(err, 'Could not select them all. Try again.') },
      { status: 400 }
    );
  }
};
