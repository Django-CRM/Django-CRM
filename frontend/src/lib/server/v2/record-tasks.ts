/**
 * The open tasks on one record: what is planned next, read and written from the
 * record's own page. The API decides who may see, add or finish one.
 */
import { fail, type Action, type Cookies } from '@sveltejs/kit';
import { createTask, listTasks, setTaskDone } from '#lib/server/v2/tasks.js';
import { myProfileId } from '#lib/server/v2/leads.js';
import { readableError } from '#lib/server/v2/form-errors.js';
import { apiStatus } from '#lib/api-errors.js';

/** The task field that names each kind of record. */
export type TaskParent = 'lead' | 'opportunity' | 'account';

/** Soonest first, undated last. Null when they could not be read, which is not "none". */
export async function loadRecordTasks(event: { cookies: Cookies }, parent: TaskParent, id: string) {
  const params = new URLSearchParams({ [parent]: id, limit: '20' });
  params.append('status', 'New');
  params.append('status', 'In Progress');
  try {
    const { results } = await listTasks(event, params);
    return results
      .map(({ id, title, due_date, assigned_names }) => ({ id, title, due_date, assigned_names }))
      .sort((a, b) => (a.due_date ?? '9999').localeCompare(b.due_date ?? '9999'));
  } catch {
    return null;
  }
}

function refused(err: unknown, sentence: string) {
  const status = apiStatus(err);
  const code = status !== undefined && status >= 400 && status < 500 ? status : 400;
  return fail(code, {
    steps: {
      error: status === 403 ? 'That task is not yours to change.' : readableError(err, sentence)
    }
  });
}

export function taskActions(parent: TaskParent): { addTask: Action; finishTask: Action } {
  return {
    addTask: async (event) => {
      const form = await event.request.formData();
      const title = form.get('title')?.toString().trim() ?? '';
      if (!title) return fail(400, { steps: { error: 'Say what the next step is.' } });
      // Theirs, so it reaches their own Today; unassigned if that cannot be read.
      const me = await myProfileId(event.cookies);
      try {
        await createTask(event, {
          title,
          status: 'New',
          priority: 'Medium',
          due_date: form.get('due_date')?.toString() || null,
          [parent]: event.params.id,
          assigned_to: me ? [me] : []
        });
      } catch (err) {
        return refused(err, 'Could not add that step.');
      }
      return { steps: { added: true } };
    },
    finishTask: async (event) => {
      const id = (await event.request.formData()).get('task')?.toString();
      if (!id) return fail(400, { steps: { error: 'Which task?' } });
      try {
        await setTaskDone(event, id, true);
      } catch (err) {
        return refused(err, 'That did not save. Try again.');
      }
      return { steps: { finished: true } };
    }
  };
}
