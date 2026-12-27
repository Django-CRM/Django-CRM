import { beforeEach, describe, expect, it, vi } from 'vitest';

const api = vi.hoisted(() => ({
  listTasks: vi.fn(),
  createTask: vi.fn(),
  setTaskDone: vi.fn(),
  myProfileId: vi.fn()
}));
vi.mock('#lib/server/v2/tasks.js', () => api);
vi.mock('#lib/server/v2/leads.js', () => ({ myProfileId: api.myProfileId }));

import { loadRecordTasks, taskActions } from '#lib/server/v2/record-tasks.js';

const { addTask, finishTask } = taskActions('opportunity');
const post = (action: any, values: Record<string, string>) => {
  const body = new FormData();
  for (const [key, value] of Object.entries(values)) body.set(key, value);
  return action({ request: { formData: async () => body }, cookies: {}, params: { id: 'd1' } });
};

beforeEach(() => {
  vi.resetAllMocks();
  api.myProfileId.mockResolvedValue('me');
});

describe('loadRecordTasks', () => {
  it('asks for this record’s open tasks and puts the soonest first', async () => {
    const row = (id: string, due_date: string | null) => ({
      id,
      title: id,
      due_date,
      assigned_names: []
    });
    api.listTasks.mockResolvedValue({
      results: [row('none', null), row('late', '2027-01-09'), row('soon', '2027-01-02')]
    });
    const tasks = await loadRecordTasks({ cookies: {} as any }, 'opportunity', 'd1');
    expect(tasks?.map((t) => t.id)).toEqual(['soon', 'late', 'none']);
    const params = api.listTasks.mock.calls[0][1];
    expect(params.get('opportunity')).toBe('d1');
    expect(params.getAll('status')).toEqual(['New', 'In Progress']);
  });
  it('is null, not empty, when the tasks could not be read', async () => {
    api.listTasks.mockRejectedValue({ status: 500 });
    expect(await loadRecordTasks({ cookies: {} as any }, 'lead', 'l1')).toBeNull();
  });
});

describe('addTask', () => {
  it('files the task on the record in the URL, whatever the form says', async () => {
    await post(addTask, { title: ' Call back ', due_date: '2027-01-02', opportunity: 'other' });
    expect(api.createTask.mock.calls[0][1]).toEqual({
      title: 'Call back',
      status: 'New',
      priority: 'Medium',
      due_date: '2027-01-02',
      opportunity: 'd1',
      assigned_to: ['me']
    });
  });
  it('sends no date and no owner when there is neither', async () => {
    api.myProfileId.mockResolvedValue('');
    await post(addTask, { title: 'Call back' });
    expect(api.createTask.mock.calls[0][1]).toMatchObject({ due_date: null, assigned_to: [] });
  });
  it('refuses a blank title without asking the API', async () => {
    const result = await post(addTask, { title: '   ' });
    expect(result.status).toBe(400);
    expect(api.createTask).not.toHaveBeenCalled();
  });
  it('passes on a refusal', async () => {
    api.createTask.mockRejectedValue({ status: 404 });
    const result = await post(addTask, { title: 'Call back' });
    expect(result.status).toBe(404);
    expect(result.data.steps.error).toBeTruthy();
  });
});

describe('finishTask', () => {
  it('completes the task', async () => {
    expect(await post(finishTask, { task: 't1' })).toEqual({ steps: { finished: true } });
    expect(api.setTaskDone).toHaveBeenCalledWith(expect.anything(), 't1', true);
  });
  it('says so when the task is not theirs to change', async () => {
    api.setTaskDone.mockRejectedValue({ status: 403 });
    const result = await post(finishTask, { task: 't1' });
    expect(result.status).toBe(403);
    expect(result.data.steps.error).toBe('That task is not yours to change.');
  });
});
