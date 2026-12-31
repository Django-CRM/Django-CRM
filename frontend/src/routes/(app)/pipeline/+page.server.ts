import { fail } from '@sveltejs/kit';
import {
  listBoard,
  listDeals,
  listPipelines,
  moveDeal,
  BOARD_FIELDS,
  BOARD_PRESETS
} from '#lib/server/v2/deals.js';
import { readableError } from '#lib/server/v2/form-errors.js';
import { apiStatus } from '#lib/api-errors.js';
import { cardSteps } from '#lib/v2/deal-steps.js';
import { dealListQuery } from '#lib/server/v2/list-queries.js';
import { getOrgPeopleAndTeams, resolveMe } from '#lib/server/v2/org-people.js';
import { getTags } from '#lib/server/v2/tags.js';
import { forwardCsvImport } from '#lib/server/v2/csv-import.js';
import { loadSavedViews, savedViewActions } from '#lib/server/v2/saved-views.js';
import { getLeadSources } from '#lib/server/v2/lead-sources.js';
import { bulkActions } from '#lib/server/v2/bulk.js';
import { listView, roomyPage } from '#lib/server/v2/list-view.js';
import type { Actions, PageServerLoad } from './$types';

/**
 * The list and the board are two different queries, not two renderings of one
 * result: the table is paginated and the board is grouped and capped per
 * column. Only the one being shown is fetched.
 *
 * `view` is read and forwarded untouched. It is the board/list layout toggle,
 * not a filter, and must survive every preset and chip link the same way it
 * did before this page grew a filter bar.
 *
 * `open` and `rotten` are preset-only params, the same shape as `all` on
 * /tickets and /tasks: `?open=true` narrows to the working pipeline and
 * `?rotten=true` to the stalled subset (`opportunity_views.py:183,186`), and
 * neither is one of the descriptor's `fields`, only its `presets`, so
 * `readFilters` does not carry them and this load reads them off the URL
 * itself. Neither is offered as a board preset (see BOARD_PRESETS below),
 * though the kanban endpoint reads both: `dealListQuery` sets `open=true` for
 * the board itself.
 *
 * `BOARD_FIELDS` and `BOARD_PRESETS` say what the board offers, and
 * live in `deals.js` rather than here. A `+page.server.ts` may export only a
 * fixed set of names, and SvelteKit answers 500 for the whole route on any
 * other one.
 */
export const load: PageServerLoad = async (event) => {
  const { cookies, url, locals } = event;

  const [orgPeople, tagList, pipelines, savedViews, sources] = await Promise.all([
    getOrgPeopleAndTeams(cookies),
    // A failed tag fetch should cost the Tag dropdown in the filter bar, not
    // the whole pipeline. Same pattern as tickets.js and leads.js.
    getTags({ cookies }).catch(() => ({ tags: [] })),
    listPipelines(cookies),
    loadSavedViews({ cookies, url }, 'opportunities'),
    getLeadSources({ cookies })
  ]);

  // `?pipeline=` picks one pipeline, on both views. Only an id the org
  // actually has is forwarded; anything else is dropped rather than sent,
  // the same rule `readFilters` applies to every other param. The board
  // always shows one pipeline, the default when none is picked; the list
  // shows every pipeline unless one is. Built by `dealListQuery`, which the
  // CSV export proxy calls too, so the file holds what this page shows.
  const { params, boardMode, picked, boardPipeline } = dealListQuery(url, pipelines);
  const view = boardMode ? 'board' : listView(event, 'pipeline', ['stages', 'table']);

  const shared = {
    pipelines,
    pipelineId: boardMode ? (boardPipeline?.id ?? null) : (picked?.id ?? null),
    people: orgPeople.people,
    teams: orgPeople.teams,
    tags: tagList.tags ?? [],
    // Only the org's own list: an older API's deal values are not its keys,
    // so the filter is left out there rather than offering ones that match nothing.
    sources: sources.live ? sources.sources : [],
    savedViews,
    meId: resolveMe(orgPeople.people, locals.user?.email),
    // Handed to the page even in list mode, so the List<->Board toggle can
    // build a board-safe link without a `.svelte` file importing anything
    // from this `.server.js` module (SvelteKit forbids that, the same
    // protection as `#lib/server/`); the toggle just needs to know which of
    // the CURRENT params survive the switch.
    boardFields: BOARD_FIELDS
  };

  if (boardMode) {
    // The board renders open stages only: `listBoard` drops every won and
    // lost column (`deals.js`). So the honest total beside it counts open
    // deals too, in the same pipeline. Without this, the default preset's
    // header would add up won and lost deals that no lane on screen displays,
    // which is the same number-disagrees-with-rows defect BOARD_FIELDS exists
    // to prevent, just arriving by a different route. `dealListQuery` has
    // already set `open=true` for the board.
    const { lanes } = await listBoard(event, params);
    // Same param set the board itself just ran (see BOARD_FIELDS above), not
    // the full FILTER_FIELDS set: a header total narrowed by a filter the
    // board ignored would disagree with the cards under it, the exact
    // mismatch this restriction exists to remove.
    const { totals } = await listDeals(event, new URLSearchParams(params));
    return {
      view,
      lanes,
      totals,
      deals: [],
      onlyFields: BOARD_FIELDS,
      onlyPresets: BOARD_PRESETS,
      ...shared
    };
  }

  const { results, totals } = await listDeals(event, roomyPage(params));
  return {
    view,
    deals: results,
    totals,
    lanes: [],
    onlyFields: undefined,
    onlyPresets: undefined,
    ...shared
  };
};

export const actions = {
  ...savedViewActions('opportunities'),
  importPreview: (event) =>
    forwardCsvImport(event, '/opportunities/import/preview/', 'importPreview'),
  importCommit: (event) => forwardCsvImport(event, '/opportunities/import/commit/', 'importCommit'),
  ...bulkActions('/opportunities'),
  /**
   * Move a card to another lane, or to a position inside one.
   *
   * The board reorders optimistically and calls this without waiting, so the
   * only job here is to persist and to report a refusal in words the card can
   * show while it snaps back. A 404 stays a 404: the move endpoint answers a
   * deal the caller neither created nor is assigned to exactly as a missing
   * one, and flattening that to 400 would read as bad input.
   */
  move: async ({ request, cookies }) => {
    const form = await request.formData();
    const id = String(form.get('id') || '');
    const columnId = String(form.get('column_id') || '');
    const aboveId = String(form.get('above_id') || '');
    const belowId = String(form.get('below_id') || '');
    if (!id || !columnId) return fail(400, { error: 'Missing card or column.' });
    try {
      const moved = await moveDeal({ cookies }, id, { columnId, aboveId, belowId });
      // The card's steps are those of the stage it landed in.
      return { success: true, steps: cardSteps(moved.opportunity) };
    } catch (err) {
      const status = apiStatus(err) === 404 ? 404 : 400;
      return fail(status, { error: readableError(err, 'Could not move the deal.') });
    }
  }
} satisfies Actions;
