import { fail } from '@sveltejs/kit';
import { listTasks, setTaskDone, TASK_STATUSES } from '#lib/server/v2/tasks.js';
import { taskListQuery } from '#lib/server/v2/list-queries.js';
import { getOrgPeopleAndTeams, resolveMe } from '#lib/server/v2/org-people.js';
import { getTags } from '#lib/server/v2/tags.js';
import { isOrgAdmin } from '#lib/admin.js';
import { apiStatus } from '#lib/api-errors.js';
import { readableError } from '#lib/server/v2/form-errors.js';
import { bulkActions } from '#lib/server/v2/bulk.js';
import { listView, roomyPage } from '#lib/server/v2/list-view.js';
import type { Actions, PageServerLoad } from './$types';

/**
 * The task queue.
 *
 * `open` is the default view because a task list is a to-do list: the finished
 * ones are history, and history belongs behind a filter rather than at the top
 * of the thing you work from. `?all=1` shows everything, which is the URL the
 * "Show completed" control points at.
 */
export const load: PageServerLoad = async (event) => {
  const { url, locals } = event;
  const showAll = url.searchParams.get('all') === '1';

  const params = roomyPage(taskListQuery(url));
  // An explicit `?status=` asks for something other than the to-do list.
  const explicitStatus = params.has('status');
  // Asked for, not filtered out afterwards: finished tasks would use up the page
  // and leave open ones unshown. The totals still count both.
  if (!showAll && !explicitStatus) {
    for (const status of TASK_STATUSES) {
      if (status !== 'Completed') params.append('status', status);
    }
  }

  const [{ results, totals, owners }, orgPeople, tagList] = await Promise.all([
    listTasks(event, params),
    getOrgPeopleAndTeams(event.cookies),
    // Only the bulk bar's tag pickers; losing them should not cost the list.
    getTags(event).catch(() => ({ tags: [] }))
  ]);

  return {
    tasks: results,
    totals,
    owners,
    view: listView(event, 'tasks', ['planner', 'table']),
    showAll,
    people: orgPeople.people,
    teams: orgPeople.teams,
    tags: tagList.tags ?? [],
    meId: resolveMe(orgPeople.people, locals.user?.email),
    canDelete: isOrgAdmin(locals.profile)
  };
};

export const actions = {
  ...bulkActions('/tasks'),
  /**
   * Tick a row off, or put it back.
   *
   * The mock did this in local state with a note saying it must never look
   * saved without being saved. This is that PATCH: the row reverts on failure
   * because the page reloads from the API either way.
   */
  toggle: async (event) => {
    const form = await event.request.formData();
    const id = form.get('id')?.toString();
    const done = form.get('done')?.toString() === 'true';
    if (!id) return fail(400, { error: 'Which task?' });

    try {
      await setTaskDone(event, id, done);
    } catch (err) {
      // 403 is the interesting one: the list can show a task you may read
      // through a shared parent but not edit.
      return fail(apiStatus(err) === 403 ? 403 : 400, {
        error:
          apiStatus(err) === 403
            ? 'That task is not yours to change.'
            : readableError(err, 'That did not save. Try again.')
      });
    }
    return { done };
  }
} satisfies Actions;
