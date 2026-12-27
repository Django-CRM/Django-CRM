import { listContacts } from '#lib/server/v2/contacts.js';
import { contactListQuery } from '#lib/server/v2/list-queries.js';
import { getOrgPeopleAndTeams, resolveMe } from '#lib/server/v2/org-people.js';
import { getTags } from '#lib/server/v2/tags.js';
import { forwardCsvImport } from '#lib/server/v2/csv-import.js';
import { loadSavedViews, savedViewActions } from '#lib/server/v2/saved-views.js';
import { bulkActions } from '#lib/server/v2/bulk.js';
import { listView, roomyPage } from '#lib/server/v2/list-view.js';
import type { Actions, PageServerLoad } from './$types';

/**
 * Only filters the API actually applies are forwarded. A parameter that
 * changes the URL and nothing else teaches people the filter bar is decorative.
 *
 * `inactive=1` in the URL is kept from the fixture page, because the question
 * it asks is a good one, but it is answered by the API now (`?is_active=`)
 * rather than by discarding rows after they arrive, which was only ever right
 * on the first page.
 *
 * The pickers are fetched here rather than inside `listContacts` for the same
 * reason as `tickets.js`: a picker fetch folded into the list read would cost
 * a redundant request on every caller that reads contacts for their totals
 * alone.
 */
export const load: PageServerLoad = async ({ cookies, url, locals }) => {
  const params = roomyPage(contactListQuery(url));
  const includeInactive = url.searchParams.get('inactive') === '1';

  const [{ results, totals }, orgPeople, tagList, savedViews] = await Promise.all([
    listContacts({ cookies }, params),
    getOrgPeopleAndTeams(cookies),
    // A failed tag fetch should cost the Tag dropdown in the filter bar, not
    // the whole list. Follows the tickets.js pattern; see the note there.
    getTags({ cookies }).catch(() => ({ tags: [] })),
    loadSavedViews({ cookies, url }, 'contacts')
  ]);

  return {
    contacts: results,
    view: listView({ cookies, url }, 'contacts', ['cards', 'table']),
    totals,
    includeInactive,
    search: params.get('search') ?? '',
    people: orgPeople.people,
    teams: orgPeople.teams,
    tags: tagList.tags ?? [],
    savedViews,
    meId: resolveMe(orgPeople.people, locals.user?.email)
  };
};

/** The CSV import drawer's two steps, and the saved-views menu. */
export const actions = {
  ...savedViewActions('contacts'),
  ...bulkActions('/contacts'),
  importPreview: (event) => forwardCsvImport(event, '/contacts/import/preview/', 'importPreview'),
  importCommit: (event) => forwardCsvImport(event, '/contacts/import/commit/', 'importCommit')
} satisfies Actions;
