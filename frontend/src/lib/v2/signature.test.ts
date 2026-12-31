import { describe, expect, it } from 'vitest';
import { boxPoint, drawnStrokes, extend, readSignature, strokesPath } from './signature.js';

const rect = { left: 10, top: 20, width: 300, height: 120 };

describe('a drawn signature', () => {
  it('maps the pointer to the box and keeps it inside', () => {
    expect(boxPoint({ clientX: 160, clientY: 80 }, rect)).toEqual([300, 120]);
    expect(boxPoint({ clientX: 999, clientY: -5 }, rect)).toEqual([600, 0]);
  });

  it('extends the last stroke, skips tiny moves and stops at the limit', () => {
    expect(extend([[0, 0]], [10, 10])).toEqual([[0, 0, 10, 10]]);
    const still = [[0, 0]];
    expect(extend(still, [1, 1])).toBe(still);
    const full = [Array.from({ length: 5800 }, () => 0)];
    expect(extend(full, [500, 100])).toBe(full);
  });

  it('drops taps and draws the rest', () => {
    expect(
      drawnStrokes([
        [5, 5],
        [0, 0, 9, 9]
      ])
    ).toEqual([[0, 0, 9, 9]]);
    expect(
      strokesPath([
        [0, 0, 9, 9],
        [1, 2, 3, 4]
      ])
    ).toBe('M0 0L9 9M1 2L3 4');
  });
});

describe('readSignature', () => {
  it('reads both kinds and nothing else', () => {
    expect(readSignature('{"kind":"typed"}')).toEqual({ kind: 'typed' });
    expect(readSignature('{"kind":"drawn","strokes":[[0,0,9,9]]}')).toEqual({
      kind: 'drawn',
      strokes: [[0, 0, 9, 9]]
    });
    for (const bad of ['', 'null', '{', '{"kind":"drawn","strokes":[]}', '{"kind":"stamp"}'])
      expect(readSignature(bad)).toBeNull();
  });
});
