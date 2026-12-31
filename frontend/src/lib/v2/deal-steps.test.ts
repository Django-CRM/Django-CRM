import { describe, it, expect } from 'vitest';
import { cardSteps, isCardSteps, stepsLabel } from '#lib/v2/deal-steps.js';

describe('cardSteps', () => {
  it('reads the counts of a stage with steps', () => {
    expect(cardSteps({ steps_done: 1, steps_total: 3 })).toEqual({ done: 1, total: 3 });
    expect(cardSteps({ steps_done: 0, steps_total: 2 })).toEqual({ done: 0, total: 2 });
  });

  it('is null for a stage without steps or a card without the fields', () => {
    expect(cardSteps({ steps_done: 0, steps_total: 0 })).toBeNull();
    expect(cardSteps({})).toBeNull();
  });
});

describe('stepsLabel', () => {
  it('says the counts in words', () => {
    expect(stepsLabel({ done: 1, total: 3 })).toBe('1 of 3 steps');
    expect(stepsLabel({ done: 0, total: 1 })).toBe('0 of 1 step');
    expect(stepsLabel({ done: 2, total: 2 })).toBe('2 of 2 steps');
  });
});

describe('isCardSteps', () => {
  it('accepts a result and null', () => {
    expect(isCardSteps({ done: 1, total: 2 })).toBe(true);
    expect(isCardSteps(null)).toBe(true);
  });

  it('refuses anything else', () => {
    expect(isCardSteps(undefined)).toBe(false);
    expect(isCardSteps('1 of 2')).toBe(false);
    expect(isCardSteps({ done: '1', total: 2 })).toBe(false);
    expect(isCardSteps({ total: 2 })).toBe(false);
  });
});
