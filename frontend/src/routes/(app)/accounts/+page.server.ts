import { listAccounts } from '#lib/server/v2/accounts.js';
import { accountListQuery } from '#lib/server/v2/list-queries.js';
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
 * `city` and `industry` used to be forwarded straight off the URL, unvalidated
 * as anything the API happened to read; they now go through `readFilters`
 * like every other v2 list, so a hand-typed param never becomes a variable
 * this layer carries and an `industry` value outside the option list gets
 * dropped rather than returning a silent empty page.
 *
 * The pickers are fetched here rather than inside `listAccounts` for the same
 * reason as `leads.js`: folding them into the list read would cost every
 * other caller of that function a request it never renders.
 */
export const load: PageServerLoad = async ({ cookies, url, locals }) => {
  const params = roomyPage(accountListQuery(url));

  const [{ results, totals }, orgPeople, tagList, savedViews] = await Promise.all([
    listAccounts({ cookies }, params),
    getOrgPeopleAndTeams(cookies),
    // A failed tag fetch should cost the Tag dropdown in the filter bar, not
    // the whole list. Same pattern as leads.js and pipeline's deals.js.
    getTags({ cookies }).catch(() => ({ tags: [] })),
    loadSavedViews({ cookies, url }, 'accounts')
  ]);

  return {
    accounts: results,
    view: listView({ cookies, url }, 'accounts', ['cards', 'table']),
    totals,
    people: orgPeople.people,
    teams: orgPeople.teams,
    tags: tagList.tags ?? [],
    savedViews,
    meId: resolveMe(orgPeople.people, locals.user?.email)
  };
};

/** The saved-views menu's save, rename and delete, and the bulk bar's two. */
export const actions = {
  ...savedViewActions('accounts'),
  importPreview: (event) => forwardCsvImport(event, '/accounts/import/preview/', 'importPreview'),
  importCommit: (event) => forwardCsvImport(event, '/accounts/import/commit/', 'importCommit'),
  ...bulkActions('/accounts')
} satisfies Actions;
