import { describe, it, expect, vi, beforeEach } from 'vitest';

const apiRequest = vi.fn();
vi.mock('#lib/api-helpers.js', () => ({
  apiRequest: (...a: any[]) => apiRequest(...a)
}));

const { getBoard, createColumn, createBoard, createCard, moveBoardTask } =
  await import('#lib/server/v2/board.js');
const cookies = { get: () => 'token' } as any;

function makeBoard(id: string, overrides: Record<string, any> = {}) {
  return {
    id,
    name: `Board ${id}`,
    description: `Desc ${id}`,
    is_archived: false,
    task_count: 2,
    my_role: 'member',
    ...overrides
  };
}

function makeColumn(id: string, order: number, overrides: Record<string, any> = {}) {
  return {
    id,
    name: `Col ${id}`,
    order,
    limit: null,
    color: '#3B82F6',
    tasks: [],
    ...overrides
  };
}

describe('getBoard', () => {
  beforeEach(() => {
    apiRequest.mockReset();
  });

  it('returns the empty shape without a second request when there are no boards', async () => {
    apiRequest.mockResolvedValueOnce({ results: [] });

    const result = await getBoard({ cookies });

    expect(apiRequest).toHaveBeenCalledTimes(1);
    expect(apiRequest).toHaveBeenCalledWith('/boards/?archived=false', {}, { cookies });
    expect(result).toEqual({ board: null, boards: [], columns: [], tasks: [] });
  });

  it('falls back to the first board when boardId is unknown', async () => {
    const first = makeBoard('b-1', { name: 'Sprint 1', description: '' });
    const second = makeBoard('b-2', { name: 'Sprint 2' });
    apiRequest.mockResolvedValueOnce({ results: [first, second] }).mockResolvedValueOnce([]);

    const result = await getBoard({ cookies, boardId: 'nonexistent-board' });

    expect(apiRequest).toHaveBeenCalledTimes(2);
    expect(apiRequest.mock.calls[1][0]).toBe('/boards/b-1/columns/');
    expect(result.board).toEqual({ id: 'b-1', name: 'Sprint 1', description: '' });
    expect(result.boards).toEqual([
      { id: 'b-1', name: 'Sprint 1', is_archived: false, task_count: 2 },
      { id: 'b-2', name: 'Sprint 2', is_archived: false, task_count: 2 }
    ]);
  });

  it('selects the matching board when boardId is found', async () => {
    const first = makeBoard('b-1');
    const second = makeBoard('b-2', { name: 'Roadmap', description: 'Q4 plan' });
    apiRequest.mockResolvedValueOnce({ results: [first, second] }).mockResolvedValueOnce([]);

    const result = await getBoard({ cookies, boardId: 'b-2' });

    expect(apiRequest.mock.calls[1][0]).toBe('/boards/b-2/columns/');
    expect(result.board).toEqual({ id: 'b-2', name: 'Roadmap', description: 'Q4 plan' });
  });

  it('sorts columns by order and flattens cards with their column_id', async () => {
    const board = makeBoard('b-1', { my_role: 'owner' });
    const columns = [
      makeColumn('col-done', 3, {
        name: 'Done',
        limit: 10,
        tasks: [
          {
            id: 't-3',
            title: 'Ship release',
            priority: 'low',
            order: 1,
            due_date: '2026-12-30',
            completed_at: '2026-12-25T10:00:00Z',
            account: { id: 'acc-1', name: 'Acme' },
            assigned_to: [
              { id: 'p-1', user_details: { name: 'Alice', email: 'alice@example.com' } }
            ]
          }
        ]
      }),
      makeColumn('col-todo', 1, {
        name: 'To Do',
        tasks: [
          {
            id: 't-1',
            title: 'Write tests',
            priority: 'high',
            account: null,
            assigned_to: [
              { id: 'p-2', user_details: { email: 'bob@example.com' } },
              { id: 'p-3', user_details: {} }
            ]
          }
        ]
      }),
      makeColumn('col-doing', 2, {
        name: 'In Progress',
        tasks: [
          {
            id: 't-2',
            title: 'Review PR',
            priority: 'medium',
            order: 2
          }
        ]
      })
    ];
    apiRequest.mockResolvedValueOnce({ results: [board] }).mockResolvedValueOnce(columns);

    const result = await getBoard({ cookies });

    expect(result.columns.map((c) => c.id)).toEqual(['col-todo', 'col-doing', 'col-done']);
    expect(result.columns[0]).toEqual({
      id: 'col-todo',
      name: 'To Do',
      order: 1,
      limit: null,
      color: '#3B82F6'
    });
    expect(result.columns[2].limit).toBe(10);

    expect(result.tasks).toEqual([
      {
        id: 't-1',
        column_id: 'col-todo',
        order: 0,
        title: 'Write tests',
        priority: 'high',
        due_date: null,
        completed_at: null,
        account: null,
        assigned_to: [
          { id: 'p-2', name: 'bob@example.com' },
          { id: 'p-3', name: 'Unknown' }
        ]
      },
      {
        id: 't-2',
        column_id: 'col-doing',
        order: 2,
        title: 'Review PR',
        priority: 'medium',
        due_date: null,
        completed_at: null,
        account: null,
        assigned_to: []
      },
      {
        id: 't-3',
        column_id: 'col-done',
        order: 1,
        title: 'Ship release',
        priority: 'low',
        due_date: '2026-12-30',
        completed_at: '2026-12-25T10:00:00Z',
        account: { id: 'acc-1', name: 'Acme' },
        assigned_to: [{ id: 'p-1', name: 'Alice' }]
      }
    ]);
  });

  it.each([
    ['owner', true],
    ['admin', true],
    ['member', false],
    [undefined, false]
  ])('sets canManageColumns for role %s to %s', async (role, expected) => {
    const board = makeBoard('b-1', { my_role: role });
    apiRequest.mockResolvedValueOnce({ results: [board] }).mockResolvedValueOnce([]);

    const result = await getBoard({ cookies });

    expect(result.canManageColumns).toBe(expected);
  });
});

describe('createColumn', () => {
  beforeEach(() => {
    apiRequest.mockReset();
    apiRequest.mockResolvedValue({ id: 'col-1', name: 'Backlog' });
  });

  it('sends only name when color and order are omitted', async () => {
    await createColumn({ cookies }, 'b-1', { name: 'Backlog' });

    expect(apiRequest).toHaveBeenCalledWith(
      '/boards/b-1/columns/',
      { method: 'POST', body: { name: 'Backlog' } },
      { cookies }
    );
  });

  it('sends color and order when provided, including order 0', async () => {
    await createColumn({ cookies }, 'b-1', { name: 'First', color: '#10B981', order: 0 });

    expect(apiRequest).toHaveBeenCalledWith(
      '/boards/b-1/columns/',
      { method: 'POST', body: { name: 'First', color: '#10B981', order: 0 } },
      { cookies }
    );
  });

  it('omits empty color and non-finite order', async () => {
    await createColumn({ cookies }, 'b-1', { name: 'Review', color: '', order: Number.NaN });

    expect(apiRequest).toHaveBeenCalledWith(
      '/boards/b-1/columns/',
      { method: 'POST', body: { name: 'Review' } },
      { cookies }
    );
  });
});

describe('createBoard', () => {
  beforeEach(() => {
    apiRequest.mockReset();
    apiRequest.mockResolvedValue({ id: 'b-1', name: 'Ops' });
  });

  it('posts to /boards/ and omits empty description', async () => {
    await createBoard({ cookies }, { name: 'Ops', description: '' });

    expect(apiRequest).toHaveBeenCalledWith(
      '/boards/',
      { method: 'POST', body: { name: 'Ops' } },
      { cookies }
    );
  });

  it('includes description when provided', async () => {
    await createBoard({ cookies }, { name: 'Ops', description: 'Weekly triage' });

    expect(apiRequest).toHaveBeenCalledWith(
      '/boards/',
      { method: 'POST', body: { name: 'Ops', description: 'Weekly triage' } },
      { cookies }
    );
  });
});

describe('createCard', () => {
  beforeEach(() => {
    apiRequest.mockReset();
    apiRequest.mockResolvedValue({ id: 't-1', title: 'Fix bug' });
  });

  it('posts to the column tasks endpoint and omits empty optional fields', async () => {
    await createCard({ cookies }, 'col-1', { title: 'Fix bug', description: '', priority: '' });

    expect(apiRequest).toHaveBeenCalledWith(
      '/boards/columns/col-1/tasks/',
      { method: 'POST', body: { title: 'Fix bug' } },
      { cookies }
    );
  });

  it('includes description and priority when provided', async () => {
    await createCard({ cookies }, 'col-1', {
      title: 'Fix bug',
      description: 'Repro steps',
      priority: 'high'
    });

    expect(apiRequest).toHaveBeenCalledWith(
      '/boards/columns/col-1/tasks/',
      {
        method: 'POST',
        body: { title: 'Fix bug', description: 'Repro steps', priority: 'high' }
      },
      { cookies }
    );
  });
});

describe('moveBoardTask', () => {
  beforeEach(() => {
    apiRequest.mockReset();
    apiRequest.mockResolvedValue({ id: 't-1', column: 'col-2', order: 3 });
  });

  it('sends a PUT with column and order', async () => {
    await moveBoardTask({ cookies }, 't-1', { column: 'col-2', order: 3 });

    expect(apiRequest).toHaveBeenCalledWith(
      '/boards/tasks/t-1/',
      { method: 'PUT', body: { column: 'col-2', order: 3 } },
      { cookies }
    );
  });
});
