import { fail } from '@sveltejs/kit';
import { listTickets, bulkUpdateTickets, bulkDeleteTickets } from '#lib/server/v2/tickets.js';
import { ticketListQuery } from '#lib/server/v2/list-queries.js';
import { getOrgPeopleAndTeams, resolveMe } from '#lib/server/v2/org-people.js';
import { getTags } from '#lib/server/v2/tags.js';
import { summarizeBulk } from '#lib/server/v2/bulk.js';
import { parseBulkForm } from '#lib/server/v2/bulk-form.js';
import { readableError } from '#lib/server/v2/form-errors.js';
import { forwardCsvImport } from '#lib/server/v2/csv-import.js';
import { loadSavedViews, savedViewActions } from '#lib/server/v2/saved-views.js';
import { listView, roomyPage } from '#lib/server/v2/list-view.js';
import type { Actions, PageServerLoad } from './$types';

/**
 * Only filters the API actually applies are forwarded. A parameter that
 * changes the URL and nothing else teaches people the filter bar is decorative.
 *
 * The queue defaults to open tickets. `status` is repeatable and the API
 * switches to `status__in` when more than one arrives, so "open" is three
 * values rather than a fourth definition of the word.
 *
 * The pickers are fetched here rather than inside `listTickets` because
 * `getSettingsHub` calls read functions for their totals alone, and a picker
 * fetch folded into one costs a redundant request on every hub load.
 */
export const load: PageServerLoad = async ({ cookies, url, locals }) => {
  const params = roomyPage(ticketListQuery(url));
  const status = url.searchParams.get('status') ?? '';
  const showAll = url.searchParams.get('all') === '1';

  const [{ results, totals }, orgPeople, tagList, savedViews] = await Promise.all([
    listTickets({ cookies }, params),
    getOrgPeopleAndTeams(cookies),
    // getTags has no fallback of its own: on /settings/tags a failed fetch is
    // meant to surface as an error. Here the tag list is just one picker in
    // the filter bar, so the degradation belongs to this caller, not to the
    // shared function. Losing the picker should cost the Tag dropdown, not
    // the whole queue.
    getTags({ cookies }).catch(() => ({ tags: [] })),
    loadSavedViews({ cookies, url }, 'cases')
  ]);

  return {
    tickets: results,
    view: listView({ cookies, url }, 'tickets', ['preview', 'table']),
    totals,
    showAll,
    status,
    search: params.get('search') ?? '',
    priority: params.get('priority') ?? '',
    people: orgPeople.people,
    tags: tagList.tags ?? [],
    savedViews,
    meId: resolveMe(orgPeople.people, locals.user?.email)
  };
};

export const actions = {
  ...savedViewActions('cases'),
  // A batch the API refuses outright (over 200 tickets, an invalid value)
  // comes back as its sentence for the bulk bar's banner, not an error page.
  bulkUpdate: async ({ request, cookies }) => {
    const { ids, fields } = parseBulkForm(await request.formData());
    if (ids.length === 0) return fail(400, { message: 'Select at least one ticket.' });
    try {
      const res = await bulkUpdateTickets({ cookies }, ids, fields);
      return { ok: true, kind: 'update' as const, summary: summarizeBulk(res.results) };
    } catch (err) {
      return fail(400, { message: readableError(err, 'Could not update these tickets.') });
    }
  },
  bulkDelete: async ({ request, cookies }) => {
    const ids = (await request.formData()).getAll('ids').map(String);
    if (ids.length === 0) return fail(400, { message: 'Select at least one ticket.' });
    try {
      const res = await bulkDeleteTickets({ cookies }, ids);
      return { ok: true, kind: 'delete' as const, summary: summarizeBulk(res.results) };
    } catch (err) {
      return fail(400, { message: readableError(err, 'Could not delete these tickets.') });
    }
  },
  // The CSV import drawer's two steps; see `forwardCsvImport`.
  importPreview: (event) => forwardCsvImport(event, '/cases/import/preview/', 'importPreview'),
  importCommit: (event) => forwardCsvImport(event, '/cases/import/commit/', 'importCommit')
} satisfies Actions;
