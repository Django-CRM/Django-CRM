import { fail, redirect } from '@sveltejs/kit';
import {
  addTaskNote,
  createTask,
  deleteTask,
  getTask,
  setTaskDone,
  updateTask
} from '#lib/server/v2/tasks.js';
import { readableError } from '#lib/server/v2/form-errors.js';
import { loadRelated, relatedActions } from '#lib/server/v2/related-records.js';
import { isOrgAdmin } from '#lib/admin.js';
import { apiStatus } from '#lib/api-errors.js';
import type { Actions, PageServerLoad } from './$types';

/**
 * One task.
 *
 * The mock never had this page, the list was the whole module, but the
 * contact page has been rendering a Tasks rail with nowhere to click since
 * contacts were wired, and a comment thread has nowhere else to live.
 */
export const load: PageServerLoad = async ({ cookies, locals, params }) => {
  const [detail, related] = await Promise.all([
    getTask({ cookies }, params.id),
    loadRelated({ cookies }, 'task', params.id)
  ]);
  return {
    ...detail,
    related,
    // Decides what renders, never what is allowed. The API refuses a delete
    // from an assignee with a 403 whatever this says.
    canDelete: isOrgAdmin(locals.profile)
  };
};

export const actions: Actions = {
  ...relatedActions('task'),
  /** Tick it off, or reopen it. Same one-field PATCH as the list row. */
  toggle: async ({ cookies, params, request }) => {
    const form = await request.formData();
    const done = form.get('done')?.toString() === 'true';
    try {
      await setTaskDone({ cookies }, params.id, done);
    } catch (err) {
      return fail(400, { error: readableError(err, 'Could not change the status.') });
    }
    return { done };
  },

  /**
   * Add a subtask. The API gives it this task's linked record, and refuses one
   * under a task that is itself a subtask.
   */
  addSubtask: async ({ cookies, params, request }) => {
    const form = await request.formData();
    const values = {
      title: form.get('title')?.toString().trim() ?? '',
      due_date: form.get('due_date')?.toString() || null,
      assigned_to: [form.get('assigned_to')?.toString() ?? ''].filter(Boolean)
    };
    const refuse = (error: string) => fail(400, { subtask: { error, values } });
    if (!values.title) return refuse('Give the subtask a name.');
    try {
      await createTask(
        { cookies },
        { ...values, status: 'New', priority: 'Medium', parent: params.id }
      );
    } catch (err) {
      return refuse(readableError(err, 'Could not add that subtask.'));
    }
    return { subtaskAdded: true };
  },

  /** Tick a subtask off from its main task's page. */
  toggleSubtask: async ({ cookies, request }) => {
    const form = await request.formData();
    const id = form.get('id')?.toString();
    if (!id) return fail(400, { error: 'Which subtask?' });
    const done = form.get('done')?.toString() === 'true';
    try {
      await setTaskDone({ cookies }, id, done);
    } catch (err) {
      return fail(400, { error: readableError(err, 'Could not change the status.') });
    }
    return { done };
  },

  /**
   * Comment on the task, with an optional file. Anyone who may open the task may
   * add one. The DRF view enforces the same `assert_task_access` gate.
   *
   * A task accepts a file on its own: `TaskDetailView.post` saves the attachment
   * in a block separate from the comment, so this refuses only the empty case,
   * nothing typed and nothing picked. Not `updateTask`: comments and files go to
   * the same URL by POST (see `addTaskNote`); routing them through the PATCH body
   * would make them task fields.
   */
  comment: async ({ cookies, params, request }) => {
    const form = await request.formData();
    const body = form.get('comment')?.toString().trim() ?? '';

    const picked = form.get('attachment');
    const file =
      picked && typeof picked === 'object' && 'size' in picked && picked.size > 0 ? picked : null;

    if (!body && !file) {
      return fail(400, { error: 'Write a comment or attach a file first.' });
    }

    try {
      await addTaskNote({ cookies }, params.id, body, file);
    } catch (err) {
      return fail(400, { error: readableError(err, 'Could not post that comment.') });
    }
    return { commented: true };
  },

  /**
   * Hand the task to someone else.
   *
   * `assigned_to` is many-to-many and the API clears it whenever the key is
   * present, so this sends the whole list. A single-select posting one id
   * would drop every co-assignee, which is a data loss that only shows up
   * against real records. The seeded org has tasks with two.
   */
  assign: async ({ cookies, params, request }) => {
    const form = await request.formData();
    const ids = form
      .getAll('assigned_to')
      .map((value) => value.toString())
      .filter(Boolean);
    try {
      await updateTask({ cookies }, params.id, { assigned_to: ids });
    } catch (err) {
      return fail(400, { error: readableError(err, 'Could not reassign this task.') });
    }
    return { assigned: true };
  },

  /**
   * Destroy it.
   *
   * Admins and the creator. An assignee gets a 403 from the API and sees it
   * here rather than a button that quietly does nothing.
   */
  delete: async ({ cookies, params, request }) => {
    const form = await request.formData();
    try {
      await deleteTask({ cookies }, params.id, form.get('subtasks')?.toString() === 'delete');
    } catch (err) {
      return fail(apiStatus(err) === 403 ? 403 : 400, {
        error:
          apiStatus(err) === 403
            ? 'Only an admin or whoever created this task can delete it.'
            : readableError(err, 'Could not delete this task.')
      });
    }
    redirect(303, '/tasks');
  }
};
