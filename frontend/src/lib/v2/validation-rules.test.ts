import { describe, it, expect } from 'vitest';
import { draftOf, ruleObjects, ruleState, validationHubValue } from './validation-rules.js';

describe('validation rules', () => {
  it('offers built-in records without their people fields', () => {
    const catalogue: any = {
      objects: [
        {
          key: 'lead',
          label: 'Lead',
          fields: [{ key: 'phone', type: 'text' }, { type: 'people' }]
        },
        { key: 'obj:visit', label: 'Visit', fields: [] }
      ]
    };
    const objects = ruleObjects(catalogue);
    expect(objects.map((o) => o.key)).toEqual(['lead']);
    expect(objects[0].fields.map((f) => f.key)).toEqual(['phone']);
    expect(ruleObjects(null)).toEqual([]);
  });

  it('starts a new rule switched on with one blank condition', () => {
    const draft = draftOf(null, 'deal');
    expect(draft).toMatchObject({ object_key: 'deal', is_active: true, match: 'all' });
    expect(draft.conditions).toEqual([{ field: '', op: '', value: null }]);
  });

  it('copies a stored rule, so editing never changes it', () => {
    const stored: any = {
      name: 'N',
      object_key: 'lead',
      match: 'any',
      message: 'M',
      field: 'phone',
      is_active: false,
      conditions: [{ field: 'phone', op: 'empty', value: null }]
    };
    const draft = draftOf(stored, 'deal');
    draft.conditions[0].op = 'eq';
    expect(stored.conditions[0].op).toBe('empty');
    expect(draft).toMatchObject({ object_key: 'lead', is_active: false, field: 'phone' });
  });

  it('says when a rule is on, off or skipped', () => {
    expect(ruleState({ is_active: true, problem: null }).label).toBe('On');
    expect(ruleState({ is_active: true, problem: 'x' }).label).toBe('Not checked');
    expect(ruleState({ is_active: false, problem: 'x' }).label).toBe('Off');
  });

  it('counts the active rules for Settings', () => {
    expect(validationHubValue(null)).toEqual({ value: null, warn: false });
    expect(validationHubValue([]).value).toBe('No active rules');
    expect(validationHubValue([{ is_active: true }, { is_active: true }]).value).toBe(
      '2 active rules'
    );
  });
});
