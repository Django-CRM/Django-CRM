import { describe, expect, it } from 'vitest';
import type { components } from '#lib/api-schema.js';
import { draftOf, pointsText } from './scoring-rules.js';

type Rule = components['schemas']['ScoringRule'];

const rule = (over: Partial<Rule> = {}): Rule => ({
  id: '00000000-0000-0000-0000-000000000001',
  name: 'Big company',
  match: 'any',
  conditions: [{ field: 'employees', op: 'gt', value: 500 }],
  points: 25,
  is_active: false,
  problem: null,
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
  ...over
});

describe('draftOf', () => {
  it('starts a new rule with one empty condition, 10 points and switched on', () => {
    expect(draftOf(null)).toEqual({
      name: '',
      match: 'all',
      conditions: [{ field: '', op: '', value: null }],
      points: 10,
      is_active: true
    });
  });

  it('keeps an existing rule its own values', () => {
    expect(draftOf(rule())).toEqual({
      name: 'Big company',
      match: 'any',
      conditions: [{ field: 'employees', op: 'gt', value: 500 }],
      points: 25,
      is_active: false
    });
  });

  it('keeps 0 points rather than falling back to 10', () => {
    expect(draftOf(rule({ points: 0 })).points).toBe(0);
  });

  it('starts with one empty condition when the stored conditions are not a list', () => {
    expect(draftOf(rule({ conditions: null })).conditions).toEqual([
      { field: '', op: '', value: null }
    ]);
  });

  it('leaves the rule alone when the draft changes', () => {
    const saved = rule();
    const draft = draftOf(saved);
    draft.name = 'Changed';
    draft.points = 1;
    draft.conditions[0].value = 1;
    draft.conditions.push({ field: 'city', op: 'eq', value: 'Pune' });

    expect(saved.name).toBe('Big company');
    expect(saved.points).toBe(25);
    expect(saved.conditions).toEqual([{ field: 'employees', op: 'gt', value: 500 }]);
  });
});

describe('pointsText', () => {
  it('puts a plus sign before points that are added', () => {
    expect(pointsText(5)).toBe('+5');
  });

  it('puts a minus sign (U+2212) before points that are taken away', () => {
    expect(pointsText(-5)).toBe('\u22125');
  });

  it('shows 0 with a minus sign, since only positive points get a plus', () => {
    expect(pointsText(0)).toBe('\u22120');
  });
});
