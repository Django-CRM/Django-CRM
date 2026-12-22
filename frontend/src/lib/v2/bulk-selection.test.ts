import { describe, expect, it, vi } from 'vitest';

// Vitest does not compile runes here, and the class only needs a plain field.
vi.stubGlobal('$state', <T>(value: T) => value);
const { BulkSelection } = await import('./bulk-selection.svelte.js');

describe('BulkSelection', () => {
  it('forgets a picked row that is no longer on screen', () => {
    let rows = [{ id: 'a' }, { id: 'b' }];
    const bulk = new BulkSelection(() => rows);
    bulk.toggleAll();
    expect([bulk.ids, bulk.all]).toEqual([['a', 'b'], true]);
    rows = [{ id: 'b' }, { id: 'c' }];
    expect([bulk.ids, bulk.all]).toEqual([['b'], false]);
  });

  it('clears after a change, and keeps the rows when it was refused', () => {
    const bulk = new BulkSelection(() => [{ id: 'a' }]);
    bulk.toggle('a');
    bulk.done({ message: 'No such tag.' });
    expect([bulk.ids, bulk.banner]).toEqual([['a'], 'No such tag.']);
    bulk.done({ ok: true, kind: 'update', summary: { updated: 1 } });
    expect([bulk.ids, bulk.banner]).toEqual([[], '1 updated']);
  });
});
