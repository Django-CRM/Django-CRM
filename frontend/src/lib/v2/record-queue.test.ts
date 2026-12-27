import { describe, it, expect } from 'vitest';
import { placeInQueue, readQueue, rememberQueue } from '#lib/v2/record-queue.js';

function store(initial: string | null = null) {
  let value = initial;
  return {
    getItem: () => value,
    setItem: (_key: string, next: string) => {
      value = next;
    }
  };
}
const queue = {
  label: 'Leads',
  back: '/leads?mine=1',
  hrefs: ['/leads/a', '/leads/b', '/leads/c']
};

describe('record queue', () => {
  it('reads back what a list stored', () => {
    const s = store();
    rememberQueue(queue, s);
    expect(readQueue(s)).toEqual(queue);
  });
  it('keeps the last list when the new one has nowhere to step', () => {
    const s = store();
    rememberQueue(queue, s);
    rememberQueue({ ...queue, hrefs: ['/leads/z'] }, s);
    expect(readQueue(s)).toEqual(queue);
  });
  it('survives storage that refuses to write', () => {
    const full = {
      setItem: () => {
        throw new Error('QuotaExceededError');
      }
    };
    expect(() => rememberQueue(queue, full)).not.toThrow();
  });
  it('ignores malformed values and links that leave the app', () => {
    expect(readQueue(store('{not json'))).toBeNull();
    expect(readQueue(store(JSON.stringify({ ...queue, back: 'https://evil.test' })))).toBeNull();
    expect(
      readQueue(
        store(JSON.stringify({ ...queue, hrefs: ['//evil.test', 'javascript:x', '/leads/a'] }))
      )?.hrefs
    ).toEqual(['/leads/a']);
  });
  it('gives the neighbours, and none past either end', () => {
    expect(placeInQueue(queue, '/leads/b')).toMatchObject({
      number: 2,
      total: 3,
      previous: '/leads/a',
      next: '/leads/c'
    });
    expect(placeInQueue(queue, '/leads/a')?.previous).toBeNull();
    expect(placeInQueue(queue, '/leads/c')?.next).toBeNull();
  });
  it('is null for a record that was not in the list', () => {
    expect(placeInQueue(queue, '/leads/other')).toBeNull();
    expect(placeInQueue(null, '/leads/a')).toBeNull();
  });
});
