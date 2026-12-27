import { describe, it, expect, vi } from 'vitest';
import { listView, roomyPage } from '#lib/server/v2/list-view.js';

function event(search: string, stored?: string) {
  const set = vi.fn();
  const cookies = { get: () => stored, set } as any;
  return { set, event: { url: new URL(`http://x/tasks${search}`), cookies } };
}

const VIEWS = ['planner', 'table'] as const;

describe('listView', () => {
  it('starts on the first view', () => {
    const { event: e, set } = event('');
    expect(listView(e, 'tasks', VIEWS)).toBe('planner');
    expect(set).not.toHaveBeenCalled();
  });

  it('follows the URL and remembers it for this page only', () => {
    const { event: e, set } = event('?view=table');
    expect(listView(e, 'tasks', VIEWS)).toBe('table');
    expect(set).toHaveBeenCalledWith('view_tasks', 'table', expect.objectContaining({ path: '/' }));
  });

  it('comes back to the remembered view', () => {
    expect(listView(event('', 'table').event, 'tasks', VIEWS)).toBe('table');
  });

  it('lets the URL beat the remembered view', () => {
    expect(listView(event('?view=planner', 'table').event, 'tasks', VIEWS)).toBe('planner');
  });

  it('does not write the same choice twice', () => {
    const { event: e, set } = event('?view=table', 'table');
    listView(e, 'tasks', VIEWS);
    expect(set).not.toHaveBeenCalled();
  });

  it('ignores a name it does not know, in the URL and in the cookie', () => {
    const { event: e, set } = event('?view=<script>', 'nonsense');
    expect(listView(e, 'tasks', VIEWS)).toBe('planner');
    expect(set).not.toHaveBeenCalled();
  });
});

describe('roomyPage', () => {
  it('asks for a hundred rows', () => {
    expect(roomyPage(new URLSearchParams('status=New')).toString()).toBe('status=New&limit=100');
  });
  it('keeps a limit the URL already set', () => {
    expect(roomyPage(new URLSearchParams('limit=10')).get('limit')).toBe('10');
  });
});
