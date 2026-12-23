import { beforeEach, describe, expect, it, vi } from 'vitest';

const apiRequest = vi.fn();
vi.mock('#lib/api-helpers.js', () => ({
  apiRequest: (...a: any[]) => apiRequest(...a)
}));

const { getTask, listTasks } = await import('#lib/server/v2/tasks.js');
const { actions } = await import('./[id]/+page.server.js');

const cookies = { get: () => 'token' } as any;

/** Post `fields` to one of the task page's actions. */
async function post(name: string, fields: Record<string, string>) {
  const body = new FormData();
  for (const [key, value] of Object.entries(fields)) body.set(key, value);
  const event = { cookies, params: { id: 'main' }, request: { formData: async () => body } };
  try {
    return await (actions as any)[name](event);
  } catch (redirected) {
    return redirected as any;
  }
}

beforeEach(() => {
  apiRequest.mockReset().mockResolvedValue({});
});

describe('adding a subtask', () => {
  it('names the task on the page as the main task, and no linked record', async () => {
    await post('addSubtask', { title: ' Call ', due_date: '', assigned_to: 'p1' });

    const [url, options] = apiRequest.mock.calls[0];
    expect(url).toBe('/tasks/');
    expect(options).toEqual({
      method: 'POST',
      body: {
        title: 'Call',
        due_date: null,
        assigned_to: ['p1'],
        status: 'New',
        priority: 'Medium',
        parent: 'main'
      }
    });
  });

  it('asks for a name before calling the API', async () => {
    const result = await post('addSubtask', { title: '  ' });

    expect(result.status).toBe(400);
    expect(apiRequest).not.toHaveBeenCalled();
  });

  it('hands back what was typed when the API refuses', async () => {
    apiRequest.mockRejectedValue(
      Object.assign(new Error('no'), { status: 400, body: { errors: { due_date: ['Bad date.'] } } })
    );

    const result = await post('addSubtask', { title: 'Call', due_date: '2026-13-01' });

    expect(result.data.subtask.values).toEqual({
      title: 'Call',
      due_date: '2026-13-01',
      assigned_to: []
    });
    expect(result.data.subtask.error).toBeTruthy();
  });
});

describe('ticking a subtask', () => {
  it('changes the subtask, not the task on the page', async () => {
    await post('toggleSubtask', { id: 'sub', done: 'true' });

    expect(apiRequest.mock.calls[0][0]).toBe('/tasks/sub/');
    expect(apiRequest.mock.calls[0][1].body).toEqual({ status: 'Completed' });
  });

  it('refuses a missing id', async () => {
    expect((await post('toggleSubtask', { done: 'true' })).status).toBe(400);
    expect(apiRequest).not.toHaveBeenCalled();
  });
});

describe('deleting a task', () => {
  it.each([
    [{}, '/tasks/main/'],
    [{ subtasks: 'keep' }, '/tasks/main/'],
    [{ subtasks: 'delete' }, '/tasks/main/?subtasks=delete']
  ])('with %o asks for %s', async (fields, url) => {
    await post('delete', fields as Record<string, string>);

    expect(apiRequest.mock.calls[0][0]).toBe(url);
  });
});

describe('reading subtasks', () => {
  it('gives the page its rows and whether the main task opens', async () => {
    apiRequest.mockResolvedValue({
      task_obj: { id: 'sub', title: 'Call', parent: { id: 'main', title: 'Launch' } },
      subtasks: [{ id: 'x', title: 'Step', status: 'Completed' }],
      can_open_parent: true
    });

    const detail = await getTask({ cookies }, 'sub');

    expect(detail.task.parent).toEqual({ id: 'main', title: 'Launch' });
    expect(detail.canOpenParent).toBe(true);
    expect(detail.subtasks[0]).toMatchObject({ id: 'x', title: 'Step', is_done: true });
  });

  it('gives a list row its progress', async () => {
    apiRequest.mockResolvedValue({
      tasks: [
        { id: 'a', title: 'Main', subtask_progress: { done: 1, total: 3 }, parent: null },
        { id: 'b', title: 'Plain', subtask_progress: null, parent: null }
      ]
    });

    const { results } = await listTasks({ cookies });

    expect(results.map((t) => t.subtasks)).toEqual([{ done: 1, total: 3 }, null]);
  });
});
