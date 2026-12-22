import { describe, it, expect } from 'vitest';
import { M2M_FIELDS, parseBulkForm } from './bulk-form.js';

function makeForm(entries: Array<[string, string]>): FormData {
  const form = new FormData();
  for (const [key, value] of entries) {
    form.append(key, value);
  }
  return form;
}

describe('parseBulkForm', () => {
  it('returns arrays for M2M fields', () => {
    expect(M2M_FIELDS).toEqual(
      new Set(['assigned_to', 'tags', 'add_tags', 'remove_tags', 'add_teams'])
    );

    const assigned = parseBulkForm(
      makeForm([
        ['ids', '1'],
        ['ids', '2'],
        ['field', 'assigned_to'],
        ['value', 'u1'],
        ['value', 'u2']
      ])
    );
    expect(assigned).toEqual({
      ids: ['1', '2'],
      fields: { assigned_to: ['u1', 'u2'] }
    });

    const tags = parseBulkForm(
      makeForm([
        ['ids', '3'],
        ['field', 'tags']
      ])
    );
    expect(tags).toEqual({
      ids: ['3'],
      fields: { tags: [] }
    });
  });

  it('uses the first value for scalar fields and empty string when missing', () => {
    const withValues = parseBulkForm(
      makeForm([
        ['ids', '10'],
        ['field', 'status'],
        ['value', 'closed'],
        ['value', 'open']
      ])
    );
    expect(withValues).toEqual({
      ids: ['10'],
      fields: { status: 'closed' }
    });

    const withoutValue = parseBulkForm(
      makeForm([
        ['ids', '10'],
        ['field', 'priority']
      ])
    );
    expect(withoutValue).toEqual({
      ids: ['10'],
      fields: { priority: '' }
    });
  });

  it('adds closed_on only when non-empty', () => {
    const withDate = parseBulkForm(
      makeForm([
        ['ids', '7'],
        ['field', 'status'],
        ['value', 'closed'],
        ['closed_on', '2026-12-20']
      ])
    );
    expect(withDate).toEqual({
      ids: ['7'],
      fields: { status: 'closed', closed_on: '2026-12-20' }
    });

    const withEmptyDate = parseBulkForm(
      makeForm([
        ['ids', '7'],
        ['field', 'status'],
        ['value', 'closed'],
        ['closed_on', '']
      ])
    );
    expect(withEmptyDate).toEqual({
      ids: ['7'],
      fields: { status: 'closed' }
    });
  });

  it('returns empty fields when no field is set and keeps ids as strings', () => {
    const result = parseBulkForm(
      makeForm([
        ['ids', '42'],
        ['ids', '99'],
        ['value', 'ignored']
      ])
    );
    expect(result).toEqual({
      ids: ['42', '99'],
      fields: {}
    });
    expect(result.ids.every((id) => typeof id === 'string')).toBe(true);
  });
});
