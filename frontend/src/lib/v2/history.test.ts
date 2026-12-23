import { describe, expect, it } from 'vitest';
import { changedBy, historyValue, type HistoryEntry } from './history.js';

const by = (source: HistoryEntry['source'], actor: string | null = 'Maria') =>
  changedBy({
    id: 'x',
    created_at: '2026-12-23T09:00:00Z',
    actor,
    source,
    source_name: source === 'automation' ? 'Warm up' : '',
    changes: []
  });

describe('change history', () => {
  it('says who or what made a change', () => {
    expect(by('person')).toBe('Maria');
    expect(by('person', null)).toBe('Someone who has left');
    expect(by('automation')).toBe('Automation: Warm up');
    expect(by('import')).toBe('Maria, by an import');
    expect(by('bulk')).toBe('Maria, in a bulk edit');
    expect(by('api')).toBe('Maria, through the API');
    expect(by('system', null)).toBe('System');
  });

  it('reads each kind of value', () => {
    expect(historyValue('text', null)).toBe('empty');
    expect(historyValue('number', 0)).toBe('0');
    expect(historyValue('number', '1200.50')).toBe('1200.50');
    expect(historyValue('boolean', false)).toBe('No');
    expect(historyValue('boolean', null)).toBe('No');
    expect(historyValue('date', '2027-01-31')).toBe('31 January 2027');
    expect(historyValue('list', ['Ann', 'Bo'])).toBe('Ann, Bo');
    expect(historyValue('list', null)).toBe('empty');
  });
});
