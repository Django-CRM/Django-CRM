import { describe, it, expect } from 'vitest';
import { parseBulkForm, M2M_FIELDS } from './bulk-form.js';

function form(entries: Array<[string, string]>) {
  const data = new FormData();
  for (const [key, value] of entries) data.append(key, value);
  return data;
}

describe('parseBulkForm', () => {
  it('collects M2M fields as an array of every value', () => {
    const { fields } = parseBulkForm(
      form([
        ['ids', '1'],
        ['field', 'assigned_to'],
        ['value', '10'],
        ['value', '20']
      ])
    );
    expect(M2M_FIELDS.has('assigned_to')).toBe(true);
    expect(fields).toEqual({ assigned_to: ['10', '20'] });
  });

  it('takes only the first value for scalar fields', () => {
    const { fields } = parseBulkForm(
      form([
        ['ids', '1'],
        ['field', 'status'],
        ['value', 'open'],
        ['value', 'closed']
      ])
    );
    expect(fields).toEqual({ status: 'open' });
  });

  it('gives an empty string for a scalar field with no value', () => {
    const { fields } = parseBulkForm(
      form([
        ['ids', '1'],
        ['field', 'status']
      ])
    );
    expect(fields).toEqual({ status: '' });
  });

  it('adds closed_on only when a non-empty one is present', () => {
    const withDate = parseBulkForm(
      form([
        ['ids', '1'],
        ['field', 'status'],
        ['value', 'closed'],
        ['closed_on', '2026-01-15']
      ])
    );
    expect(withDate.fields.closed_on).toBe('2026-01-15');

    const emptyDate = parseBulkForm(
      form([
        ['ids', '1'],
        ['field', 'status'],
        ['value', 'closed'],
        ['closed_on', '']
      ])
    );
    expect('closed_on' in emptyDate.fields).toBe(false);
  });

  it('returns empty fields without a field and ids as strings', () => {
    const { ids, fields } = parseBulkForm(
      form([
        ['ids', '1'],
        ['ids', '2'],
        ['value', 'ignored']
      ])
    );
    expect(ids).toEqual(['1', '2']);
    expect(fields).toEqual({});
  });
});
