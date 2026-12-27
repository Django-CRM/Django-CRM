import { describe, expect, it, vi } from 'vitest';

// vitest.config.js has no Svelte plugin, so runes are not compiled even in a
// `.svelte.test.ts` file, and the class only needs a plain field.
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

  it('picks the rest of a part picked page, and unpicks a fully picked one', () => {
    const bulk = new BulkSelection(() => [{ id: 'a' }, { id: 'b' }]);
    bulk.toggle('a');
    bulk.toggleAll();
    expect([bulk.ids, bulk.all]).toEqual([['a', 'b'], true]);
    bulk.toggleAll();
    expect([bulk.ids, bulk.all]).toEqual([[], false]);
  });

  it('clears after a change, and keeps the rows when it was refused', () => {
    const bulk = new BulkSelection(() => [{ id: 'a' }]);
    bulk.toggle('a');
    bulk.done({ message: 'No such tag.', left: ['a'] });
    expect([bulk.ids, bulk.banner]).toEqual([['a'], 'No such tag.']);
    bulk.done({ ok: true, kind: 'update', summary: { updated: 1 }, left: [] });
    expect([bulk.ids, bulk.banner]).toEqual([[], '1 updated']);
  });

  it('keeps the rows and says to try again when a failure has no message', () => {
    const bulk = new BulkSelection(() => [{ id: 'a' }]);
    bulk.toggle('a');
    bulk.done({ left: ['a'] });
    expect([bulk.ids, bulk.banner]).toEqual([['a'], 'That did not go through. Try again.']);
  });

  it('asks for nothing when the list has no matching URL', async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal('fetch', fetchMock);
    const bulk = new BulkSelection(() => [{ id: 'a' }]);
    bulk.toggleAll();
    bulk.banner = '1 updated';
    await bulk.pickMatching();
    expect(fetchMock).not.toHaveBeenCalled();
    expect([bulk.ids, bulk.banner]).toEqual([['a'], '1 updated']);
  });

  describe('every match', () => {
    /** A list of three matches showing one, whose filter can be changed. */
    function list(answer: unknown = { count: 3, ids: ['a', 'b', 'c'] }, status = 200) {
      const state = { rows: [{ id: 'a' }], query: '?q=x' };
      const fetchMock = vi.fn(async (_url: string) => Response.json(answer, { status }));
      vi.stubGlobal('fetch', fetchMock);
      const bulk = new BulkSelection(
        () => state.rows,
        () => ({ url: `/api/bulk-ids/leads${state.query}`, total: 3 })
      );
      return { bulk, state, fetchMock };
    }

    it('is offered once the page is picked and there is more than the page', () => {
      const { bulk, state } = list();
      expect(bulk.more).toBe(0);
      bulk.toggleAll();
      expect(bulk.more).toBe(3);
      state.rows = [{ id: 'a' }, { id: 'b' }, { id: 'c' }];
      bulk.toggleAll();
      expect([bulk.all, bulk.more]).toEqual([true, 0]);
      expect(new BulkSelection(() => [{ id: 'a' }]).more).toBe(0);
    });

    it('picks rows that are not on screen, and one can be taken back out', async () => {
      const { bulk, fetchMock } = list();
      bulk.toggleAll();
      await bulk.pickMatching();
      expect(fetchMock).toHaveBeenCalledWith('/api/bulk-ids/leads?q=x');
      expect([bulk.ids, bulk.more]).toEqual([['a', 'b', 'c'], 0]);
      bulk.toggle('a');
      expect(bulk.ids).toEqual(['b', 'c']);
      bulk.clear();
      expect(bulk.ids).toEqual([]);
    });

    it('is only the rows on screen once the filter changes, for good', async () => {
      const { bulk, state } = list();
      await bulk.pickMatching();
      state.query = '?q=y';
      expect(bulk.ids).toEqual(['a']);
      bulk.toggle('a');
      state.query = '?q=x';
      expect(bulk.ids).toEqual([]);
    });

    it('drops an answer that comes after the filter changed', async () => {
      const { bulk, state } = list();
      const asking = bulk.pickMatching();
      state.query = '?q=y';
      await asking;
      expect(bulk.ids).toEqual([]);
    });

    it('says so when there are more than one selection holds', async () => {
      const { bulk } = list({ count: 5000, ids: ['a', 'b'] });
      await bulk.pickMatching();
      expect(bulk.banner).toBe(
        'Only the newest 2 of 5,000 are selected, the most one change can take.'
      );
    });

    it('keeps the page picked and says why when the list cannot be read', async () => {
      const { bulk } = list({ error: 'Not now.' }, 400);
      bulk.toggleAll();
      await bulk.pickMatching();
      expect([bulk.ids, bulk.banner]).toEqual([['a'], 'Not now.']);
    });

    it('picks nothing and says to try again when the request fails', async () => {
      const { bulk, fetchMock } = list();
      fetchMock.mockRejectedValueOnce(new TypeError('Failed to fetch'));
      await bulk.pickMatching();
      expect([bulk.ids, bulk.banner]).toEqual([[], 'Could not select them all. Try again.']);
    });

    it('picks nothing and says to try again when the answer is not JSON', async () => {
      const { bulk, fetchMock } = list();
      fetchMock.mockResolvedValueOnce(new Response('<h1>Bad Gateway</h1>', { status: 502 }));
      bulk.toggleAll();
      await bulk.pickMatching();
      expect([bulk.ids, bulk.more, bulk.banner]).toEqual([
        ['a'],
        3,
        'Could not select them all. Try again.'
      ]);
    });

    it('shows no message for a failed answer that comes after the filter changed', async () => {
      const { bulk, state } = list({ error: 'Not now.' }, 400);
      const asking = bulk.pickMatching();
      state.query = '?q=y';
      await asking;
      expect([bulk.ids, bulk.banner]).toEqual([[], '']);
    });

    it('keeps what a stopped run did not reach', async () => {
      const { bulk } = list();
      await bulk.pickMatching();
      bulk.done({
        ok: true,
        kind: 'update',
        summary: { updated: 1 },
        reason: 'Stopped.',
        left: ['b', 'c']
      });
      expect([bulk.ids, bulk.banner]).toEqual([['b', 'c'], '1 updated. Stopped.']);
    });
  });
});
